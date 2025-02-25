from PyPDF2 import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import math
from io import BytesIO
import os
from functools import lru_cache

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