from django.db.models import Count, Sum, Q
from django.utils import timezone
from datetime import datetime, timedelta
from calendar import monthrange
from collections import defaultdict, OrderedDict
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)

# Exchange rates relative to USD (as of typical rates - should be updated periodically)
# Format: 1 USD = X currency
EXCHANGE_RATES = {
    'USD': Decimal('1.00'),
    'EUR': Decimal('0.92'),      # 1 USD = 0.92 EUR
    'GBP': Decimal('0.79'),      # 1 USD = 0.79 GBP
    'AED': Decimal('3.67'),      # 1 USD = 3.67 AED
    'JPY': Decimal('149.50'),    # 1 USD = 149.50 JPY
    'CNY': Decimal('7.24'),      # 1 USD = 7.24 CNY
}

def convert_currency(amount, from_currency, to_currency):
    """
    Convert an amount from one currency to another using exchange rates
    
    Args:
        amount: The amount to convert (Decimal or float)
        from_currency: Source currency code (e.g., 'USD')
        to_currency: Target currency code (e.g., 'GBP')
    
    Returns:
        Decimal: Converted amount in target currency
    """
    if from_currency == to_currency:
        return Decimal(str(amount))
    
    # Convert to Decimal for precision
    amount_decimal = Decimal(str(amount))
    
    # Get exchange rates, default to 1.0 if not found
    from_rate = EXCHANGE_RATES.get(from_currency, Decimal('1.0'))
    to_rate = EXCHANGE_RATES.get(to_currency, Decimal('1.0'))
    
    # Convert to USD first (base currency), then to target currency
    amount_in_usd = amount_decimal / from_rate
    converted_amount = amount_in_usd * to_rate
    
    return converted_amount

def format_large_number(number):
    """
    Format large numbers in a readable format (e.g., 67914870969.00 -> 67.9B)
    
    Args:
        number: The number to format (int or float)
    
    Returns:
        str: Formatted number string
    """
    if number is None or number == 0:
        return "0"
    
    # Convert to float for easier handling
    num = float(number)
    
    # Handle negative numbers
    is_negative = num < 0
    if is_negative:
        num = abs(num)
    
    # Format based on magnitude
    if num >= 1_000_000_000_000:  # Trillions
        formatted = f"{num / 1_000_000_000_000:.1f}T"
    elif num >= 1_000_000_000:    # Billions
        formatted = f"{num / 1_000_000_000:.1f}B"
    elif num >= 1_000_000:        # Millions
        formatted = f"{num / 1_000_000:.1f}M"
    elif num >= 1_000:            # Thousands
        formatted = f"{num / 1_000:.1f}K"
    else:
        # For numbers less than 1000, show with appropriate decimal places
        if num >= 1:
            formatted = f"{num:.1f}"
        else:
            formatted = f"{num:.2f}"
    
    # Remove unnecessary .0 from whole numbers
    if formatted.endswith('.0'):
        formatted = formatted[:-2]
    
    # Add negative sign back if needed
    if is_negative:
        formatted = f"-{formatted}"
    
    return formatted

def get_monthly_transaction_analytics(user, request, months=12):
    """
    Get comprehensive monthly analytics for transactions based on the active business profile
    
    Args:
        user: Django User instance
        request: Django request object (to get active business profile from session)
        months: Number of months to look back (default: 12)
    
    Returns:
        dict: Contains monthly data for active transactions, values, and upcoming closings
    """
    try:
        from core.models import Transaction
        from core.utils.profile_utils import get_active_business_profile
        
        end_date = timezone.now().date()
        start_date = end_date - timedelta(days=months*30)
        
        # Get the active business profile from session
        active_profile = get_active_business_profile(request)
        
        if not active_profile:
            # If no active profile, return empty data
            transactions = Transaction.objects.none()
        else:
            # Get transactions for the active business profile only
            transactions = Transaction.objects.filter(startup=active_profile.business_profile)
        
        # 1. Monthly Active Transactions
        active_by_month = transactions.filter(
            status='ACTIVE',
            created_at__date__gte=start_date
        ).extra(
            select={'month': "DATE_TRUNC('month', core_transaction.created_at)"}
        ).values('month').annotate(
            active_count=Count('id')
        ).order_by('month')
        
        # 2. Monthly Transaction Values (grouped by currency)
        values_by_month = transactions.filter(
            created_at__date__gte=start_date
        ).extra(
            select={'month': "DATE_TRUNC('month', core_transaction.created_at)"}
        ).values('month', 'currency').annotate(
            total_value=Sum('target_size')
        ).order_by('month', 'currency')
        
        # 3. Monthly Upcoming Closings
        upcoming_by_month = transactions.filter(
            status='ACTIVE',
            target_closing_date__gte=start_date
        ).extra(
            select={'month': "DATE_TRUNC('month', core_transaction.target_closing_date)"}
        ).values('month').annotate(
            upcoming_count=Count('id')
        ).order_by('month')
        
        # Format data for charts
        formatted_data = _format_analytics_data(active_by_month, values_by_month, upcoming_by_month, months)
        
        return formatted_data
        
    except Exception as e:
        logger.error(f"Error getting monthly analytics: {str(e)}")
        return {
            'active_transactions': {'labels': [], 'data': []},
            'transaction_values': {'labels': [], 'data': []},
            'upcoming_closings': {'labels': [], 'data': []}
        }

