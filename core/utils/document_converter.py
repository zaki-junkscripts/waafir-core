import os
import subprocess
import tempfile
import logging

logger = logging.getLogger(__name__)

def convert_to_pdf(file_path, output_dir=None):
    """Convert a document to PDF using LibreOffice"""
    if output_dir is None:
        output_dir = tempfile.mkdtemp()
    
    try:
        # Add file extension based on content type
        input_file = file_path
        if not os.path.splitext(file_path)[1]:
            # Copy file to one with proper extension
            with open(file_path, 'rb') as f:
                content = f.read(1024)  # Read first 1KB to check file signature
                if content.startswith(b'PK'):  # XLSX/DOCX signature
                    # Check for specific Office file signatures
                    if b'word/' in content:
                        new_path = file_path + '.docx'
                    elif b'xl/' in content:
                        new_path = file_path + '.xlsx'
                    else:
                        new_path = file_path + '.xlsx'  # Default to xlsx
                elif content.startswith(b'%PDF'):
                    new_path = file_path + '.pdf'
                elif content.startswith(b'\xD0\xCF\x11\xE0'):  # Old MS Office format
                    if b'Word' in content:
                        new_path = file_path + '.doc'
                    elif b'Excel' in content:
                        new_path = file_path + '.xls'
                    else:
                        new_path = file_path + '.doc'  # Default to doc
                elif content.startswith(b'ID,') or content.startswith(b'Name,'):  # Common CSV headers
                    new_path = file_path + '.csv'
                else:
                    new_path = file_path + '.txt'  # Default to txt
            
            os.rename(file_path, new_path)
            input_file = new_path
        
        # Convert to PDF using LibreOffice headless mode
        conversion_command = [
            '/usr/bin/libreoffice',  # Using snap path directly
            '--headless',
            '--infilter=CSV:44,34,76,1',  # CSV settings: 44=comma, 34=quote, 76=newline
            '--convert-to', 'pdf',
            '--outdir', output_dir,
            input_file
        ]
        
        process = subprocess.run(conversion_command, 
                               capture_output=True, 
                               text=True,
                               env={'HOME': tempfile.gettempdir(), 'PATH': '/usr/bin:/bin'})
        
        if process.returncode != 0:
            raise Exception(f"LibreOffice conversion failed: {process.stderr}")
        
        # Get the output PDF path - use input filename without extension
        filename = os.path.splitext(os.path.basename(input_file))[0] + '.pdf'
        pdf_path = os.path.join(output_dir, filename)
        
        if os.path.exists(pdf_path):
            return pdf_path
        else:
            raise Exception("PDF conversion failed")
            
    except subprocess.CalledProcessError as e:
        raise Exception(f"LibreOffice conversion failed: {e.stderr}")
    except Exception as e:
        raise Exception(f"Conversion failed: {str(e)}") 