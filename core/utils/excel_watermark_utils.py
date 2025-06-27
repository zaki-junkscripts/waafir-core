import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.protection import SheetProtection
import tempfile
import logging
from datetime import datetime
import os

logger = logging.getLogger(__name__)

def add_watermark_sheet_to_excel(input_file_path, user_info, output_file_path):
    """
    Add a watermark sheet to an Excel file containing user information.
    The original data remains unaffected in their original sheets.
    
    Args:
        input_file_path: Path to the original Excel file
        user_info: Dictionary containing user information for watermark
        output_file_path: Path where to save the watermarked Excel file
    
    Returns:
        str: Path to the watermarked Excel file
    """
    try:
        logger.debug(f"Adding watermark sheet to Excel file: {input_file_path}")
        
        # Load the workbook
        workbook = openpyxl.load_workbook(input_file_path)
        
        # Create a new watermark sheet
        watermark_sheet_name = "🔒 Document Info"
        
        # Ensure the sheet name is unique
        counter = 1
        original_name = watermark_sheet_name
        while watermark_sheet_name in workbook.sheetnames:
            watermark_sheet_name = f"{original_name} ({counter})"
            counter += 1
        
        # Insert the watermark sheet as the first sheet
        watermark_sheet = workbook.create_sheet(watermark_sheet_name, 0)
        
        # Set up styling
        header_font = Font(name='Arial', size=14, bold=True, color='FFFFFF')
        info_font = Font(name='Arial', size=12, color='2F4F4F')
        label_font = Font(name='Arial', size=11, bold=True, color='4A4A4A')
        
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        info_fill = PatternFill(start_color='F2F2F2', end_color='F2F2F2', fill_type='solid')
        
        center_alignment = Alignment(horizontal='center', vertical='center')
        left_alignment = Alignment(horizontal='left', vertical='center')
        
        # Define border style
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        # Set column widths
        watermark_sheet.column_dimensions['A'].width = 30
        watermark_sheet.column_dimensions['B'].width = 60
        
        # Add header
        watermark_sheet.merge_cells('A1:B1')
        header_cell = watermark_sheet['A1']
        header_cell.value = "📋 DOCUMENT ACCESS INFORMATION"
        header_cell.font = header_font
        header_cell.fill = header_fill
        header_cell.alignment = center_alignment
        
        # Add warning message
        watermark_sheet.merge_cells('A2:B2')
        warning_cell = watermark_sheet['A2']
        warning_cell.value = "⚠️  This document contains confidential information. Unauthorized distribution is prohibited."
        warning_cell.font = Font(name='Arial', size=10, italic=True, color='D62728')
        warning_cell.fill = PatternFill(start_color='FFF2CC', end_color='FFF2CC', fill_type='solid')
        warning_cell.alignment = center_alignment
        
        # Add spacing
        watermark_sheet.row_dimensions[3].height = 10
        
        # Information rows data
        info_rows = [
            ("👤 Accessed By:", user_info.get('name', 'Unknown User')),
            ("📧 Email Address:", user_info.get('email', 'Unknown Email')),
            ("🏢 Company:", user_info.get('company', 'Unknown Company')),
            ("🕒 Access Time:", user_info.get('access_time', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))),
            ("🌐 IP Address:", user_info.get('ip', 'Unknown IP')),
            ("🔐 Security Level:", "CONFIDENTIAL"),
            ("📝 Terms:", "This document is subject to confidentiality agreements")
        ]
        
        # Add information rows
        row = 4
        for label, value in info_rows:
            # Label cell
            label_cell = watermark_sheet.cell(row=row, column=1)
            label_cell.value = label
            label_cell.font = label_font
            label_cell.fill = info_fill
            label_cell.alignment = left_alignment
            label_cell.border = thin_border
            
            # Value cell
            value_cell = watermark_sheet.cell(row=row, column=2)
            value_cell.value = value
            value_cell.font = info_font
            value_cell.alignment = left_alignment
            value_cell.border = thin_border
            
            row += 1
        
        # Add footer with timestamp
        watermark_sheet.merge_cells(f'A{row + 1}:B{row + 1}')
        footer_cell = watermark_sheet[f'A{row + 1}']
        footer_cell.value = f"🔒 Generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} UTC"
        footer_cell.font = Font(name='Arial', size=9, italic=True, color='666666')
        footer_cell.alignment = center_alignment
        
        # Protect the watermark sheet to prevent editing
        watermark_sheet.protection = SheetProtection(
            sheet=True,
            objects=True,
            scenarios=True,
            formatCells=False,
            formatColumns=False,
            formatRows=False,
            insertColumns=False,
            insertRows=False,
            insertHyperlinks=False,
            deleteColumns=False,
            deleteRows=False,
            selectLockedCells=True,
            sort=False,
            autoFilter=False,
            pivotTables=False,
            selectUnlockedCells=True
        )
        
        # Make the watermark sheet active by default
        workbook.active = watermark_sheet
        
        # Save the workbook
        workbook.save(output_file_path)
        logger.debug(f"Successfully added watermark sheet to Excel file: {output_file_path}")
        
        return output_file_path
        
    except Exception as e:
        logger.error(f"Error adding watermark sheet to Excel file: {str(e)}")
        raise Exception(f"Failed to add watermark sheet: {str(e)}")

def process_excel_with_watermark(input_content, user_info):
    """
    Process Excel file content and add watermark sheet.
    
    Args:
        input_content: Bytes content of the original Excel file
        user_info: Dictionary containing user information for watermark
    
    Returns:
        bytes: Watermarked Excel file content
    """
    try:
        logger.debug("Processing Excel file with watermark sheet")
        
        # Create temporary files
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as temp_input:
            temp_input.write(input_content)
            temp_input_path = temp_input.name
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as temp_output:
            temp_output_path = temp_output.name
        
        try:
            # Add watermark sheet
            add_watermark_sheet_to_excel(temp_input_path, user_info, temp_output_path)
            
            # Read the watermarked file
            with open(temp_output_path, 'rb') as f:
                watermarked_content = f.read()
            
            logger.debug("Successfully processed Excel file with watermark sheet")
            return watermarked_content
            
        finally:
            # Clean up temporary files
            try:
                if os.path.exists(temp_input_path):
                    os.unlink(temp_input_path)
                if os.path.exists(temp_output_path):
                    os.unlink(temp_output_path)
            except Exception as e:
                logger.error(f"Error cleaning up temporary files: {str(e)}")
                
    except Exception as e:
        logger.error(f"Error processing Excel file with watermark: {str(e)}")
        raise Exception(f"Failed to process Excel file: {str(e)}") 