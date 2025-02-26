from PyPDF2 import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import math
from io import BytesIO
import os
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
import tempfile

def create_watermark(text, user_info, opacity=0.5):
    """Create a watermark PDF with text and user info"""
    # Create watermark PDF in memory
    watermark_buffer = BytesIO()
    
    # Create the watermark using reportlab
    c = canvas.Canvas(watermark_buffer, pagesize=letter)
    width, height = letter
    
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
        f"{user_info['company']}"
    ]
    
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
    return watermark_buffer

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
        # Create watermark
        watermark_buffer = create_watermark(watermark_text, user_info)
        
        # Get PDF reader objects
        pdf_reader = PdfReader(input_pdf)
        watermark_reader = PdfReader(watermark_buffer)
        watermark_page = watermark_reader.pages[0]
        
        # Create PDF writer object
        pdf_writer = PdfWriter()
        
        # Watermark all pages
        for page in pdf_reader.pages:
            # Copy the original page
            page.merge_page(watermark_page)
            pdf_writer.add_page(page)
        
        # Write the output file
        with open(output, 'wb') as output_file:
            pdf_writer.write(output_file)
        
        return output
        
    except Exception as e:
        # Log the error and raise it
        print(f"Error watermarking PDF: {str(e)}")
        raise 

def watermark_image(image_content, user_info, opacity=0.5):
    """Add watermark to image"""
    try:
        # Create image from bytes
        image_buffer = BytesIO(image_content)
        with Image.open(image_buffer) as img:
            # Convert to RGBA if needed
            if img.mode != 'RGBA':
                img = img.convert('RGBA')
            
            # Create a transparent overlay
            overlay = Image.new('RGBA', img.size, (255, 255, 255, 0))
            draw = ImageDraw.Draw(overlay)
            
            # Calculate font size based on image dimensions
            width, height = img.size
            min_dimension = min(width, height)
            font_size = int(min_dimension * 0.05)  # 5% of smallest dimension
            font_size = max(20, min(60, font_size))  # Keep between 20 and 60
            
            # Load a larger font
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
            except:
                font = ImageFont.load_default()
            
            # Calculate center and rotation
            center_x = width / 2
            center_y = height / 2
            angle = math.atan2(height, width) * (180 / math.pi)  # Convert to degrees
            
            # Prepare watermark text
            watermark_lines = [
                user_info['name'],
                user_info['email'],
                user_info['company']
            ]
            
            # Calculate text block dimensions
            line_height = int(font_size * 1.5)  # Scale line height with font size
            text_block_height = len(watermark_lines) * line_height
            
            # Draw text in center
            y = center_y - (text_block_height / 2)
            for text in watermark_lines:
                # Get text width to center horizontally
                text_width = draw.textlength(text, font=font)
                x = center_x - (text_width / 2)
                
                draw.text(
                    (x, y),
                    text,
                    fill=(128, 128, 128, int(255 * min(opacity * 1.2, 0.8))),  # Slightly increase opacity for small text
                    font=font
                )
                y += line_height
            
            # Rotate the text overlay
            text_overlay = overlay.rotate(45, expand=True, fillcolor=(0, 0, 0, 0))
            
            # Calculate position to place rotated text in center
            paste_x = int((width - text_overlay.width) / 2)
            paste_y = int((height - text_overlay.height) / 2)
            
            # Composite the watermark with original image
            img.paste(text_overlay, (paste_x, paste_y), text_overlay)
            
            # Convert back to RGB and save
            output_buffer = BytesIO()
            img.convert('RGB').save(output_buffer, format='JPEG', quality=95)
            return output_buffer.getvalue()
            
    except Exception as e:
        raise Exception(f"Failed to watermark image: {str(e)}") 