def _format_analytics_data(active_data, values_data, upcoming_data, months):
    """
    Format analytics data for chart consumption
    """
    # Generate month labels for the requested period
    end_date = timezone.now().date()
    start_date = end_date - timedelta(days=months*30)
    
    month_labels = []
    current_date = start_date.replace(day=1)
    while current_date <= end_date:
        month_labels.append(current_date.strftime('%b %Y'))
        if current_date.month == 12:
            current_date = current_date.replace(year=current_date.year + 1, month=1, day=1)
        else:
            current_date = current_date.replace(month=current_date.month + 1, day=1)
    
    # Format active transactions data
    active_dict = {item['month'].strftime('%b %Y'): item['active_count'] for item in active_data}
    active_values = [active_dict.get(label, 0) for label in month_labels]
    
    # Format transaction values data (sum across all currencies)
    values_dict = defaultdict(float)
    for item in values_data:
        month_key = item['month'].strftime('%b %Y')
        values_dict[month_key] += float(item['total_value'] or 0)
    values_data_list = [values_dict.get(label, 0) for label in month_labels]
    
    # Format upcoming closings data
    upcoming_dict = {item['month'].strftime('%b %Y'): item['upcoming_count'] for item in upcoming_data}
    upcoming_values = [upcoming_dict.get(label, 0) for label in month_labels]
    
    return {
        'active_transactions': {
            'labels': month_labels,
            'data': active_values
        },
        'transaction_values': {
            'labels': month_labels,
            'data': values_data_list
        },
        'upcoming_closings': {
            'labels': month_labels,
            'data': upcoming_values
        }
    }

def get_transaction_analytics_summary(user, request):
    """
    Get current summary statistics for transactions based on the active business profile
    
    Args:
        user: Django User instance
        request: Django request object (to get active business profile from session)
    
    Returns:
        dict: Current totals and counts with consolidated currency values
    """
    try:
        from core.models import Transaction
        from core.utils.profile_utils import get_active_business_profile
        from django.db.models import Sum
        
        # Get the active business profile from session
        active_profile = get_active_business_profile(request)
        
        if not active_profile:
            # If no active profile, return empty data
            transactions = Transaction.objects.none()
        else:
            # Get transactions for the active business profile only
            transactions = Transaction.objects.filter(startup=active_profile.business_profile)
        
        # Current active transactions count
        active_count = transactions.filter(status='ACTIVE').count()
        
        # Get only active transactions for value calculations
        active_transactions = transactions.filter(status='ACTIVE')
        
        # Get active transactions grouped by currency
        transaction_values_by_currency = {}
        currencies = list(active_transactions.values_list('currency', flat=True).distinct())
        
        # Prioritized currencies for display order
        prioritized_currencies = ['USD', 'EUR', 'GBP', 'JPY', 'CNY', 'AED']
        
        def get_currency_priority(currency):
            if currency in prioritized_currencies:
                return prioritized_currencies.index(currency)
            return len(prioritized_currencies) + currency
        
        currencies.sort(key=get_currency_priority)
        
        # Store original amounts by currency (only for active transactions)
        for currency in currencies:
            currency_total = active_transactions.filter(currency=currency).aggregate(
                total=Sum('target_size')
            )['total'] or 0
            if currency_total > 0:
                transaction_values_by_currency[currency] = currency_total
        
        # Calculate consolidated totals - convert all transactions to each major currency
        consolidated_totals = {}
        
        # Target currencies to show consolidated totals for (currencies that appear in transactions or major currencies)
        target_currencies = list(set(currencies) | set(['USD', 'EUR', 'GBP', 'AED']))
        target_currencies.sort(key=get_currency_priority)
        
        for target_currency in target_currencies:
            total_in_target_currency = Decimal('0')
            
            # Convert each currency's total to the target currency and sum
            for source_currency, amount in transaction_values_by_currency.items():
                converted_amount = convert_currency(amount, source_currency, target_currency)
                total_in_target_currency += converted_amount
            
            # Only include currencies with actual values
            if total_in_target_currency > 0:
                consolidated_totals[target_currency] = total_in_target_currency
        
        # Upcoming closings (next 30 days)
        thirty_days = timezone.now().date() + timedelta(days=30)
        upcoming_count = transactions.filter(
            status='ACTIVE',
            target_closing_date__lte=thirty_days,
            target_closing_date__gte=timezone.now().date()
        ).count()
        
        return {
            'active_transactions_count': active_count,
            'transaction_values_by_currency': OrderedDict(
                [(currency, transaction_values_by_currency[currency]) 
                 for currency in currencies if currency in transaction_values_by_currency]
            ),
            'consolidated_transaction_totals': OrderedDict(consolidated_totals),
            'upcoming_closings_count': upcoming_count
        }
        
    except Exception as e:
        logger.error(f"Error getting transaction summary: {str(e)}")
        return {
            'active_transactions_count': 0,
            'transaction_values_by_currency': {},
            'consolidated_transaction_totals': {},
            'upcoming_closings_count': 0
        }
