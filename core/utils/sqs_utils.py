import json
import logging
import boto3
from botocore.exceptions import ClientError
from django.conf import settings


logger = logging.getLogger(__name__)


def get_sqs_client():
    """Create an SQS client configured from Django settings."""
    return boto3.client(
        'sqs',
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=getattr(settings, 'AWS_SQS_REGION_NAME', getattr(settings, 'AWS_S3_REGION_NAME', 'us-east-1')),
    )


def send_portal_event(event_payload: dict) -> bool:
    """
    Send a portal event to the configured SQS queue.

    Args:
        event_payload: The event dictionary to serialize to JSON and send.

    Returns:
        True if the message was sent successfully, False otherwise.
    """
    queue_url = getattr(settings, 'PORTAL_EVENTS_SQS_URL', None)
    if not queue_url:
        logger.error("[SQS] PORTAL_EVENTS_SQS_URL is not configured; cannot send event")
        return False

    try:
        event_type = event_payload.get('eventType', 'unknown')
        logger.info(f"[SQS] Preparing to send event: {event_type}")
        logger.info(f"[SQS] Event payload structure: {list(event_payload.keys())}")
        
        sqs = get_sqs_client()
        message_body = json.dumps(event_payload, default=str, indent=2)
        
        # Log the formatted JSON payload for verification
        logger.info(f"[SQS] Event JSON payload:\n{message_body}")

        # Standard queue send (no FIFO requirements here)
        response = sqs.send_message(QueueUrl=queue_url, MessageBody=message_body)
        message_id = response.get('MessageId')
        md5_of_body = response.get('MD5OfBody', '')
        
        logger.info(f"[SQS] ✓ Successfully sent event: {event_type}")
        logger.info(f"[SQS] MessageId: {message_id}, MD5OfBody: {md5_of_body}")
        logger.info(f"[SQS] Queue URL: {queue_url}")
        logger.info(f"[SQS] Event sent at: {json.dumps(event_payload, default=str)}")
        
        return True
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', 'Unknown')
        error_msg = e.response.get('Error', {}).get('Message', str(e))
        logger.error(f"[SQS] ✗ Failed to send event '{event_type}': {error_code} - {error_msg}")
        logger.error(f"[SQS] Full error: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"[SQS] ✗ Unexpected error sending event '{event_type}': {str(e)}")
        logger.exception(f"[SQS] Exception details:")
        return False


