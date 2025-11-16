import logging
import boto3
import os
from django.core.management.base import BaseCommand
from django.conf import settings
from core.models import Dataroom, Document, DocumentVersion
from django.db.models import Sum, Count

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Updates dataroom storage usage for backward compatibility by calculating the sum of all document sizes'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            dest='dry_run',
            help='Run the command without making any changes to verify what would happen',
        )
        
        parser.add_argument(
            '--dataroom-id',
            dest='dataroom_id',
            help='Specify a dataroom ID to update a specific dataroom only',
        )
        
        parser.add_argument(
            '--update-missing-sizes',
            action='store_true',
            dest='update_missing_sizes',
            help='Attempt to update documents with missing sizes by checking S3',
        )
        
        parser.add_argument(
            '--batch-size',
            dest='batch_size',
            type=int,
            default=100,
            help='Number of documents to process in each batch when updating sizes',
        )

    def _get_s3_client(self):
        """Get an S3 client based on configured settings"""
        try:
            client_kwargs = {'region_name': settings.AWS_S3_REGION_NAME}
            if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
                client_kwargs['aws_access_key_id'] = settings.AWS_ACCESS_KEY_ID
                client_kwargs['aws_secret_access_key'] = settings.AWS_SECRET_ACCESS_KEY
            return boto3.client('s3', **client_kwargs)
        except Exception as e:
            self.stderr.write(self.style.ERROR(f'Failed to initialize S3 client: {str(e)}'))
            return None
            
    def _get_s3_object_size(self, s3_client, s3_url):
        """
        Get the size of an S3 object from its URL
        Returns size in bytes or None on failure
        """
        try:
            # Extract bucket and key from S3 URL
            # URL format: https://bucket-name.s3.region.amazonaws.com/path/to/file
            url_parts = s3_url.replace('https://', '').split('/')
            bucket = url_parts[0].split('.')[0]
            key = '/'.join(url_parts[1:])
            
            # Get object metadata
            response = s3_client.head_object(Bucket=bucket, Key=key)
            return response.get('ContentLength', 0)
        except Exception as e:
            logger.error(f"Failed to get S3 object size for {s3_url}: {str(e)}")
            return None
            
    def _update_missing_sizes(self, dataroom, dry_run, batch_size):
        """Attempt to update documents with missing sizes by checking versions in S3"""
        self.stdout.write(f"Checking for documents with missing sizes in dataroom: {dataroom.name}")
        
        # Find documents with null size
        documents_missing_size = Document.objects.filter(
            dataroom=dataroom,
            size__isnull=True,
            is_folder=False,
            archived=False
        )
        
        count = documents_missing_size.count()
        if count == 0:
            self.stdout.write(self.style.SUCCESS("✓ No documents with missing sizes found"))
            return 0
            
        self.stdout.write(f"Found {count} documents with missing sizes")
        
        # Get S3 client
        s3_client = self._get_s3_client()
        if not s3_client:
            return 0
            
        updated_count = 0
        # Process in batches to avoid memory issues
        for i in range(0, count, batch_size):
            batch = documents_missing_size[i:i+batch_size]
            self.stdout.write(f"Processing batch {i//batch_size + 1} ({len(batch)} documents)")
            
            for doc in batch:
                # Skip folders
                if doc.is_folder:
                    continue
                    
                # Get latest version to get S3 path
                latest_version = doc.latest_version
                if not latest_version:
                    self.stdout.write(self.style.WARNING(
                        f"⚠ Document {doc.id} ({doc.document_name}) has no latest_version reference"
                    ))
                    continue
                    
                s3_url = latest_version.document_path
                if not s3_url:
                    self.stdout.write(self.style.WARNING(
                        f"⚠ Document version {latest_version.id} has no S3 URL"
                    ))
                    continue
                    
                # Get size from S3
                size = self._get_s3_object_size(s3_client, s3_url)
                if size is None:
                    self.stdout.write(self.style.WARNING(
                        f"⚠ Couldn't determine size for document {doc.id} ({doc.document_name}) from S3"
                    ))
                    continue
                    
                # Update document size
                if not dry_run:
                    doc.size = size
                    doc.save(update_fields=['size'])
                    updated_count += 1
                    self.stdout.write(
                        f"Updated size for document {doc.id} ({doc.document_name}): {size} bytes"
                    )
                else:
                    self.stdout.write(
                        f"Would update size for document {doc.id} ({doc.document_name}): {size} bytes"
                    )
                    updated_count += 1
                    
        return updated_count

    def handle(self, *args, **options):
        dry_run = options.get('dry_run', False)
        dataroom_id = options.get('dataroom_id')
        update_missing_sizes = options.get('update_missing_sizes', False)
        batch_size = options.get('batch_size', 100)
        
        # Get all datarooms or a specific one
        if dataroom_id:
            datarooms = Dataroom.objects.filter(id=dataroom_id)
            if not datarooms.exists():
                self.stderr.write(self.style.ERROR(f'Dataroom with ID {dataroom_id} not found.'))
                return
        else:
            datarooms = Dataroom.objects.all()
            
        if not datarooms.exists():
            self.stderr.write(self.style.ERROR('No datarooms found.'))
            return
        
        self.stdout.write(f'Found {datarooms.count()} dataroom(s) to process')
        
        for dataroom in datarooms:
            # Update missing sizes if requested
            if update_missing_sizes:
                updated_count = self._update_missing_sizes(dataroom, dry_run, batch_size)
                if updated_count > 0:
                    self.stdout.write(self.style.SUCCESS(
                        f"{'Would update' if dry_run else 'Updated'} {updated_count} documents with missing sizes"
                    ))
            
            # Calculate total storage used
            total_size = Document.objects.filter(
                dataroom=dataroom, 
                archived=False,
                is_folder=False
            ).aggregate(total=Sum('size'))['total'] or 0
            
            # Convert to MB and GB
            total_size_mb = total_size / (1024 * 1024)
            total_size_gb = total_size / (1024 * 1024 * 1024)
            
            # Format the output based on size
            if total_size_gb < 0.01:
                storage_display = f"{total_size_mb:.2f} MB"
            else:
                storage_display = f"{total_size_gb:.3f} GB"
            
            self.stdout.write(
                f'Dataroom: {dataroom.name} (ID: {dataroom.id})\n'
                f'Current used_storage: {dataroom.used_storage} bytes ({dataroom.used_storage_gb:.3f} GB)\n'
                f'Calculated storage: {total_size} bytes ({storage_display})'
            )
            
            # Verify document sizes
            document_count = Document.objects.filter(
                dataroom=dataroom, 
                archived=False,
                is_folder=False
            ).count()
            
            documents_with_no_size = Document.objects.filter(
                dataroom=dataroom, 
                archived=False,
                is_folder=False,
                size__isnull=True
            ).count()
            
            if documents_with_no_size > 0:
                self.stdout.write(self.style.WARNING(
                    f'Warning: {documents_with_no_size} out of {document_count} documents '
                    f'have null size values in dataroom {dataroom.name}'
                ))
                
                if not update_missing_sizes:
                    self.stdout.write(self.style.WARNING(
                        'Run this command with --update-missing-sizes to attempt to fix missing sizes'
                    ))
            
            # No need to update anything since used_storage is a property method that calculates on the fly
            # Just show the current values
            
        if dry_run:
            self.stdout.write(self.style.SUCCESS('Dry run completed. No changes were made.'))
        else:
            self.stdout.write(self.style.SUCCESS('All dataroom storage usage has been verified.'))
