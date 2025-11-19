import os
import subprocess
import tempfile
import logging
import time

# Resource module is Unix-only, make it optional
try:
    import resource
    RESOURCE_AVAILABLE = True
except ImportError:
    RESOURCE_AVAILABLE = False
    resource = None

logger = logging.getLogger(__name__)

# Security configuration constants - loaded from settings
from django.conf import settings

MAX_CONVERSION_TIMEOUT = getattr(settings, 'MAX_CONVERSION_TIMEOUT', 300)  # 5 minutes maximum timeout
MAX_RETRIES = getattr(settings, 'MAX_CONVERSION_RETRIES', 3)  # Maximum number of retry attempts
RETRY_DELAY_BASE = getattr(settings, 'CONVERSION_RETRY_DELAY_BASE', 2)  # Base delay in seconds for exponential backoff
MAX_MEMORY_MB = getattr(settings, 'MAX_CONVERSION_MEMORY_MB', 512)  # Maximum memory limit in MB
MAX_CPU_TIME = getattr(settings, 'MAX_CONVERSION_CPU_TIME', 600)  # Maximum CPU time in seconds (10 minutes)

print(f"MAX_CONVERSION_TIMEOUT: {MAX_CONVERSION_TIMEOUT}")
print(f"MAX_RETRIES: {MAX_RETRIES}")
print(f"RETRY_DELAY_BASE: {RETRY_DELAY_BASE}")
print(f"MAX_MEMORY_MB: {MAX_MEMORY_MB}")
print(f"MAX_CPU_TIME: {MAX_CPU_TIME}")
print(f"RESOURCE_AVAILABLE: {RESOURCE_AVAILABLE}")

def set_resource_limits():
    """
    Set resource limits for the subprocess to prevent resource exhaustion.
    This function is called via preexec_fn before the subprocess executes.
    Only works on Unix-like systems.
    """
    if not RESOURCE_AVAILABLE:
        return
    
    try:
        # Set memory limit (soft and hard) - RLIMIT_AS is virtual memory
        max_memory_bytes = MAX_MEMORY_MB * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (max_memory_bytes, max_memory_bytes))
        
        # Set CPU time limit
        resource.setrlimit(resource.RLIMIT_CPU, (MAX_CPU_TIME, MAX_CPU_TIME))
        
        # Set maximum number of open file descriptors
        resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
        
        logger.debug(f"Set resource limits: Memory={MAX_MEMORY_MB}MB, CPU={MAX_CPU_TIME}s")
    except (ValueError, OSError, AttributeError) as e:
        # Resource limits may not be available on all systems (e.g., Windows)
        logger.warning(f"Could not set resource limits: {str(e)}. Continuing without limits.")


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
        # Convert to PDF using LibreOffice headless mode with security options
        conversion_command = [
            '/usr/bin/libreoffice',
            '--headless',
            '--nodefault',  # Don't load default document
            '--nolockcheck',  # Don't check for file locks
            '--nologo',  # Don't show splash screen
            '--norestore',  # Don't restore previous session
            '--infilter=CSV:44,34,76,1',  # CSV settings: 44=comma, 34=quote, 76=newline
            '--convert-to', 'pdf',
            '--outdir', output_dir,
            input_file
        ]
        
        # Create restricted environment for sandboxing
        restricted_env = {
            'HOME': tempfile.gettempdir(),
            'PATH': '/usr/bin:/bin',
            'TMPDIR': tempfile.gettempdir(),
            'TMP': tempfile.gettempdir(),
            'TEMP': tempfile.gettempdir(),
            'LANG': 'C',
            'LC_ALL': 'C',
        }
        
        # Retry mechanism with exponential backoff
        last_exception = None
        for attempt in range(MAX_RETRIES):
            try:
                logger.debug(f"Running conversion command (attempt {attempt + 1}/{MAX_RETRIES}): {' '.join(conversion_command)}")
                
                # Run subprocess with timeout, resource limits, and sandboxing
                process = subprocess.run(
                    conversion_command,
                    capture_output=True,
                    text=True,
                    timeout=MAX_CONVERSION_TIMEOUT,  # Timeout protection
                    env=restricted_env,  # Sandboxed environment
                    preexec_fn=set_resource_limits if hasattr(os, 'fork') else None,  # Resource limits (Unix only)
                    check=False,  # Don't raise on non-zero return code, we'll handle it
                    start_new_session=True  # Create new process group for better isolation
                )
                
                if process.returncode != 0:
                    error_msg = f"LibreOffice conversion failed with return code {process.returncode}"
                    if process.stderr:
                        error_msg += f": {process.stderr[:500]}"  # Limit error message length
                    logger.warning(f"{error_msg} (attempt {attempt + 1}/{MAX_RETRIES})")
                    
                    if attempt < MAX_RETRIES - 1:
                        delay = RETRY_DELAY_BASE * (2 ** attempt)  # Exponential backoff
                        logger.debug(f"Retrying after {delay} seconds...")
                        time.sleep(delay)
                        continue
                    else:
                        raise Exception(error_msg)
                
                # Get the output PDF path - use input filename without extension
                filename = os.path.splitext(os.path.basename(input_file))[0] + '.pdf'
                pdf_path = os.path.join(output_dir, filename)
                
                # Wait a bit for file system to sync
                time.sleep(0.5)
                
                if os.path.exists(pdf_path):
                    # Validate output file is not empty
                    if os.path.getsize(pdf_path) == 0:
                        raise Exception("PDF conversion produced empty file")
                    logger.info(f"Successfully converted to PDF: {pdf_path}")
                    return pdf_path
                else:
                    error_msg = "PDF conversion failed - output file not found"
                    if attempt < MAX_RETRIES - 1:
                        delay = RETRY_DELAY_BASE * (2 ** attempt)
                        logger.debug(f"Output file not found, retrying after {delay} seconds...")
                        time.sleep(delay)
                        continue
                    else:
                        raise Exception(error_msg)
                        
            except subprocess.TimeoutExpired as e:
                last_exception = e
                logger.warning(f"Conversion timed out after {MAX_CONVERSION_TIMEOUT}s (attempt {attempt + 1}/{MAX_RETRIES})")
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY_BASE * (2 ** attempt)
                    logger.debug(f"Retrying after {delay} seconds...")
                    time.sleep(delay)
                else:
                    raise TimeoutError(f"PDF conversion timed out after {MAX_RETRIES} attempts")
                    
            except Exception as e:
                last_exception = e
                logger.warning(f"Conversion error on attempt {attempt + 1}/{MAX_RETRIES}: {str(e)}")
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY_BASE * (2 ** attempt)
                    logger.debug(f"Retrying after {delay} seconds...")
                    time.sleep(delay)
                else:
                    raise
        
        # If all retries failed
        if last_exception:
            raise Exception(f"PDF conversion failed after {MAX_RETRIES} attempts: {str(last_exception)}")
        else:
            raise Exception(f"PDF conversion failed after {MAX_RETRIES} attempts")
            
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