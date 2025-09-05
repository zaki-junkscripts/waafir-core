# This file contains custom template filters for number formatting
# Make sure this file is properly included in your Django app's templatetags directory
from django import template
from django.template.defaultfilters import floatformat
from decimal import Decimal
import math

register = template.Library()

@register.filter
def formatted_amount(value, decimal_places=2):
    """
    Formats a number with the specified decimal places and adds thousands separators (commas).
    
    Usage:
    {{ transaction.target_size|formatted_amount:2 }}
    """
    if value is None:
        return '0.00'
    
    try:
        # Convert to Decimal if it's not already
        if not isinstance(value, Decimal):
            value = Decimal(str(value))
        
        # Format with desired decimal places
        formatted = floatformat(value, decimal_places)
        
        # Split the number into integer and decimal parts
        if '.' in formatted:
            integer_part, decimal_part = formatted.split('.')
        else:
            integer_part, decimal_part = formatted, '00'
            
        # Add commas to the integer part
        integer_with_commas = ''
        for i, digit in enumerate(reversed(integer_part)):
            if i > 0 and i % 3 == 0:
                integer_with_commas = ',' + integer_with_commas
            integer_with_commas = digit + integer_with_commas
            
        # Return the formatted number
        if decimal_places > 0:
            return f"{integer_with_commas}.{decimal_part}"
        else:
            return integer_with_commas
    except (ValueError, TypeError):
        return '0.00'

@register.filter
def amount_in_words(value):
    """
    Converts a numeric value to words for better readability.
    
    Usage:
    {{ total_transaction_value|amount_in_words }}
    
    Example:
    1234567.89 -> "One Million Two Hundred Thirty-Four Thousand Five Hundred Sixty-Seven"
    """
    if value is None or value == 0:
        return "Zero"
    
    try:
        # Convert to float and handle potential string input
        if isinstance(value, str):
            value = value.replace(',', '')
        
        value = float(value)
        
        # Handle negative numbers
        if value < 0:
            return f"Negative {amount_in_words(abs(value))}"
        
        # For values less than 1 million, return with standard formatting
        if value < 1000000:
            return number_to_words(int(value))
        
        # Handle billions
        if value >= 1000000000:
            billions = math.floor(value / 1000000000)
            remainder = value % 1000000000
            
            if remainder == 0:
                return f"{number_to_words(billions)} Billion"
            else:
                # Format the remainder properly
                millions = math.floor(remainder / 1000000)
                thousands = math.floor((remainder % 1000000) / 1000)
                rest = math.floor(remainder % 1000)
                
                result = f"{number_to_words(billions)} Billion"
                
                if millions > 0:
                    result += f" {number_to_words(millions)} Million"
                if thousands > 0:
                    result += f" {number_to_words(thousands)} Thousand"
                if rest > 0:
                    result += f" {number_to_words(rest)}"
                    
                return result
        
        # Handle millions
        if value >= 1000000:
            millions = math.floor(value / 1000000)
            remainder = value % 1000000
            
            if remainder == 0:
                return f"{number_to_words(millions)} Million"
            else:
                # Format the remainder properly
                thousands = math.floor(remainder / 1000)
                rest = math.floor(remainder % 1000)
                
                result = f"{number_to_words(millions)} Million"
                
                if thousands > 0:
                    result += f" {number_to_words(thousands)} Thousand"
                if rest > 0:
                    result += f" {number_to_words(rest)}"
                    
                return result
                
    except (ValueError, TypeError):
        return "Invalid Amount"

def number_to_words(num):
    """Helper function to convert numbers less than 1000 to words"""
    
    units = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 
             'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 
             'Eighteen', 'Nineteen']
    
    tens = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']
    
    if num < 20:
        return units[num]
    
    if num < 100:
        return tens[num // 10] + ('' if num % 10 == 0 else '-' + units[num % 10])
    
    if num < 1000:
        return units[num // 100] + ' Hundred' + ('' if num % 100 == 0 else ' ' + number_to_words(num % 100))
    
    return str(num)

@register.filter(name='subtract')
def subtract(value, arg):
    """
    Subtracts the arg from the value.
    
    Example:
        {{ 5|subtract:3 }}
        Will output: 2
    
    Usage:
        {{ transaction.total_commitment_size|subtract:transaction.target_size }}
    """
    try:
        return float(value) - float(arg)
    except (ValueError, TypeError):
        return value 

@register.filter(name='to_float')
def to_float(value):
    """
    Converts a value to a float.
    
    Example:
        {{ "5.6"|to_float }}
        Will output: 5.6
    """
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0

@register.filter(name='divide')
def divide(value, arg):
    """
    Divides the value by the arg.
    
    Example:
        {{ 10|divide:2 }}
        Will output: 5
    """
    try:
        arg = float(arg)
        if arg == 0:
            return 0
        return float(value) / arg
    except (ValueError, TypeError, ZeroDivisionError):
        return 0

@register.filter(name='multiply')
def multiply(value, arg):
    """
    Multiplies the value by the arg.
    
    Example:
        {{ 5|multiply:2 }}
        Will output: 10
    """
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return 0 