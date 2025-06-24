from PyPDF2 import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import math
from io import BytesIO
import os
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
import tempfile
import logging

logger = logging.getLogger(__name__)

def create_watermark(text, user_info, width=None, height=None, opacity=0.5):
    """Create a watermark PDF with text and user info"""
    try:
        logger.debug("Creating watermark PDF in memory")
        # Create watermark PDF in memory
        watermark_buffer = BytesIO()
        
        # Use provided dimensions or default to letter size
        if width is None or height is None:
            width, height = letter
        
        # Create the watermark using reportlab with the specified dimensions
        c = canvas.Canvas(watermark_buffer, pagesize=(width, height))
        
        # Set font size and transparency
        font_size = 22
        c.setFillAlpha(opacity)
        
        # Save the canvas state
        c.saveState()
        
        # Translate to center and rotate for diagonal text
        c.translate(width/2, height/2)
        c.rotate(45)
        
        # User information text
        info_text = [
            f"{user_info['name']}",
            f"{user_info['email']}",
            f"{user_info['company']}",
            f"{user_info['access_time']}",
            f"IP: {user_info['ip']}"
        ]
        
        logger.debug(f"Adding watermark text with user info: {info_text}")
        
        # Calculate total height of text block
        line_spacing = font_size * 1.5
        total_height = len(info_text) * line_spacing
        
        # Start position (centered vertically)
        y_position = total_height/2 - font_size
        
        # Draw each line centered
        c.setFont("Helvetica", font_size)
        c.setFillGray(0.5)  # 50% gray
        
        for line in info_text:
            text_width = c.stringWidth(line, "Helvetica", font_size)
            x_position = -text_width/2  # Center horizontally
            c.drawString(x_position, y_position, line)
            y_position -= line_spacing
        
        # Restore state
        c.restoreState()
        
        c.save()
        watermark_buffer.seek(0)
        logger.debug("Successfully created watermark PDF")
        return watermark_buffer
        
    except Exception as e:
        logger.error(f"Error creating watermark: {str(e)}")
        raise Exception(f"Failed to create watermark: {str(e)}")

@lru_cache(maxsize=32)
def get_watermark_layer(user_email):
    # Your watermark creation code here
    pass

def add_watermark_to_pdf(input_pdf, watermark_text, user_info, output):
    """Add watermark to PDF file
    
    Args:
        input_pdf: Path to input PDF file
        watermark_text: Text to use as watermark
        user_info: Dictionary containing user info for watermark
        output: Path where to save watermarked PDF
    
    Returns:
        str: Path to watermarked PDF file
    """
    try:
        logger.debug(f"Creating watermark for PDF {input_pdf}")
        
        logger.debug("Opening input PDF")
        # Get PDF reader object
        pdf_reader = PdfReader(input_pdf)
        
        logger.debug(f"Processing PDF with {len(pdf_reader.pages)} pages")
        # Create PDF writer object
        pdf_writer = PdfWriter()
        
        # Watermark each page individually with the correct dimensions
        for page_num, page in enumerate(pdf_reader.pages):
            try:
                logger.debug(f"Adding watermark to page {page_num + 1}")
                
                # Get the actual page dimensions
                page_width = float(page.mediabox.width)
                page_height = float(page.mediabox.height)
                
                logger.debug(f"Page dimensions: {page_width}x{page_height}")
                
                # Create watermark with the exact page dimensions
                watermark_buffer = create_watermark(watermark_text, user_info, page_width, page_height)
                watermark_reader = PdfReader(watermark_buffer)
                watermark_page = watermark_reader.pages[0]
                
                # Copy the original page and merge with watermark
                page.merge_page(watermark_page)
                pdf_writer.add_page(page)
            except Exception as e:
                logger.error(f"Error watermarking page {page_num + 1}: {str(e)}")
                raise
        
        logger.debug(f"Writing watermarked PDF to {output}")
        # Write the output file
        with open(output, 'wb') as output_file:
            pdf_writer.write(output_file)
        
        logger.debug("Successfully created watermarked PDF")
        return output
        
    except Exception as e:
        logger.error(f"Error watermarking PDF: {str(e)}")
        raise Exception(f"Failed to watermark PDF: {str(e)}")

