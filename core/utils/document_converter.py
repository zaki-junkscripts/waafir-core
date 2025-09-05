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
                logger.debug(f"Checking file signature for {file_path}")
                if content.startswith(b'PK'):  # XLSX/DOCX signature
                    # Check for specific Office file signatures
                    if b'word/' in content:
                        new_path = file_path + '.docx'
                        logger.debug(f"Detected DOCX file, renaming to {new_path}")
                    elif b'xl/' in content:
                        new_path = file_path + '.xlsx'
                        logger.debug(f"Detected XLSX file, renaming to {new_path}")
                    else:
                        new_path = file_path + '.xlsx'  # Default to xlsx
                        logger.debug(f"Unknown Office file, defaulting to XLSX: {new_path}")
                elif content.startswith(b'%PDF'):
                    new_path = file_path + '.pdf'
                    logger.debug(f"Detected PDF file, renaming to {new_path}")
                elif content.startswith(b'\xD0\xCF\x11\xE0'):  # Old MS Office format
                    if b'Word' in content:
                        new_path = file_path + '.doc'
                        logger.debug(f"Detected DOC file, renaming to {new_path}")
                    elif b'Excel' in content:
                        new_path = file_path + '.xls'
                        logger.debug(f"Detected XLS file, renaming to {new_path}")
                    else:
                        new_path = file_path + '.doc'  # Default to doc
                        logger.debug(f"Unknown old Office file, defaulting to DOC: {new_path}")
                elif content.startswith(b'ID,') or content.startswith(b'Name,'):  # Common CSV headers
                    new_path = file_path + '.csv'
                    logger.debug(f"Detected CSV file, renaming to {new_path}")
                else:
                    new_path = file_path + '.txt'  # Default to txt
                    logger.debug(f"Unknown file type, defaulting to TXT: {new_path}")
            
            logger.debug(f"Renaming {file_path} to {new_path}")
            os.rename(file_path, new_path)
            input_file = new_path
        
        # Check if input file exists and is readable
        if not os.path.exists(input_file):
            raise Exception(f"Input file not found: {input_file}")
        
        if not os.access(input_file, os.R_OK):
            raise Exception(f"Input file is not readable: {input_file}")
        
        # Check if output directory exists and is writable
        if not os.path.exists(output_dir):
            raise Exception(f"Output directory not found: {output_dir}")
        
        if not os.access(output_dir, os.W_OK):
            raise Exception(f"Output directory is not writable: {output_dir}")
        
        logger.debug(f"Converting {input_file} to PDF using LibreOffice")
        # Convert to PDF using LibreOffice headless mode
        conversion_command = [
            '/usr/bin/libreoffice',  # Using snap path directly
            '--headless',
            '--infilter=CSV:44,34,76,1',  # CSV settings: 44=comma, 34=quote, 76=newline
            '--convert-to', 'pdf',
            '--outdir', output_dir,
            input_file
        ]
        
        logger.debug(f"Running conversion command: {' '.join(conversion_command)}")
        process = subprocess.run(conversion_command, 
                               capture_output=True, 
                               text=True,
                               env={'HOME': tempfile.gettempdir(), 'PATH': '/usr/bin:/bin'})
        
        if process.returncode != 0:
            error_msg = f"LibreOffice conversion failed with return code {process.returncode}"
            if process.stderr:
                error_msg += f": {process.stderr}"
            logger.error(error_msg)
            raise Exception(error_msg)
        
        # Get the output PDF path - use input filename without extension
        filename = os.path.splitext(os.path.basename(input_file))[0] + '.pdf'
        pdf_path = os.path.join(output_dir, filename)
        
        if os.path.exists(pdf_path):
            logger.debug(f"Successfully converted to PDF: {pdf_path}")
            return pdf_path
        else:
            error_msg = "PDF conversion failed - output file not found"
            logger.error(error_msg)
            raise Exception(error_msg)
            
    except subprocess.CalledProcessError as e:
        error_msg = f"LibreOffice conversion failed: {e.stderr if hasattr(e, 'stderr') else str(e)}"
        logger.error(error_msg)
        raise Exception(error_msg)
    except Exception as e:
        error_msg = f"Conversion failed: {str(e)}"
        logger.error(error_msg)
        raise Exception(error_msg)
    finally:
        # Clean up temporary files
        try:
            if 'new_path' in locals() and os.path.exists(new_path) and new_path != file_path:
                os.unlink(new_path)
                logger.debug(f"Cleaned up temporary file: {new_path}")
        except Exception as e:
            logger.error(f"Error cleaning up temporary files: {str(e)}") 