def watermark_image(image_content, user_info, opacity=0.5):
    """Add watermark to image with dynamic font scaling for any image size."""
    try:
        logger.debug("Creating image from bytes")
        image_buffer = BytesIO(image_content)
        with Image.open(image_buffer) as img:
            if img.mode != 'RGBA':
                logger.debug(f"Converting image from {img.mode} to RGBA")
                img = img.convert('RGBA')
            
            width, height = img.size
            logger.debug(f"Image dimensions: {width}x{height}")
            
            logger.debug("Creating transparent overlay")
            overlay = Image.new('RGBA', img.size, (255, 255, 255, 0))
            draw = ImageDraw.Draw(overlay)
            
            # Calculate font size based on image dimensions
            avg_dimension = (width + height) / 2
            reference_dimension = 3000  # Reference for balanced scaling
            reference_font_size = 90    # Base font size to hit ~172 for 4160x6240
            scale = avg_dimension / reference_dimension
            font_size = int(reference_font_size * scale)
            font_size = max(8, min(300, font_size))  # Allow larger fonts for big images
            logger.debug(f"Initial font size based on image size: {font_size}")
            
            # Apply DPI adjustment for high-DPI images
            dpi = img.info.get("dpi", (72, 72))[0]
            logger.debug(f"DPI: {dpi}")
            dpi_scale = dpi / 72
            logger.debug(f"DPI scale: {dpi_scale}")
            if dpi_scale > 1.5:  # Only scale for high-DPI images
                font_size = int(font_size * min(dpi_scale, 1.2))  # Cap DPI scaling at 1.2x
                font_size = max(8, min(300, font_size))  # Re-clamp after DPI adjustment
                logger.debug(f"DPI-adjusted font size: {font_size}")
            
            logger.debug(f"Final font size: {font_size}")
            
            # Load font
            try:
                font_path = os.path.join(os.path.dirname(__file__), 'fonts', 'DejaVuSans-Bold.ttf')
                font = ImageFont.truetype(font_path, font_size)
                logger.debug("Successfully loaded DejaVuSans-Bold font")
            except Exception as font_error:
                logger.warning(f"Failed to load custom font, using default: {str(font_error)}")
                font = ImageFont.load_default()
            
            # Prepare watermark text
            watermark_lines = [
                user_info['name'],
                user_info['email'],
                user_info['company'],
                user_info['access_time'],
                f"IP: {user_info['ip']}"
            ]
            
            logger.debug(f"Adding watermark text with user info: {watermark_lines}")
            
            # Calculate text block size
            line_height = int(font_size * 1.2)  # Tighter spacing
            text_block_height = len(watermark_lines) * line_height
            
            max_text_width = 0
            for text in watermark_lines:
                text_width = draw.textlength(text, font=font)
                max_text_width = max(max_text_width, text_width)
            
            text_overlay_width = int(max_text_width * 1.2)
            text_overlay_height = int(text_block_height * 1.2)
            text_overlay = Image.new('RGBA', (text_overlay_width, text_overlay_height), (255, 255, 255, 0))
            text_draw = ImageDraw.Draw(text_overlay)
            
            # Draw text on overlay
            y = (text_overlay_height - text_block_height) // 2
            for text in watermark_lines:
                text_width = text_draw.textlength(text, font=font)
                x = (text_overlay_width - text_width) // 2
                text_draw.text(
                    (x, y),
                    text,
                    fill=(128, 128, 128, int(255 * min(opacity * 1.2, 0.8))),
                    font=font
                )
                y += line_height
            
            logger.debug("Rotating text overlay")
            rotated_overlay = text_overlay.rotate(45, expand=True, fillcolor=(0, 0, 0, 0))
            
            # Position watermark
            paste_x = (width - rotated_overlay.width) // 2
            paste_y = (height - rotated_overlay.height) // 2
            paste_x = max(0, paste_x)
            paste_y = max(0, paste_y)
            
            logger.debug(f"Placing watermark at position ({paste_x}, {paste_y})")
            
            img.paste(rotated_overlay, (paste_x, paste_y), rotated_overlay)
            
            logger.debug("Converting to RGB and saving")
            output_buffer = BytesIO()
            img.convert('RGB').save(output_buffer, format='JPEG', quality=95)
            return output_buffer.getvalue()
            
    except Exception as e:
        logger.error(f"Failed to watermark image: {str(e)}")
        raise Exception(f"Failed to watermark image: {str(e)}")

