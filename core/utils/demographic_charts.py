"""
Utility functions for generating demographic analysis charts from CSV data
"""

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import plotly.offline as pyo
import json
import boto3
from django.conf import settings
import logging
from .chart_cache import cache_chart_data, get_cache_key, get_cached_chart, set_cached_chart

logger = logging.getLogger(__name__)


def get_csv_from_s3(bucket_name, file_key):
    """
    Fetch CSV file from S3 bucket
    
    Args:
        bucket_name (str): S3 bucket name
        file_key (str): S3 object key (path to file)
        
    Returns:
        pandas.DataFrame: DataFrame containing the CSV data
    """
    try:
        # Initialize S3 client with minimal configuration
        s3_client = boto3.client(
            's3',
            region_name='us-east-1'  # Default region
        )
        
        # Get the object from S3
        response = s3_client.get_object(Bucket=bucket_name, Key=file_key)
        
        # Read CSV into DataFrame
        df = pd.read_csv(response['Body'])
        
        logger.info(f"Successfully loaded CSV from S3: {bucket_name}/{file_key}")
        logger.info(f"Loaded {len(df)} rows with columns: {list(df.columns)}")
        return df
        
    except Exception as e:
        logger.warning(f"Could not load CSV from S3: {e}. Returning empty DataFrame.")
        # Return empty DataFrame; caller will decide on appropriate fallback
        return pd.DataFrame()


@cache_chart_data
def create_demographic_analysis_chart(df, startup_id=None):
    """
    Create demographic analysis visualization using pie charts
    
    Args:
        df: DataFrame from the CSV file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    try:
        # Prepare data for pie charts
        # Since the CSV structure might be different, let's adapt the data
        
        # Gender distribution
        if 'male_count' in df.columns and 'female_count' in df.columns:
            gender_data = {
                'Male': df['male_count'].sum(),
                'Female': df['female_count'].sum()
            }
        else:
            gender_data = {'Male': 50, 'Female': 50}  # Default data
        
        # Borrower type distribution  
        if 'individual_count' in df.columns and 'sme_count' in df.columns:
            type_data = {
                'Individual': df['individual_count'].sum(),
                'SME': df['sme_count'].sum()
            }
        else:
            type_data = {'Individual': 70, 'SME': 30}  # Default data
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Borrower Distribution by Gender', 
                          'Borrower Type Distribution',
                          'Geographic Distribution',
                          'Age vs Income Analysis'),
            specs=[[{"type": "pie"}, {"type": "pie"}],
                   [{"type": "bar"}, {"type": "scatter"}]]
        )
        
        # Plot 1: Gender Distribution
        fig.add_trace(
            go.Pie(
                labels=list(gender_data.keys()),
                values=list(gender_data.values()),
                name="Gender Distribution",
                showlegend=True
            ),
            row=1, col=1
        )
        
        # Plot 2: Borrower Type Distribution
        fig.add_trace(
            go.Pie(
                labels=list(type_data.keys()),
                values=list(type_data.values()),
                name="Type Distribution",
                showlegend=False
            ),
            row=1, col=2
        )
        
        # Plot 3: Geographic Distribution (Countries and Cities)
        if 'countries_count' in df.columns and 'cities_count' in df.columns:
            geo_categories = ['Countries', 'Cities']
            geo_values = [df['countries_count'].mean(), df['cities_count'].mean()]
        else:
            geo_categories = ['Countries', 'Cities']
            geo_values = [15, 45]  # Default data
            
        fig.add_trace(
            go.Bar(
                x=geo_categories,
                y=geo_values,
                name='Geographic Distribution',
                marker_color=['lightblue', 'lightgreen'],
                showlegend=False
            ),
            row=2, col=1
        )
        
        # Plot 4: Age vs Income scatter
        if 'avg_age' in df.columns and 'avg_income' in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df['avg_age'],
                    y=df['avg_income'],
                    mode='markers',
                    marker=dict(size=10, color='red', opacity=0.6),
                    name='Age vs Income',
                    showlegend=False
                ),
                row=2, col=2
            )
        else:
            # Default scatter data
            import numpy as np
            ages = np.random.normal(35, 10, 50)
            incomes = ages * 1200 + np.random.normal(0, 5000, 50)
            fig.add_trace(
                go.Scatter(
                    x=ages,
                    y=incomes,
                    mode='markers',
                    marker=dict(size=8, color='red', opacity=0.6),
                    name='Age vs Income',
                    showlegend=False
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Borrower Demographic Analysis",
            title_x=0.5,
            height=800,
            showlegend=True
        )
        
        # Update axes for the scatter plot
        fig.update_xaxes(title_text="Age", row=2, col=2)
        fig.update_yaxes(title_text="Income", row=2, col=2)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating demographic analysis chart: {e}")
        return f"<div class='alert alert-danger'>Error creating chart: {str(e)}</div>"


@cache_chart_data
def create_demographic_bar_charts(df, startup_id=None):
    """
    Create demographic analysis with bar charts for better comparison
    
    Args:
        df: DataFrame from the CSV file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    try:
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Total Borrowers vs Lenders', 
                          'Average Age Distribution',
                          'Average Income Analysis',
                          'Geographic Coverage'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Borrowers vs Lenders
        if 'total_borrowers' in df.columns and 'total_lenders' in df.columns:
            categories = ['Borrowers', 'Lenders']
            values = [df['total_borrowers'].sum(), df['total_lenders'].sum()]
        else:
            categories = ['Borrowers', 'Lenders']
            values = [1000, 500]  # Default data
            
        fig.add_trace(
            go.Bar(
                x=categories,
                y=values,
                name='Borrowers vs Lenders',
                marker_color=['lightblue', 'lightcoral'],
                text=values,
                textposition='auto',
                showlegend=False
            ),
            row=1, col=1
        )
        
        # Plot 2: Average Age
        if 'avg_age' in df.columns:
            age_data = df['avg_age'].dropna()
            fig.add_trace(
                go.Histogram(
                    x=age_data,
                    name='Age Distribution',
                    marker_color='lightgreen',
                    showlegend=False
                ),
                row=1, col=2
            )
        else:
            # Default age distribution
            import numpy as np
            ages = np.random.normal(35, 10, 100)
            fig.add_trace(
                go.Histogram(
                    x=ages,
                    name='Age Distribution',
                    marker_color='lightgreen',
                    showlegend=False
                ),
                row=1, col=2
            )
        
        # Plot 3: Average Income
        if 'avg_income' in df.columns:
            income_data = df['avg_income'].dropna()
            fig.add_trace(
                go.Histogram(
                    x=income_data,
                    name='Income Distribution',
                    marker_color='lightyellow',
                    showlegend=False
                ),
                row=2, col=1
            )
        else:
            # Default income distribution
            import numpy as np
            incomes = np.random.normal(50000, 15000, 100)
            fig.add_trace(
                go.Histogram(
                    x=incomes,
                    name='Income Distribution',
                    marker_color='lightyellow',
                    showlegend=False
                ),
                row=2, col=1
            )
        
        # Plot 4: Geographic Coverage
        if 'countries_count' in df.columns and 'cities_count' in df.columns:
            geo_categories = ['Countries', 'Cities']
            geo_values = [df['countries_count'].mean(), df['cities_count'].mean()]
        else:
            geo_categories = ['Countries', 'Cities'] 
            geo_values = [15, 45]  # Default data
            
        fig.add_trace(
            go.Bar(
                x=geo_categories,
                y=geo_values,
                name='Geographic Coverage',
                marker_color=['purple', 'orange'],
                text=[f"{val:.0f}" for val in geo_values],
                textposition='auto',
                showlegend=False
            ),
            row=2, col=2
        )
        
        # Update layout
        fig.update_layout(
            title_text="Demographic Analysis Overview",
            title_x=0.5,
            height=800,
            showlegend=False
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Count", row=1, col=1)
        fig.update_yaxes(title_text="Frequency", row=1, col=2)
        fig.update_yaxes(title_text="Frequency", row=2, col=1)
        fig.update_yaxes(title_text="Count", row=2, col=2)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating demographic bar charts: {e}")
        return f"<div class='alert alert-danger'>Error creating chart: {str(e)}</div>"


def get_latest_s3_folder(bucket_name, prefix):
    """
    Get the latest folder in S3 based on folder name (date format)
    
    Args:
        bucket_name (str): S3 bucket name
        prefix (str): Prefix to search under (e.g., 'athena-results/')
        
    Returns:
        str: Latest folder path or None if not found
    """
    try:
        s3_client = boto3.client('s3', region_name='us-east-1')
        
        # List objects with the prefix
        response = s3_client.list_objects_v2(
            Bucket=bucket_name,
            Prefix=prefix,
            Delimiter='/'
        )
        
        # Extract folder names from common prefixes
        folders = []
        if 'CommonPrefixes' in response:
            for prefix_info in response['CommonPrefixes']:
                folder_path = prefix_info['Prefix']
                # Extract the date folder name (e.g., '2025-08-21' from 'athena-results/2025-08-21/')
                folder_name = folder_path.rstrip('/').split('/')[-1]
                if folder_name and '-' in folder_name:  # Basic date format check
                    folders.append(folder_name)
        
        # Sort folders in descending order to get the latest
        if folders:
            latest_folder = sorted(folders, reverse=True)[0]
            logger.info(f"Found latest folder: {latest_folder}")
            return latest_folder
        else:
            logger.warning(f"No folders found in {bucket_name}/{prefix}")
            return None
            
    except Exception as e:
        logger.error(f"Error finding latest S3 folder: {e}")
        return None


def find_demographic_file(bucket_name, folder_path):
    """
    Find the demographic CSV file in the S3 folder
    
    Args:
        bucket_name (str): S3 bucket name
        folder_path (str): Folder path in S3
        
    Returns:
        str: File key if found, None otherwise
    """
    try:
        s3_client = boto3.client('s3', region_name='us-east-1')
        
        # List files in the folder
        response = s3_client.list_objects_v2(
            Bucket=bucket_name,
            Prefix=folder_path
        )
        
        if 'Contents' in response:
            # Look for demographic-related CSV files
            demographic_keywords = [
                'borrower_demographics_summary.csv',
                'borrowers_demographic_sum.csv', 
                'demographic_summary.csv',
                'borrower_demographic.csv'
            ]
            
            for obj in response['Contents']:
                file_key = obj['Key']
                filename = file_key.split('/')[-1].lower()
                
                if filename in [kw.lower() for kw in demographic_keywords]:
                    logger.info(f"Found demographic file: {file_key}")
                    return file_key
            
            # If no exact match, look for any file with 'demographic' in the name
            for obj in response['Contents']:
                file_key = obj['Key']
                filename = file_key.split('/')[-1].lower()
                
                if 'demographic' in filename and filename.endswith('.csv'):
                    logger.info(f"Found demographic file (partial match): {file_key}")
                    return file_key
        
        logger.warning(f"No demographic files found in {folder_path}")
        return None
        
    except Exception as e:
        logger.error(f"Error finding demographic file: {e}")
        return None


def get_geographic_data(startup_id=None):
    """
    Fetch geographic location data for visualizations
    
    Args:
        startup_id (str, optional): Specific startup ID to filter data
        
    Returns:
        pandas.DataFrame: Geographic data
    """
    try:
        # S3 configuration
        bucket_name = 'dev-waafir-parquet-storage'
        base_prefix = 'athena-results/'
        
        # Get the latest available folder
        latest_folder = get_latest_s3_folder(bucket_name, base_prefix)
        
        if latest_folder:
            file_key = f'{base_prefix}{latest_folder}/borrower_location_analytics.csv'
            logger.info(f"Loading geographic data from: {file_key}")
            
            # Fetch data from S3
            df = get_csv_from_s3(bucket_name, file_key)
            
            if df.empty:
                logger.warning("No geographic data found, creating sample data")
                # Create sample geographic data
                sample_geo_data = {
                    'location_country': ['Kenya', 'Uganda', 'Tanzania', 'Rwanda', 'Kenya', 'Uganda'],
                    'location_details': ['Urban', 'Rural', 'Urban', 'Urban', 'Rural', 'Urban'],
                    'borrower_count': [45000, 25000, 18000, 8000, 35000, 15000],
                    'total_loans': [12500, 7800, 5200, 2100, 9800, 4200],
                    'total_loan_amount': [1250000, 780000, 520000, 210000, 980000, 420000],
                    'avg_loan_amount': [2800, 3100, 2900, 2600, 2800, 2800],
                    'avg_interest_rate': [18.5, 19.2, 18.1, 17.8, 18.7, 18.3]
                }
                df = pd.DataFrame(sample_geo_data)
        else:
            logger.warning("No folders found, using sample geographic data")
            # Create sample data as fallback
            sample_geo_data = {
                'location_country': ['Kenya', 'Uganda', 'Tanzania', 'Rwanda', 'Kenya', 'Uganda'],
                'location_details': ['Urban', 'Rural', 'Urban', 'Urban', 'Rural', 'Urban'],
                'borrower_count': [45000, 25000, 18000, 8000, 35000, 15000],
                'total_loans': [12500, 7800, 5200, 2100, 9800, 4200],
                'total_loan_amount': [1250000, 780000, 520000, 210000, 980000, 420000],
                'avg_loan_amount': [2800, 3100, 2900, 2600, 2800, 2800],
                'avg_interest_rate': [18.5, 19.2, 18.1, 17.8, 18.7, 18.3]
            }
            df = pd.DataFrame(sample_geo_data)
        
        # If startup_id is provided, filter data (assuming there's a startup_id column)
        if startup_id and 'startup_id' in df.columns:
            df = df[df['startup_id'] == startup_id]
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting geographic data: {e}")
        # Return sample data on error
        sample_geo_data = {
            'location_country': ['Kenya', 'Uganda', 'Tanzania', 'Rwanda'],
            'location_details': ['Urban', 'Rural', 'Urban', 'Urban'],
            'borrower_count': [45000, 25000, 18000, 8000],
            'total_loans': [12500, 7800, 5200, 2100],
            'total_loan_amount': [1250000, 780000, 520000, 210000],
            'avg_loan_amount': [2800, 3100, 2900, 2600],
            'avg_interest_rate': [18.5, 19.2, 18.1, 17.8]
        }
        return pd.DataFrame(sample_geo_data)


def get_pricing_trends_data(startup_id=None):
    """
    Fetch pricing trends data for visualizations
    
    Args:
        startup_id (str, optional): Specific startup ID to filter data
        
    Returns:
        pandas.DataFrame: Pricing trends data
    """
    try:
        # S3 configuration
        bucket_name = 'dev-waafir-parquet-storage'
        base_prefix = 'athena-results/'
        
        # Get the latest available folder
        latest_folder = get_latest_s3_folder(bucket_name, base_prefix)
        
        if latest_folder:
            file_key = f'{base_prefix}{latest_folder}/pricing_trends.csv'
            logger.info(f"Loading pricing trends data from: {file_key}")
            
            # Fetch data from S3
            df = get_csv_from_s3(bucket_name, file_key)
            
            # Validate schema; if missing expected columns, treat as empty
            expected_cols = {
                'month', 'avg_interest_rate', 'loan_count',
                'avg_loan_amount', 'min_loan_amount', 'max_loan_amount'
            }
            if df.empty or not expected_cols.issubset(set(df.columns)):
                logger.warning("Pricing data missing expected columns or empty; returning empty DataFrame")
                return pd.DataFrame()  # Return empty DataFrame instead of sample data
        else:
            logger.warning("No folders found, returning empty DataFrame")
            return pd.DataFrame()  # Return empty DataFrame instead of sample data
        
        # If startup_id is provided, filter data (assuming there's a startup_id column)
        if startup_id and 'startup_id' in df.columns:
            df = df[df['startup_id'] == startup_id]
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting pricing trends data: {e}")
        return pd.DataFrame()  # Return empty DataFrame on error


def get_loan_status_evolution_data(startup_id=None):
    """
    Fetch loan status evolution data (loan_status_evolution.csv) from latest S3 folder
    Returns a DataFrame with columns like the provided query output.
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        base_prefix = 'athena-results/'
        latest_folder = get_latest_s3_folder(bucket_name, base_prefix)
        if not latest_folder:
            logger.warning("No folders found for loan status evolution")
            return pd.DataFrame()
        file_key = f"{base_prefix}{latest_folder}/loan_status_evolution.csv"
        logger.info(f"Loading loan status evolution data from: {file_key}")
        df = get_csv_from_s3(bucket_name, file_key)
        expected = {
            'origination_month', 'loan_status', 'loan_purpose', 'loan_count',
            'total_amount', 'avg_amount', 'avg_interest_rate', 'min_amount', 'max_amount'
        }
        if df.empty or not expected.issubset(set(df.columns)):
            logger.warning("Loan status evolution CSV missing expected columns or empty")
            return pd.DataFrame()
        # Normalize month for sorting
        df = df.copy()
        df['origination_month_dt'] = pd.to_datetime(df['origination_month'], format='%Y-%m', errors='coerce')
        df = df.dropna(subset=['origination_month_dt']).sort_values('origination_month_dt')
        df['origination_month'] = df['origination_month_dt'].dt.strftime('%Y-%m')
        return df
    except Exception as e:
        logger.error(f"Error getting loan status evolution data: {e}")
        return pd.DataFrame()

@cache_chart_data
def create_loan_status_evolution_chart(df: pd.DataFrame, startup_id=None):
    """
    Creates a scatter plot of loan count evolution over months.
    Y-axis: loan_count (number of loans)
    X-axis: origination_month
    """
    import plotly.offline as pyo
    
    if df.empty:
        return '<div class="alert alert-info">No Data Available</div>'
    
    try:
        # Debug: Print data info
        print("DEBUG - Loan Status Evolution Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data:")
        print(df[['origination_month', 'loan_status', 'loan_count']].to_string())
        
        # Ensure loan_count is numeric and convert to standard Python types
        df_clean = df.copy()
        df_clean['loan_count'] = pd.to_numeric(df_clean['loan_count'], errors='coerce')
        
        # Convert to standard Python types to avoid serialization issues
        df_clean['loan_count'] = df_clean['loan_count'].astype(float).round().astype(int)
        df_clean['origination_month'] = df_clean['origination_month'].astype(str)
        
        print("Cleaned data:")
        print(df_clean[['origination_month', 'loan_status', 'loan_count']].to_string())
        print(f"loan_count dtype after cleaning: {df_clean['loan_count'].dtype}")
        print(f"loan_count values after cleaning: {df_clean['loan_count'].values}")
        
        # Calculate y-axis range
        min_val = int(df_clean['loan_count'].min())
        max_val = int(df_clean['loan_count'].max())
        y_range = [0, int(max_val * 1.1)]
        
        print(f"DEBUG - Y-axis range: {y_range}")
        
        # Use go.Scatter directly for better control
        import plotly.graph_objects as go
        
        fig = go.Figure()
        
        # Get unique loan statuses
        statuses = df_clean['loan_status'].unique()
        colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd']
        
        for i, status in enumerate(statuses):
            status_data = df_clean[df_clean['loan_status'] == status]
            
            # Convert to lists to ensure proper data types
            x_values = status_data['origination_month'].tolist()
            y_values = status_data['loan_count'].tolist()
            
            print(f"Status '{status}' - X values: {x_values}")
            print(f"Status '{status}' - Y values: {y_values}")
            
            fig.add_trace(go.Scatter(
                x=x_values,
                y=y_values,
                mode='lines+markers',
                name=status,
                line=dict(color=colors[i % len(colors)], width=3),
                marker=dict(size=8),
                hovertemplate=(
                    f'<b>{status}</b><br>' +
                    'Month: %{x}<br>' +
                    'Loans: %{y:,.0f}<br>' +
                    '<extra></extra>'
                )
            ))
        
        fig.update_layout(
            title="Loan Status Evolution (Number of Loans)",
            xaxis=dict(
                title="Month",
                tickangle=-45
            ),
            yaxis=dict(
                title="Number of Loans",
                range=y_range,
                tickformat=',.0f'
            ),
            template='plotly_white',
            height=500,
            hovermode='x unified'
        )
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating loan status evolution chart: {e}")
        return '<div class="alert alert-warning">Error generating chart</div>'


@cache_chart_data
def create_loan_status_percentage_chart(df: pd.DataFrame, startup_id=None):
    """
    Creates a scatter plot of loan percentage evolution over months.
    Y-axis: percentage of loans
    X-axis: origination_month
    """
    import plotly.offline as pyo
    
    if df.empty:
        return '<div class="alert alert-info">No Data Available</div>'
    
    try:
        # Ensure loan_count is numeric
        df_clean = df.copy()
        df_clean['loan_count'] = pd.to_numeric(df_clean['loan_count'], errors='coerce')
        
        print("DEBUG - Loan Status Percentage Data:")
        print("Input data:")
        print(df_clean[['origination_month', 'loan_status', 'loan_count']].to_string())
        
        # Use the provided logic for percentage calculation
        monthly_status = df_clean.groupby(['origination_month', 'loan_status']).agg({
            'loan_count': 'sum'
        }).reset_index()
        
        print("Monthly status aggregated:")
        print(monthly_status.to_string())
        
        # Calculate percentages
        monthly_totals = monthly_status.groupby('origination_month')['loan_count'].sum().reset_index()
        monthly_totals.rename(columns={'loan_count': 'total_loans'}, inplace=True)
        
        print("Monthly totals:")
        print(monthly_totals.to_string())
        
        monthly_status = monthly_status.merge(monthly_totals, on='origination_month')
        monthly_status['percentage'] = (monthly_status['loan_count'] / monthly_status['total_loans'] * 100).round(2)
        
        print("Final monthly status with percentages:")
        print(monthly_status.to_string())
        
        # Color mapping for loan statuses
        status_colors = {
            'Active': '#2E8B57',
            'PaidOff': '#4169E1', 
            'Defaulted': '#DC143C',
            'WrittenOff': '#8B0000'
        }
        
        import plotly.graph_objects as go
        
        fig = go.Figure()
        
        for status in monthly_status['loan_status'].unique():
            data = monthly_status[monthly_status['loan_status'] == status]
            
            # Convert to lists to ensure proper data types
            x_values = data['origination_month'].tolist()
            y_values = data['percentage'].tolist()
            
            print(f"Status '{status}' - X values: {x_values}")
            print(f"Status '{status}' - Y values: {y_values}")
            
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=y_values,
                    mode='lines',
                    stackgroup='one',
                    name=status,
                    line=dict(color=status_colors.get(status, '#808080')),
                    fill='tonexty',
                    hovertemplate=(
                        f'<b>{status}</b><br>' +
                        'Month: %{x}<br>' +
                        'Percentage: %{y:.1f}%<br>' +
                        '<extra></extra>'
                    )
                )
            )
        
        fig.update_layout(
            title="Loan Status Distribution Over Time (Percentage)",
            title_x=0.5,
            xaxis_title="Origination Month",
            yaxis_title="Percentage (%)",
            yaxis=dict(
                range=[0, 100],
                tickformat='.0f',
                ticksuffix="%"
            ),
            height=500,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            template='plotly_white'
        )
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating loan status percentage chart: {e}")
        return '<div class="alert alert-warning">Error generating chart</div>'

def get_demographic_data(startup_id=None):
    """
    Fetch demographic data for a specific startup or all data
    
    Args:
        startup_id (str, optional): Specific startup ID to filter data
        
    Returns:
        pandas.DataFrame: Demographic data
    """
    try:
        # S3 configuration
        bucket_name = 'dev-waafir-parquet-storage'
        base_prefix = 'athena-results/'
        
        # Get the latest available folder
        latest_folder = get_latest_s3_folder(bucket_name, base_prefix)
        
        if latest_folder:
            folder_path = f'{base_prefix}{latest_folder}/'
            logger.info(f"Using latest folder: {latest_folder}")
            
            # Find the demographic file in the folder
            file_key = find_demographic_file(bucket_name, folder_path)
            
            if file_key:
                # Fetch data from S3
                df = get_csv_from_s3(bucket_name, file_key)
            else:
                logger.warning("No demographic file found, using sample data")
                return pd.DataFrame()  # Will trigger sample data generation
        else:
            logger.warning("No folders found, using sample data")
            return pd.DataFrame()  # Will trigger sample data generation
        
        # If startup_id is provided, filter data (assuming there's a startup_id column)
        if startup_id and 'startup_id' in df.columns:
            df = df[df['startup_id'] == startup_id]
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting demographic data: {e}")
        return pd.DataFrame()


# def create_loan_status_evolution_chart(df):
#     """
#     Create loan status evolution chart showing loan counts over time by status
    
#     Args:
#         df: DataFrame with columns: origination_month, loan_status, loan_count, etc.
        
#     Returns:
#         str: HTML string containing the Plotly chart
#     """
#     try:
#         if df.empty:
#             return "<div class='alert alert-info'>No loan status evolution data available.</div>"
        
#         # Validate required columns
#         required_cols = ['origination_month', 'loan_status', 'loan_count']
#         if not all(col in df.columns for col in required_cols):
#             return "<div class='alert alert-warning'>Missing required columns for loan status chart.</div>"
        
#         # Debug: Print the actual data
#         print("DEBUG - Loan Status Data:")
#         print(df[['origination_month', 'loan_status', 'loan_count']].head(10))
#         print(f"Data types: {df[['origination_month', 'loan_status', 'loan_count']].dtypes}")
        
#         # Sort by month chronologically and ensure loan_count is numeric
#         df_sorted = df.copy()
#         df_sorted['month_dt'] = pd.to_datetime(df_sorted['origination_month'], format='%Y-%m')
#         df_sorted = df_sorted.sort_values('month_dt')
        
#         # Ensure loan_count is numeric
#         df_sorted['loan_count'] = pd.to_numeric(df_sorted['loan_count'], errors='coerce')
        
#         # Create the figure
#         fig = go.Figure()
        
#         # Status colors
#         status_colors = {
#             'Active': '#2E8B57',
#             'PaidOff': '#4169E1', 
#             'Defaulted': '#DC143C',
#             'WrittenOff': '#8B0000'
#         }
        
#         # Get unique statuses
#         statuses = df_sorted['loan_status'].unique()
        
#         # Add traces for each status
#         for status in statuses:
#             status_data = df_sorted[df_sorted['loan_status'] == status].copy()
            
#             # Debug: Print status data
#             print(f"DEBUG - Status '{status}' data:")
#             print(status_data[['origination_month', 'loan_count']])
            
#             # Debug: Print min/max values for this status
#             print(f"DEBUG - Status '{status}' min/max loan_count: {status_data['loan_count'].min()} / {status_data['loan_count'].max()}")
            
#             fig.add_trace(
#                 go.Scatter(
#                     x=status_data['origination_month'],
#                     y=status_data['loan_count'],
#                     mode='lines+markers',
#                     name=status,
#                     line=dict(color=status_colors.get(status, '#666666'), width=3),
#                     marker=dict(size=8),
#                     hovertemplate=(
#                         '<b>' + status + '</b><br>' +
#                         'Month: %{x}<br>' +
#                         'Loans: %{y:,.0f}<br>' +
#                         '<extra></extra>'
#                     )
#                 )
#             )
        
#         # Update layout
#         fig.update_layout(
#             title="Loan Status Evolution Over Time",
#             title_x=0.5,
#             xaxis_title="Month",
#             yaxis_title="Number of Loans",
#             height=500,
#             showlegend=True,
#             legend=dict(
#                 orientation="h",
#                 yanchor="bottom",
#                 y=1.02,
#                 xanchor="right",
#                 x=1
#             ),
#             template='plotly_white',
#             hovermode='x unified'
#         )
        
#         # Format axes - ensure y-axis shows actual numbers
#         fig.update_xaxes(showgrid=True)
#         fig.update_yaxes(
#             showgrid=True, 
#             tickformat=',.0f',
#             rangemode='tozero',
#             autorange=True,
#             type='linear'
#         )
        
#         return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
#     except Exception as e:
#         logger.error(f"Error creating loan status evolution chart: {e}")
#         return f"<div class='alert alert-danger'>Error creating chart: {str(e)}</div>"


# def create_loan_status_percentage_chart(df):
#     """
#     Create loan status percentage distribution chart over time
    
#     Args:
#         df: DataFrame with columns: origination_month, loan_status, loan_count, etc.
        
#     Returns:
#         str: HTML string containing the Plotly chart
#     """
#     try:
#         if df.empty:
#             return "<div class='alert alert-info'>No loan status distribution data available.</div>"
        
#         # Validate required columns
#         required_cols = ['origination_month', 'loan_status', 'loan_count']
#         if not all(col in df.columns for col in required_cols):
#             return "<div class='alert alert-warning'>Missing required columns for loan status percentage chart.</div>"
        
#         # Sort by month chronologically
#         df_sorted = df.copy()
#         df_sorted['month_dt'] = pd.to_datetime(df_sorted['origination_month'], format='%Y-%m')
#         df_sorted = df_sorted.sort_values('month_dt')
        
#         # Calculate total loans per month
#         monthly_totals = df_sorted.groupby('origination_month')['loan_count'].sum().reset_index()
#         monthly_totals.rename(columns={'loan_count': 'total_loans'}, inplace=True)
        
#         # Merge with original data and calculate percentages
#         df_with_totals = df_sorted.merge(monthly_totals, on='origination_month')
#         df_with_totals['percentage'] = (df_with_totals['loan_count'] / df_with_totals['total_loans'] * 100).round(2)
        
#         # Create the figure
#         fig = go.Figure()
        
#         # Status colors
#         status_colors = {
#             'Active': '#2E8B57',
#             'PaidOff': '#4169E1',
#             'Defaulted': '#DC143C', 
#             'WrittenOff': '#8B0000'
#         }
        
#         # Get unique statuses
#         statuses = df_with_totals['loan_status'].unique()
        
#         # Add traces for each status
#         for status in statuses:
#             status_data = df_with_totals[df_with_totals['loan_status'] == status]
            
#             fig.add_trace(
#                 go.Scatter(
#                     x=status_data['origination_month'],
#                     y=status_data['percentage'],
#                     mode='lines+markers',
#                     name=status,
#                     line=dict(color=status_colors.get(status, '#666666'), width=3),
#                     marker=dict(size=8),
#                     hovertemplate=(
#                         '<b>%{fullData.name}</b><br>' +
#                         'Month: %{x}<br>' +
#                         'Percentage: %{y:.1f}%<br>' +
#                         '<extra></extra>'
#                     )
#                 )
#             )
        
#         # Update layout
#         fig.update_layout(
#             title="Loan Status Distribution Over Time (Percentage)",
#             title_x=0.5,
#             xaxis_title="Month",
#             yaxis_title="Percentage (%)",
#             height=500,
#             showlegend=True,
#             legend=dict(
#                 orientation="h",
#                 yanchor="bottom", 
#                 y=1.02,
#                 xanchor="right",
#                 x=1
#             ),
#             template='plotly_white',
#             hovermode='x unified'
#         )
        
#         # Format axes
#         fig.update_xaxes(showgrid=True)
#         fig.update_yaxes(showgrid=True, range=[0, 100], tickformat='.1f')
        
#         return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
#     except Exception as e:
#         logger.error(f"Error creating loan status percentage chart: {e}")
#         return f"<div class='alert alert-danger'>Error creating chart: {str(e)}</div>"


@cache_chart_data
def create_geographic_distribution_chart(df, startup_id=None):
    """
    Create geographic distribution visualization
    
    Args:
        df: DataFrame from the borrower_location_analytics.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    try:
        # Create subplots
        fig = make_subplots(
            rows=1, cols=2,
            subplot_titles=('Borrower Distribution by Country', 
                          'Urban vs Rural Distribution'),
            specs=[[{"type": "pie"}, {"type": "pie"}]]
        )
        
        # Plot 1: Country Distribution
        if 'location_country' in df.columns and 'borrower_count' in df.columns:
            country_dist = df.groupby('location_country').agg({'borrower_count': 'sum'}).reset_index()
            fig.add_trace(
                go.Pie(
                    labels=country_dist['location_country'],
                    values=country_dist['borrower_count'],
                    name="Country Distribution",
                    showlegend=True
                ),
                row=1, col=1
            )
        else:
            # Default country data
            fig.add_trace(
                go.Pie(
                    labels=['Kenya', 'Uganda', 'Tanzania', 'Rwanda'],
                    values=[80000, 40000, 18000, 8000],
                    name="Country Distribution",
                    showlegend=True
                ),
                row=1, col=1
            )
        
        # Plot 2: Urban vs Rural Distribution
        if 'location_details' in df.columns and 'borrower_count' in df.columns:
            urban_rural = df.groupby('location_details').agg({'borrower_count': 'sum'}).reset_index()
            fig.add_trace(
                go.Pie(
                    labels=urban_rural['location_details'],
                    values=urban_rural['borrower_count'],
                    name="Urban vs Rural",
                    showlegend=False
                ),
                row=1, col=2
            )
        else:
            # Default urban/rural data
            fig.add_trace(
                go.Pie(
                    labels=['Urban', 'Rural'],
                    values=[98000, 48000],
                    name="Urban vs Rural",
                    showlegend=False
                ),
                row=1, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Geographic Distribution of Borrowers",
            title_x=0.5,
            height=500,
            showlegend=True
        )
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating geographic distribution chart: {e}")
        return f"<div class='alert alert-danger'>Error creating geographic chart: {str(e)}</div>"


@cache_chart_data
def create_pricing_trends_chart(df, startup_id=None):
    """
    Create pricing trends visualization
    
    Args:
        df: DataFrame from the pricing_trends.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No pricing trends data available.</div>"
        
        print("DEBUG - Pricing Trends Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data:")
        print(df.to_string())
        
        # Prepare data - sort by month and convert to proper types
        df_clean = df.copy()
        
        if 'month' in df_clean.columns:
            # Parse and sort months
            df_clean['month_dt'] = pd.to_datetime(df_clean['month'], format='%Y-%m', errors='coerce')
            df_clean = df_clean.dropna(subset=['month_dt']).sort_values('month_dt')
            df_clean['month_str'] = df_clean['month_dt'].dt.strftime('%Y-%m')
            
            # Convert numeric columns to proper types
            numeric_cols = ['avg_interest_rate', 'loan_count', 'avg_loan_amount', 'min_loan_amount', 'max_loan_amount']
            for col in numeric_cols:
                if col in df_clean.columns:
                    df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
            
            print("Cleaned data:")
            print(df_clean[['month_str'] + [col for col in numeric_cols if col in df_clean.columns]].to_string())
        else:
            return "<div class='alert alert-warning'>No month data available in pricing trends.</div>"
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Interest Rate Trends (Monthly)', 
                          'Loan Volume by Month',
                          'Average Loan Amount Trends',
                          'Loan Amount Range (Min vs Max)'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Color palette
        colors = ['#2E8B57', '#4169E1', '#DC143C', '#FF8C00', '#9932CC']
        
        # Convert to lists for proper data serialization
        x_values = df_clean['month_str'].tolist()
        
        # Plot 1: Interest Rate Trends
        if 'avg_interest_rate' in df_clean.columns:
            y_values = df_clean['avg_interest_rate'].tolist()
            print(f"Interest Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=y_values,
                    mode='lines+markers',
                    name='Interest Rate (%)',
                    line=dict(color=colors[0], width=3),
                    marker=dict(size=8),
                    showlegend=True,
                    hovertemplate='Month: %{x}<br>Interest Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=1
            )
        
        # Plot 2: Loan Volume
        if 'loan_count' in df_clean.columns:
            y_values = df_clean['loan_count'].tolist()
            print(f"Loan Count - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Loan Volume',
                    marker_color=colors[1],
                    showlegend=False,
                    hovertemplate='Month: %{x}<br>Loan Count: %{y:,.0f}<extra></extra>'
                ),
                row=1, col=2
            )
        
        # Plot 3: Average Loan Amount
        if 'avg_loan_amount' in df_clean.columns:
            y_values = df_clean['avg_loan_amount'].tolist()
            print(f"Avg Loan Amount - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=y_values,
                    mode='lines+markers',
                    name='Average Loan Amount',
                    line=dict(color=colors[2], width=3),
                    marker=dict(size=8),
                    showlegend=False,
                    hovertemplate='Month: %{x}<br>Avg Amount: $%{y:,.0f}<extra></extra>'
                ),
                row=2, col=1
            )
        
        # Plot 4: Loan Amount Range
        if all(col in df_clean.columns for col in ['min_loan_amount', 'max_loan_amount']):
            min_values = df_clean['min_loan_amount'].tolist()
            max_values = df_clean['max_loan_amount'].tolist()
            print(f"Min Amount - X: {x_values}, Y: {min_values}")
            print(f"Max Amount - X: {x_values}, Y: {max_values}")
            
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=min_values,
                    mode='lines',
                    name='Min Loan Amount',
                    line=dict(color=colors[3], width=2),
                    showlegend=False,
                    hovertemplate='Month: %{x}<br>Min Amount: $%{y:,.0f}<extra></extra>'
                ),
                row=2, col=2
            )
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=max_values,
                    mode='lines',
                    fill='tonexty',
                    name='Max Loan Amount',
                    line=dict(color=colors[4], width=2),
                    showlegend=False,
                    hovertemplate='Month: %{x}<br>Max Amount: $%{y:,.0f}<extra></extra>'
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Pricing Trends Analysis (2025)",
            title_x=0.5,
            height=800,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            template="plotly_white"
        )
        
        # Update y-axis labels and formatting
        fig.update_yaxes(title_text="Interest Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Number of Loans", row=1, col=2)
        fig.update_yaxes(title_text="Average Loan Amount (USD)", row=2, col=1)
        fig.update_yaxes(title_text="Loan Amount Range (USD)", row=2, col=2)
        
        # Format y-axis for better readability
        fig.update_yaxes(tickformat=",.0f", row=1, col=2)  # Loan count
        fig.update_yaxes(tickformat=",.0f", row=2, col=1)  # Average amount
        fig.update_yaxes(tickformat=",.0f", row=2, col=2)  # Amount range
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating pricing trends chart: {e}")
        return f"<div class='alert alert-danger'>Error creating pricing trends chart: {str(e)}</div>"


def get_vintage_curves_data(startup_id=None):
    """
    Fetch vintage curves data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: Vintage curves data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for vintage curves data")
            return pd.DataFrame()
        
        # Look for vintage_curves.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/vintage_curves.csv"
        logger.info(f"Loading vintage curves data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No vintage curves data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['vintage_quarter', 'months_on_books', 'total_loans', 'cumulative_defaults', 
                          'paid_off_loans', 'active_loans', 'cumulative_default_rate', 'paid_off_rate', 'active_rate']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in vintage curves data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting vintage curves data: {e}")
        return pd.DataFrame()


@cache_chart_data
def create_vintage_curves_chart(df, startup_id=None):
    """
    Create vintage curves showing cumulative default rates over time
    
    Args:
        df: DataFrame from the vintage_curves.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No vintage curves data available.</div>"
        
        print("DEBUG - Vintage Curves Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['months_on_books', 'total_loans', 'cumulative_defaults', 'paid_off_loans', 
                       'active_loans', 'cumulative_default_rate', 'paid_off_rate', 'active_rate']
        
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Handle vintage_quarter conversion to datetime for better sorting
        if 'vintage_quarter' in df_clean.columns:
            # Convert vintage_quarter to datetime if it's in format like "2025-Q1.0"
            df_clean['vintage_quarter_str'] = df_clean['vintage_quarter'].astype(str)
            
            # Sort by vintage quarter and months on books
            df_clean = df_clean.sort_values(['vintage_quarter', 'months_on_books'])
        
        print("Cleaned data sample:")
        print(df_clean[['vintage_quarter', 'months_on_books', 'cumulative_default_rate']].head(10).to_string())
        
        fig = go.Figure()
        
        colors = ['#2E8B57', '#4169E1', '#DC143C', '#FF8C00', '#9932CC', '#228B22', '#8B4513', '#FF1493']
        
        # Get unique vintage quarters
        vintage_quarters = df_clean['vintage_quarter'].unique()
        print(f"Unique vintage quarters: {vintage_quarters}")
        
        for i, vintage in enumerate(vintage_quarters):
            data = df_clean[df_clean['vintage_quarter'] == vintage]
            
            # Convert to lists for proper serialization
            x_values = data['months_on_books'].tolist()
            y_values = data['cumulative_default_rate'].tolist()
            
            print(f"Vintage '{vintage}' - X: {x_values}, Y: {y_values}")
            
            # Create a cleaner label for the vintage
            vintage_label = str(vintage).replace('.0', '')  # Remove .0 if present
            
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=y_values,
                    mode='lines+markers',
                    name=vintage_label,
                    line=dict(color=colors[i % len(colors)], width=3),
                    marker=dict(size=6),
                    hovertemplate=(
                        f'<b>{vintage_label}</b><br>' +
                        'Months on Books: %{x}<br>' +
                        'Cumulative Default Rate: %{y:.2f}%<br>' +
                        '<extra></extra>'
                    )
                )
            )
        
        fig.update_layout(
            title="Vintage Performance Curves - Cumulative Default Rates",
            title_x=0.5,
            xaxis_title="Months on Books",
            yaxis_title="Cumulative Default Rate (%)",
            yaxis=dict(
                tickformat='.2f',
                ticksuffix='%'
            ),
            height=600,
            showlegend=True,
            legend=dict(orientation="v", yanchor="top", y=1, xanchor="left", x=1.02),
            template='plotly_white'
        )
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating vintage curves chart: {e}")
        return f"<div class='alert alert-danger'>Error creating vintage curves chart: {str(e)}</div>"


def get_vintage_performance_data(startup_id=None):
    """
    Fetch vintage performance data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: Vintage performance data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for vintage performance data")
            return pd.DataFrame()
        
        # Look for vintage_performance.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/vintage_performance.csv"
        logger.info(f"Loading vintage performance data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No vintage performance data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['vintage_quarter', 'product_type', 'total_loans', 'total_amount', 
                          'default_count', 'paid_off_count']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in vintage performance data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting vintage performance data: {e}")
        return pd.DataFrame()


@cache_chart_data
def create_vintage_performance_chart(df, startup_id=None):
    """
    Create vintage performance analysis chart
    
    Args:
        df: DataFrame from the vintage_performance.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No vintage performance data available.</div>"
        
        print("DEBUG - Vintage Performance Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['total_loans', 'total_amount', 'default_count', 'paid_off_count']
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Aggregate by vintage quarter
        vintage_agg = df_clean.groupby('vintage_quarter').agg({
            'total_loans': 'sum',
            'total_amount': 'sum',
            'default_count': 'sum',
            'paid_off_count': 'sum'
        }).reset_index()
        
        vintage_agg['default_rate'] = (vintage_agg['default_count'] / vintage_agg['total_loans'] * 100).round(2)
        vintage_agg['paid_off_rate'] = (vintage_agg['paid_off_count'] / vintage_agg['total_loans'] * 100).round(2)
        
        print("Vintage aggregation:")
        print(vintage_agg.to_string())
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Default Rate by Vintage Quarter', 
                          'Paid Off Rate by Vintage Quarter',
                          'Total Loan Volume by Vintage',
                          'Performance by Product Type'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Convert to lists for proper serialization
        x_values = vintage_agg['vintage_quarter'].tolist()
        
        # Plot 1: Default Rate by Vintage
        if 'default_rate' in vintage_agg.columns:
            y_values = vintage_agg['default_rate'].tolist()
            print(f"Default Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate',
                    marker_color='red',
                    text=y_values,
                    textposition='auto',
                    showlegend=True,
                    hovertemplate='Vintage: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=1
            )
        
        # Plot 2: Paid Off Rate by Vintage
        if 'paid_off_rate' in vintage_agg.columns:
            y_values = vintage_agg['paid_off_rate'].tolist()
            print(f"Paid Off Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Paid Off Rate',
                    marker_color='green',
                    text=y_values,
                    textposition='auto',
                    showlegend=True,
                    hovertemplate='Vintage: %{x}<br>Paid Off Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=2
            )
        
        # Plot 3: Total Volume by Vintage
        if 'total_amount' in vintage_agg.columns:
            y_values = vintage_agg['total_amount'].tolist()
            print(f"Total Amount - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Total Amount',
                    marker_color='blue',
                    showlegend=False,
                    hovertemplate='Vintage: %{x}<br>Total Amount: $%{y:,.0f}<extra></extra>'
                ),
                row=2, col=1
            )
        
        # Plot 4: Performance by Product Type
        if all(col in df_clean.columns for col in ['vintage_quarter', 'product_type', 'total_loans', 'default_count']):
            product_vintage = df_clean.groupby(['vintage_quarter', 'product_type']).agg({
                'total_loans': 'sum',
                'default_count': 'sum'
            }).reset_index()
            product_vintage['default_rate'] = (product_vintage['default_count'] / product_vintage['total_loans'] * 100).round(2)
            
            print("Product vintage performance:")
            print(product_vintage.to_string())
            
            colors = ['#2E8B57', '#4169E1', '#DC143C', '#FF8C00']
            for i, product_type in enumerate(product_vintage['product_type'].unique()):
                data = product_vintage[product_vintage['product_type'] == product_type]
                
                # Convert to lists for proper serialization
                x_values_product = data['vintage_quarter'].tolist()
                y_values_product = data['default_rate'].tolist()
                
                print(f"Product '{product_type}' - X: {x_values_product}, Y: {y_values_product}")
                
                fig.add_trace(
                    go.Scatter(
                        x=x_values_product,
                        y=y_values_product,
                        mode='lines+markers',
                        name=f'{product_type}',
                        line=dict(color=colors[i % len(colors)]),
                        showlegend=False,
                        hovertemplate=f'<b>{product_type}</b><br>Vintage: %{{x}}<br>Default Rate: %{{y:.2f}}%<extra></extra>'
                    ),
                    row=2, col=2
                )
        
        # Update layout
        fig.update_layout(
            title_text="Vintage Performance Analysis",
            title_x=0.5,
            height=800,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            template='plotly_white'
        )
        
        # Update y-axis labels and formatting
        fig.update_yaxes(title_text="Default Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Paid Off Rate (%)", row=1, col=2)
        fig.update_yaxes(title_text="Total Amount (USD)", row=2, col=1)
        fig.update_yaxes(title_text="Default Rate (%)", row=2, col=2)
        
        # Format y-axis for better readability
        fig.update_yaxes(tickformat=",.0f", row=2, col=1)  # Total amount
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating vintage performance chart: {e}")
        return f"<div class='alert alert-danger'>Error creating vintage performance chart: {str(e)}</div>"


def get_pricing_comparison_data(startup_id=None):
    """
    Fetch pricing comparison data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: Pricing comparison data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for pricing comparison data")
            return pd.DataFrame()
        
        # Look for pricing_comparison.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/pricing_comparison.csv"
        logger.info(f"Loading pricing comparison data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No pricing comparison data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['product_type', 'gender', 'income_bracket', 'loan_grade', 
                          'avg_interest_rate', 'loan_count']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in pricing comparison data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting pricing comparison data: {e}")
        return pd.DataFrame()


@cache_chart_data
def create_pricing_comparison_chart(df, startup_id=None):
    """
    Create pricing comparison across different segments
    
    Args:
        df: DataFrame from the pricing_comparison.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No pricing comparison data available.</div>"
        
        print("DEBUG - Pricing Comparison Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['avg_interest_rate', 'loan_count']
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Interest Rate by Product Type', 
                          'Interest Rate by Gender',
                          'Interest Rate by Income Bracket',
                          'Interest Rate by Loan Grade'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Interest Rate by Product Type
        if all(col in df_clean.columns for col in ['product_type', 'avg_interest_rate', 'loan_count']):
            product_pricing = df_clean.groupby('product_type').agg({
                'avg_interest_rate': 'mean',
                'loan_count': 'sum'
            }).reset_index().sort_values('avg_interest_rate', ascending=True)
            
            print("Product pricing data:")
            print(product_pricing.to_string())
            
            # Convert to lists for proper serialization
            x_values = product_pricing['product_type'].tolist()
            y_values = product_pricing['avg_interest_rate'].tolist()
            
            print(f"Product Type - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Interest Rate by Product',
                    marker_color='lightblue',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Product: %{x}<br>Interest Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=1
            )
        
        # Plot 2: Interest Rate by Gender
        if all(col in df_clean.columns for col in ['gender', 'avg_interest_rate', 'loan_count']):
            gender_pricing = df_clean.groupby('gender').agg({
                'avg_interest_rate': 'mean',
                'loan_count': 'sum'
            }).reset_index().sort_values('avg_interest_rate', ascending=True)
            
            print("Gender pricing data:")
            print(gender_pricing.to_string())
            
            x_values = gender_pricing['gender'].tolist()
            y_values = gender_pricing['avg_interest_rate'].tolist()
            
            print(f"Gender - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Interest Rate by Gender',
                    marker_color='lightgreen',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Gender: %{x}<br>Interest Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=2
            )
        
        # Plot 3: Interest Rate by Income Bracket
        if all(col in df_clean.columns for col in ['income_bracket', 'avg_interest_rate', 'loan_count']):
            income_pricing = df_clean.groupby('income_bracket').agg({
                'avg_interest_rate': 'mean',
                'loan_count': 'sum'
            }).reset_index().sort_values('avg_interest_rate', ascending=True)
            
            print("Income bracket pricing data:")
            print(income_pricing.to_string())
            
            x_values = income_pricing['income_bracket'].tolist()
            y_values = income_pricing['avg_interest_rate'].tolist()
            
            print(f"Income Bracket - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Interest Rate by Income',
                    marker_color='lightcoral',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Income Bracket: %{x}<br>Interest Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=1
            )
        
        # Plot 4: Interest Rate by Loan Grade
        if all(col in df_clean.columns for col in ['loan_grade', 'avg_interest_rate', 'loan_count']):
            grade_pricing = df_clean.groupby('loan_grade').agg({
                'avg_interest_rate': 'mean',
                'loan_count': 'sum'
            }).reset_index().sort_values('loan_grade', ascending=True)
            
            print("Loan grade pricing data:")
            print(grade_pricing.to_string())
            
            x_values = grade_pricing['loan_grade'].tolist()
            y_values = grade_pricing['avg_interest_rate'].tolist()
            
            print(f"Loan Grade - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Interest Rate by Grade',
                    marker_color='lightyellow',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Loan Grade: %{x}<br>Interest Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Pricing Comparison Across Segments",
            title_x=0.5,
            height=800,
            showlegend=False,
            template='plotly_white'
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Interest Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Interest Rate (%)", row=1, col=2)
        fig.update_yaxes(title_text="Interest Rate (%)", row=2, col=1)
        fig.update_yaxes(title_text="Interest Rate (%)", row=2, col=2)
        
        # Format y-axis for better readability
        for row in [1, 2]:
            for col in [1, 2]:
                fig.update_yaxes(tickformat='.1f', row=row, col=col)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating pricing comparison chart: {e}")
        return f"<div class='alert alert-danger'>Error creating pricing comparison chart: {str(e)}</div>"


def get_risk_comparison_data(startup_id=None):
    """
    Fetch risk comparison data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: Risk comparison data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for risk comparison data")
            return pd.DataFrame()
        
        # Look for risk_comparison.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/risk_comparison.csv"
        logger.info(f"Loading risk comparison data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No risk comparison data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['product_type', 'loan_grade', 'borrower_type', 'gender', 'age_group', 
                          'income_bracket', 'location_country', 'total_loans', 'defaulted_loans',
                          'active_over_30_days', 'active_over_60_days', 'active_over_90_days',
                          'avg_loan_amount', 'avg_interest_rate', 'default_rate',
                          'active_over_30_rate', 'active_over_60_rate', 'active_over_90_rate']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in risk comparison data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting risk comparison data: {e}")
        return pd.DataFrame()


def create_risk_comparison_chart(df):
    """
    Create risk comparison across different segments using available data
    
    Args:
        df: DataFrame from the risk_comparison.csv file
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No risk comparison data available.</div>"
        
        print("DEBUG - Risk Comparison Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['total_loans', 'defaulted_loans', 'active_over_30_days', 'active_over_60_days', 
                       'active_over_90_days', 'avg_loan_amount', 'avg_interest_rate', 'default_rate',
                       'active_over_30_rate', 'active_over_60_rate', 'active_over_90_rate']
        
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Active Rate by Product Type', 
                          'Active Rate by Loan Grade',
                          'Active Rate by Borrower Type',
                          'Active Rate by Geography'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Active Rate by Product Type
        if all(col in df_clean.columns for col in ['product_type', 'total_loans', 'active_over_30_days', 'active_over_60_days', 'active_over_90_days']):
            product_risk = df_clean.groupby('product_type').agg({
                'total_loans': 'sum',
                'active_over_30_days': 'sum',
                'active_over_60_days': 'sum',
                'active_over_90_days': 'sum'
            }).reset_index()
            
            product_risk['active_30_rate'] = (product_risk['active_over_30_days'] / product_risk['total_loans'] * 100).round(2)
            product_risk['active_60_rate'] = (product_risk['active_over_60_days'] / product_risk['total_loans'] * 100).round(2)
            product_risk['active_90_rate'] = (product_risk['active_over_90_days'] / product_risk['total_loans'] * 100).round(2)
            
            print("Product risk data:")
            print(product_risk.to_string())
            
            # Convert to lists for proper serialization
            x_values = product_risk['product_type'].tolist()
            y_30 = product_risk['active_30_rate'].tolist()
            y_60 = product_risk['active_60_rate'].tolist()
            y_90 = product_risk['active_90_rate'].tolist()
            
            print(f"Product Type - X: {x_values}, Y30: {y_30}, Y60: {y_60}, Y90: {y_90}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_30,
                    name='30+ Days Active',
                    marker_color='lightgreen',
                    showlegend=True
                ),
                row=1, col=1
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_60,
                    name='60+ Days Active',
                    marker_color='orange',
                    showlegend=True
                ),
                row=1, col=1
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_90,
                    name='90+ Days Active',
                    marker_color='red',
                    showlegend=True
                ),
                row=1, col=1
            )
        
        # Plot 2: Active Rate by Loan Grade
        if all(col in df_clean.columns for col in ['loan_grade', 'total_loans', 'active_over_30_days', 'active_over_60_days', 'active_over_90_days']):
            grade_risk = df_clean.groupby('loan_grade').agg({
                'total_loans': 'sum',
                'active_over_30_days': 'sum',
                'active_over_60_days': 'sum',
                'active_over_90_days': 'sum'
            }).reset_index()
            
            grade_risk['active_30_rate'] = (grade_risk['active_over_30_days'] / grade_risk['total_loans'] * 100).round(2)
            grade_risk['active_60_rate'] = (grade_risk['active_over_60_days'] / grade_risk['total_loans'] * 100).round(2)
            grade_risk['active_90_rate'] = (grade_risk['active_over_90_days'] / grade_risk['total_loans'] * 100).round(2)
            
            print("Grade risk data:")
            print(grade_risk.to_string())
            
            x_values = grade_risk['loan_grade'].tolist()
            y_30 = grade_risk['active_30_rate'].tolist()
            y_60 = grade_risk['active_60_rate'].tolist()
            y_90 = grade_risk['active_90_rate'].tolist()
            
            print(f"Loan Grade - X: {x_values}, Y30: {y_30}, Y60: {y_60}, Y90: {y_90}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_30,
                    name='30+ Days Active by Grade',
                    marker_color='lightgreen',
                    showlegend=False
                ),
                row=1, col=2
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_60,
                    name='60+ Days Active by Grade',
                    marker_color='orange',
                    showlegend=False
                ),
                row=1, col=2
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_90,
                    name='90+ Days Active by Grade',
                    marker_color='red',
                    showlegend=False
                ),
                row=1, col=2
            )
        
        # Plot 3: Active Rate by Borrower Type
        if all(col in df_clean.columns for col in ['borrower_type', 'total_loans', 'active_over_30_days', 'active_over_60_days', 'active_over_90_days']):
            borrower_risk = df_clean.groupby('borrower_type').agg({
                'total_loans': 'sum',
                'active_over_30_days': 'sum',
                'active_over_60_days': 'sum',
                'active_over_90_days': 'sum'
            }).reset_index()
            
            borrower_risk['active_30_rate'] = (borrower_risk['active_over_30_days'] / borrower_risk['total_loans'] * 100).round(2)
            borrower_risk['active_60_rate'] = (borrower_risk['active_over_60_days'] / borrower_risk['total_loans'] * 100).round(2)
            borrower_risk['active_90_rate'] = (borrower_risk['active_over_90_days'] / borrower_risk['total_loans'] * 100).round(2)
            
            print("Borrower risk data:")
            print(borrower_risk.to_string())
            
            x_values = borrower_risk['borrower_type'].tolist()
            y_30 = borrower_risk['active_30_rate'].tolist()
            y_60 = borrower_risk['active_60_rate'].tolist()
            y_90 = borrower_risk['active_90_rate'].tolist()
            
            print(f"Borrower Type - X: {x_values}, Y30: {y_30}, Y60: {y_60}, Y90: {y_90}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_30,
                    name='30+ Days Active by Borrower',
                    marker_color='lightgreen',
                    showlegend=False
                ),
                row=2, col=1
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_60,
                    name='60+ Days Active by Borrower',
                    marker_color='orange',
                    showlegend=False
                ),
                row=2, col=1
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_90,
                    name='90+ Days Active by Borrower',
                    marker_color='red',
                    showlegend=False
                ),
                row=2, col=1
            )
        
        # Plot 4: Active Rate by Geography
        if all(col in df_clean.columns for col in ['location_country', 'total_loans', 'active_over_30_days', 'active_over_60_days', 'active_over_90_days']):
            geo_risk = df_clean.groupby('location_country').agg({
                'total_loans': 'sum',
                'active_over_30_days': 'sum',
                'active_over_60_days': 'sum',
                'active_over_90_days': 'sum'
            }).reset_index()
            
            geo_risk['active_30_rate'] = (geo_risk['active_over_30_days'] / geo_risk['total_loans'] * 100).round(2)
            geo_risk['active_60_rate'] = (geo_risk['active_over_60_days'] / geo_risk['total_loans'] * 100).round(2)
            geo_risk['active_90_rate'] = (geo_risk['active_over_90_days'] / geo_risk['total_loans'] * 100).round(2)
            
            print("Geography risk data:")
            print(geo_risk.to_string())
            
            x_values = geo_risk['location_country'].tolist()
            y_30 = geo_risk['active_30_rate'].tolist()
            y_60 = geo_risk['active_60_rate'].tolist()
            y_90 = geo_risk['active_90_rate'].tolist()
            
            print(f"Geography - X: {x_values}, Y30: {y_30}, Y60: {y_60}, Y90: {y_90}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_30,
                    name='30+ Days Active by Country',
                    marker_color='lightgreen',
                    showlegend=False
                ),
                row=2, col=2
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_60,
                    name='60+ Days Active by Country',
                    marker_color='orange',
                    showlegend=False
                ),
                row=2, col=2
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_90,
                    name='90+ Days Active by Country',
                    marker_color='red',
                    showlegend=False
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Risk Comparison Across Segments",
            title_x=0.5,
            height=800,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            barmode='group',
            template='plotly_white'
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Active Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Active Rate (%)", row=1, col=2)
        fig.update_yaxes(title_text="Active Rate (%)", row=2, col=1)
        fig.update_yaxes(title_text="Active Rate (%)", row=2, col=2)
        
        # Format y-axis for better readability
        for row in [1, 2]:
            for col in [1, 2]:
                fig.update_yaxes(tickformat='.1f', row=row, col=col)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating risk comparison chart: {e}")
        return f"<div class='alert alert-danger'>Error creating risk comparison chart: {str(e)}</div>"


def create_default_rate_analysis(df):
    """
    Create default rate analysis across segments
    
    Args:
        df: DataFrame from the risk_comparison.csv file
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No risk comparison data available.</div>"
        
        print("DEBUG - Default Rate Analysis Data:")
        print(f"Data shape: {df.shape}")
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['total_loans', 'defaulted_loans', 'default_rate']
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Default Rate by Product Type', 
                          'Default Rate by Age Group',
                          'Default Rate by Income Bracket',
                          'Default Rate by Gender'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Default Rate by Product Type
        if all(col in df_clean.columns for col in ['product_type', 'total_loans', 'defaulted_loans']):
            product_default = df_clean.groupby('product_type').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            product_default['default_rate'] = (product_default['defaulted_loans'] / product_default['total_loans'] * 100).round(2)
            product_default = product_default.sort_values('default_rate', ascending=True)
            
            print("Product default data:")
            print(product_default.to_string())
            
            x_values = product_default['product_type'].tolist()
            y_values = product_default['default_rate'].tolist()
            
            print(f"Product Type - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Product',
                    marker_color='red',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Product: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=1
            )
        
        # Plot 2: Default Rate by Age Group
        if all(col in df_clean.columns for col in ['age_group', 'total_loans', 'defaulted_loans']):
            age_default = df_clean.groupby('age_group').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            age_default['default_rate'] = (age_default['defaulted_loans'] / age_default['total_loans'] * 100).round(2)
            
            # Define order for age groups
            age_order = ['Under 25', '25-34', '35-44', '45-54', '55+', 'Unknown']
            age_default['order'] = age_default['age_group'].map({age: i for i, age in enumerate(age_order)})
            age_default = age_default.sort_values('order')
            
            print("Age default data:")
            print(age_default.to_string())
            
            x_values = age_default['age_group'].tolist()
            y_values = age_default['default_rate'].tolist()
            
            print(f"Age Group - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Age',
                    marker_color='orange',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Age Group: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=2
            )
        
        # Plot 3: Default Rate by Income Bracket
        if all(col in df_clean.columns for col in ['income_bracket', 'total_loans', 'defaulted_loans']):
            income_default = df_clean.groupby('income_bracket').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            income_default['default_rate'] = (income_default['defaulted_loans'] / income_default['total_loans'] * 100).round(2)
            
            # Define order for income brackets
            income_order = ['Low (<30k)', 'Medium (30k-60k)', 'High (60k-100k)', 'Very High (>100k)', 'Unknown']
            income_default['order'] = income_default['income_bracket'].map({income: i for i, income in enumerate(income_order)})
            income_default = income_default.sort_values('order')
            
            print("Income default data:")
            print(income_default.to_string())
            
            x_values = income_default['income_bracket'].tolist()
            y_values = income_default['default_rate'].tolist()
            
            print(f"Income Bracket - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Income',
                    marker_color='blue',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Income Bracket: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=1
            )
        
        # Plot 4: Default Rate by Gender
        if all(col in df_clean.columns for col in ['gender', 'total_loans', 'defaulted_loans']):
            gender_default = df_clean.groupby('gender').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            gender_default['default_rate'] = (gender_default['defaulted_loans'] / gender_default['total_loans'] * 100).round(2)
            gender_default = gender_default.sort_values('default_rate', ascending=True)
            
            print("Gender default data:")
            print(gender_default.to_string())
            
            x_values = gender_default['gender'].tolist()
            y_values = gender_default['default_rate'].tolist()
            
            print(f"Gender - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Gender',
                    marker_color='green',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Gender: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Default Rate Analysis Across Segments",
            title_x=0.5,
            height=800,
            showlegend=False,
            template='plotly_white'
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Default Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Default Rate (%)", row=1, col=2)
        fig.update_yaxes(title_text="Default Rate (%)", row=2, col=1)
        fig.update_yaxes(title_text="Default Rate (%)", row=2, col=2)
        
        # Format y-axis for better readability
        for row in [1, 2]:
            for col in [1, 2]:
                fig.update_yaxes(tickformat='.1f', row=row, col=col)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating default rate analysis chart: {e}")
        return f"<div class='alert alert-danger'>Error creating default rate analysis chart: {str(e)}</div>"


def get_risk_comparison_data(startup_id=None):
    """
    Fetch risk comparison data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: Risk comparison data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for risk comparison data")
            return pd.DataFrame()
        
        # Look for risk_comparison.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/risk_comparison.csv"
        logger.info(f"Loading risk comparison data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No risk comparison data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['product_type', 'loan_grade', 'borrower_type', 'gender', 'age_group', 
                          'income_bracket', 'location_country', 'total_loans', 'defaulted_loans',
                          'active_over_30_days', 'active_over_60_days', 'active_over_90_days',
                          'default_rate', 'active_over_30_rate', 'active_over_60_rate', 'active_over_90_rate']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in risk comparison data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting risk comparison data: {e}")
        return pd.DataFrame()


def create_risk_comparison_chart(df):
    """
    Create risk comparison across different segments using available data
    
    Args:
        df: DataFrame from the risk_comparison.csv file
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No risk comparison data available.</div>"
        
        print("DEBUG - Risk Comparison Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['total_loans', 'defaulted_loans', 'active_over_30_days', 'active_over_60_days', 
                       'active_over_90_days', 'default_rate', 'active_over_30_rate', 'active_over_60_rate', 
                       'active_over_90_rate', 'avg_loan_amount', 'avg_interest_rate']
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Portfolio Health by Product Type', 
                          'Portfolio Health by Loan Grade',
                          'Portfolio Health by Age Group',
                          'Portfolio Health by Income Bracket'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Portfolio Health by Product Type
        if all(col in df_clean.columns for col in ['product_type', 'total_loans', 'active_over_30_rate', 'active_over_60_rate', 'active_over_90_rate']):
            product_health = df_clean.groupby('product_type').agg({
                'total_loans': 'sum',
                'active_over_30_rate': 'mean',
                'active_over_60_rate': 'mean',
                'active_over_90_rate': 'mean'
            }).reset_index()
            
            print("Product health data:")
            print(product_health.to_string())
            
            # Convert to lists for proper serialization
            x_values = product_health['product_type'].tolist()
            
            # Add traces for each rate
            if 'active_over_30_rate' in product_health.columns:
                y_values = product_health['active_over_30_rate'].tolist()
                print(f"30+ Days Active - X: {x_values}, Y: {y_values}")
                
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='30+ Days Active',
                        marker_color='lightgreen',
                        showlegend=True,
                        hovertemplate='Product: %{x}<br>30+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=1, col=1
                )
            
            if 'active_over_60_rate' in product_health.columns:
                y_values = product_health['active_over_60_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='60+ Days Active',
                        marker_color='orange',
                        showlegend=True,
                        hovertemplate='Product: %{x}<br>60+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=1, col=1
                )
            
            if 'active_over_90_rate' in product_health.columns:
                y_values = product_health['active_over_90_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='90+ Days Active',
                        marker_color='red',
                        showlegend=True,
                        hovertemplate='Product: %{x}<br>90+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=1, col=1
                )
        
        # Plot 2: Portfolio Health by Loan Grade
        if all(col in df_clean.columns for col in ['loan_grade', 'total_loans', 'active_over_30_rate', 'active_over_60_rate', 'active_over_90_rate']):
            grade_health = df_clean.groupby('loan_grade').agg({
                'total_loans': 'sum',
                'active_over_30_rate': 'mean',
                'active_over_60_rate': 'mean',
                'active_over_90_rate': 'mean'
            }).reset_index()
            
            print("Loan grade health data:")
            print(grade_health.to_string())
            
            x_values = grade_health['loan_grade'].tolist()
            
            if 'active_over_30_rate' in grade_health.columns:
                y_values = grade_health['active_over_30_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='30+ Days Active by Grade',
                        marker_color='lightgreen',
                        showlegend=False,
                        hovertemplate='Grade: %{x}<br>30+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=1, col=2
                )
            
            if 'active_over_60_rate' in grade_health.columns:
                y_values = grade_health['active_over_60_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='60+ Days Active by Grade',
                        marker_color='orange',
                        showlegend=False,
                        hovertemplate='Grade: %{x}<br>60+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=1, col=2
                )
            
            if 'active_over_90_rate' in grade_health.columns:
                y_values = grade_health['active_over_90_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='90+ Days Active by Grade',
                        marker_color='red',
                        showlegend=False,
                        hovertemplate='Grade: %{x}<br>90+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=1, col=2
                )
        
        # Plot 3: Portfolio Health by Age Group
        if all(col in df_clean.columns for col in ['age_group', 'total_loans', 'active_over_30_rate', 'active_over_60_rate', 'active_over_90_rate']):
            age_health = df_clean.groupby('age_group').agg({
                'total_loans': 'sum',
                'active_over_30_rate': 'mean',
                'active_over_60_rate': 'mean',
                'active_over_90_rate': 'mean'
            }).reset_index()
            
            print("Age group health data:")
            print(age_health.to_string())
            
            x_values = age_health['age_group'].tolist()
            
            if 'active_over_30_rate' in age_health.columns:
                y_values = age_health['active_over_30_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='30+ Days Active by Age',
                        marker_color='lightgreen',
                        showlegend=False,
                        hovertemplate='Age Group: %{x}<br>30+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=2, col=1
                )
            
            if 'active_over_60_rate' in age_health.columns:
                y_values = age_health['active_over_60_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='60+ Days Active by Age',
                        marker_color='orange',
                        showlegend=False,
                        hovertemplate='Age Group: %{x}<br>60+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=2, col=1
                )
            
            if 'active_over_90_rate' in age_health.columns:
                y_values = age_health['active_over_90_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='90+ Days Active by Age',
                        marker_color='red',
                        showlegend=False,
                        hovertemplate='Age Group: %{x}<br>90+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=2, col=1
                )
        
        # Plot 4: Portfolio Health by Income Bracket
        if all(col in df_clean.columns for col in ['income_bracket', 'total_loans', 'active_over_30_rate', 'active_over_60_rate', 'active_over_90_rate']):
            income_health = df_clean.groupby('income_bracket').agg({
                'total_loans': 'sum',
                'active_over_30_rate': 'mean',
                'active_over_60_rate': 'mean',
                'active_over_90_rate': 'mean'
            }).reset_index()
            
            print("Income bracket health data:")
            print(income_health.to_string())
            
            x_values = income_health['income_bracket'].tolist()
            
            if 'active_over_30_rate' in income_health.columns:
                y_values = income_health['active_over_30_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='30+ Days Active by Income',
                        marker_color='lightgreen',
                        showlegend=False,
                        hovertemplate='Income: %{x}<br>30+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=2, col=2
                )
            
            if 'active_over_60_rate' in income_health.columns:
                y_values = income_health['active_over_60_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='60+ Days Active by Income',
                        marker_color='orange',
                        showlegend=False,
                        hovertemplate='Income: %{x}<br>60+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=2, col=2
                )
            
            if 'active_over_90_rate' in income_health.columns:
                y_values = income_health['active_over_90_rate'].tolist()
                fig.add_trace(
                    go.Bar(
                        x=x_values,
                        y=y_values,
                        name='90+ Days Active by Income',
                        marker_color='red',
                        showlegend=False,
                        hovertemplate='Income: %{x}<br>90+ Days Active: %{y:.1f}%<extra></extra>'
                    ),
                    row=2, col=2
                )
        
        # Update layout
        fig.update_layout(
            title_text="Portfolio Health & Risk Analysis Across Segments",
            title_x=0.5,
            height=800,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            barmode='group',
            template='plotly_white'
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Active Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Active Rate (%)", row=1, col=2)
        fig.update_yaxes(title_text="Active Rate (%)", row=2, col=1)
        fig.update_yaxes(title_text="Active Rate (%)", row=2, col=2)
        
        # Format y-axis for better readability
        for row in [1, 2]:
            for col in [1, 2]:
                fig.update_yaxes(tickformat='.1f', row=row, col=col)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating risk comparison chart: {e}")
        return f"<div class='alert alert-danger'>Error creating risk comparison chart: {str(e)}</div>"


def create_default_rate_analysis(df):
    """
    Create default rate analysis across segments
    
    Args:
        df: DataFrame from the risk_comparison.csv file
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No risk comparison data available.</div>"
        
        print("DEBUG - Default Rate Analysis Data:")
        print(f"Data shape: {df.shape}")
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['total_loans', 'defaulted_loans', 'default_rate']
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Default Rate by Product Type', 
                          'Default Rate by Age Group',
                          'Default Rate by Income Bracket',
                          'Default Rate by Gender'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Default Rate by Product Type
        if all(col in df_clean.columns for col in ['product_type', 'total_loans', 'defaulted_loans']):
            product_default = df_clean.groupby('product_type').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            product_default['default_rate'] = (product_default['defaulted_loans'] / product_default['total_loans'] * 100).round(2)
            product_default = product_default.sort_values('default_rate', ascending=True)
            
            print("Product default data:")
            print(product_default.to_string())
            
            x_values = product_default['product_type'].tolist()
            y_values = product_default['default_rate'].tolist()
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Product',
                    marker_color='red',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Product: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=1
            )
        
        # Plot 2: Default Rate by Age Group
        if all(col in df_clean.columns for col in ['age_group', 'total_loans', 'defaulted_loans']):
            age_default = df_clean.groupby('age_group').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            age_default['default_rate'] = (age_default['defaulted_loans'] / age_default['total_loans'] * 100).round(2)
            
            # Define order for age groups
            age_order = ['Under 25', '25-34', '35-44', '45-54', '55+', 'Unknown']
            age_default['order'] = age_default['age_group'].map({age: i for i, age in enumerate(age_order)})
            age_default = age_default.sort_values('order')
            
            print("Age group default data:")
            print(age_default.to_string())
            
            x_values = age_default['age_group'].tolist()
            y_values = age_default['default_rate'].tolist()
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Age',
                    marker_color='orange',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Age Group: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=2
            )
        
        # Plot 3: Default Rate by Income Bracket
        if all(col in df_clean.columns for col in ['income_bracket', 'total_loans', 'defaulted_loans']):
            income_default = df_clean.groupby('income_bracket').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            income_default['default_rate'] = (income_default['defaulted_loans'] / income_default['total_loans'] * 100).round(2)
            
            # Define order for income brackets
            income_order = ['Low (<30k)', 'Medium (30k-60k)', 'High (60k-100k)', 'Very High (>100k)', 'Unknown']
            income_default['order'] = income_default['income_bracket'].map({income: i for i, income in enumerate(income_order)})
            income_default = income_default.sort_values('order')
            
            print("Income bracket default data:")
            print(income_default.to_string())
            
            x_values = income_default['income_bracket'].tolist()
            y_values = income_default['default_rate'].tolist()
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Income',
                    marker_color='blue',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Income Bracket: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=1
            )
        
        # Plot 4: Default Rate by Gender
        if all(col in df_clean.columns for col in ['gender', 'total_loans', 'defaulted_loans']):
            gender_default = df_clean.groupby('gender').agg({
                'total_loans': 'sum',
                'defaulted_loans': 'sum'
            }).reset_index()
            gender_default['default_rate'] = (gender_default['defaulted_loans'] / gender_default['total_loans'] * 100).round(2)
            gender_default = gender_default.sort_values('default_rate', ascending=True)
            
            print("Gender default data:")
            print(gender_default.to_string())
            
            x_values = gender_default['gender'].tolist()
            y_values = gender_default['default_rate'].tolist()
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate by Gender',
                    marker_color='green',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Gender: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Default Rate Analysis Across Segments",
            title_x=0.5,
            height=800,
            showlegend=False,
            template='plotly_white'
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Default Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Default Rate (%)", row=1, col=2)
        fig.update_yaxes(title_text="Default Rate (%)", row=2, col=1)
        fig.update_yaxes(title_text="Default Rate (%)", row=2, col=2)
        
        # Format y-axis for better readability
        for row in [1, 2]:
            for col in [1, 2]:
                fig.update_yaxes(tickformat='.2f', row=row, col=col)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating default rate analysis chart: {e}")
        return f"<div class='alert alert-danger'>Error creating default rate analysis chart: {str(e)}</div>"


def get_secured_vs_unsecured_data(startup_id=None):
    """
    Fetch secured vs unsecured loans data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: Secured vs unsecured loans data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for secured vs unsecured data")
            return pd.DataFrame()
        
        # Look for secured_vs_unsecured.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/secured_vs_unsecured.csv"
        logger.info(f"Loading secured vs unsecured data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No secured vs unsecured data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['security_status', 'product_type', 'loan_grade', 'loan_count', 
                          'avg_loan_amount', 'avg_interest_rate', 'avg_ltv_ratio',
                          'default_count', 'default_rate', 'paid_off_count', 'paid_off_rate',
                          'avg_write_off_amount', 'total_write_off_amount']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in secured vs unsecured data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting secured vs unsecured data: {e}")
        return pd.DataFrame()


@cache_chart_data
def create_secured_vs_unsecured_chart(df, startup_id=None):
    """
    Create secured vs unsecured loans comparison
    
    Args:
        df: DataFrame from the secured_vars_unsecured.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No secured vs unsecured data available.</div>"
        
        print("DEBUG - Secured vs Unsecured Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['loan_count', 'avg_loan_amount', 'avg_interest_rate', 'avg_ltv_ratio',
                       'default_count', 'default_rate', 'paid_off_count', 'paid_off_rate',
                       'avg_write_off_amount', 'total_write_off_amount']
        
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Aggregate by security status
        security_agg = df_clean.groupby('security_status').agg({
            'loan_count': 'sum',
            'avg_loan_amount': 'mean',
            'avg_interest_rate': 'mean',
            'default_count': 'sum',
            'paid_off_count': 'sum',
            'avg_write_off_amount': 'mean'
        }).reset_index()
        
        security_agg['default_rate'] = (security_agg['default_count'] / security_agg['loan_count'] * 100).round(2)
        security_agg['paid_off_rate'] = (security_agg['paid_off_count'] / security_agg['loan_count'] * 100).round(2)
        
        print("Security aggregation data:")
        print(security_agg.to_string())
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Default Rate: Secured vs Unsecured', 
                          'Interest Rate: Secured vs Unsecured',
                          'Average Loan Amount: Secured vs Unsecured',
                          'Performance Comparison'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Default Rate Comparison
        if all(col in security_agg.columns for col in ['security_status', 'default_rate']):
            x_values = security_agg['security_status'].tolist()
            y_values = security_agg['default_rate'].tolist()
            
            print(f"Default Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate',
                    marker_color=['red', 'lightcoral'] if len(x_values) == 2 else 'red',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Security: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=1
            )
        
        # Plot 2: Interest Rate Comparison
        if all(col in security_agg.columns for col in ['security_status', 'avg_interest_rate']):
            x_values = security_agg['security_status'].tolist()
            y_values = security_agg['avg_interest_rate'].tolist()
            
            print(f"Interest Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Interest Rate',
                    marker_color=['blue', 'lightblue'] if len(x_values) == 2 else 'blue',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Security: %{x}<br>Interest Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=2
            )
        
        # Plot 3: Average Loan Amount Comparison
        if all(col in security_agg.columns for col in ['security_status', 'avg_loan_amount']):
            x_values = security_agg['security_status'].tolist()
            y_values = security_agg['avg_loan_amount'].tolist()
            
            print(f"Average Loan Amount - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Avg Loan Amount',
                    marker_color=['green', 'lightgreen'] if len(x_values) == 2 else 'green',
                    text=[f'{val:,.0f}' for val in y_values],
                    textposition='auto',
                    showlegend=False,
                    hovertemplate='Security: %{x}<br>Avg Loan Amount: %{y:,.0f}<extra></extra>'
                ),
                row=2, col=1
            )
        
        # Plot 4: Performance Comparison (Stacked Bar)
        if all(col in security_agg.columns for col in ['security_status', 'paid_off_rate', 'default_rate']):
            x_values = security_agg['security_status'].tolist()
            paid_off_values = security_agg['paid_off_rate'].tolist()
            default_values = security_agg['default_rate'].tolist()
            
            print(f"Performance - X: {x_values}, Paid Off: {paid_off_values}, Default: {default_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=paid_off_values,
                    name='Paid Off Rate',
                    marker_color='green',
                    showlegend=True,
                    hovertemplate='Security: %{x}<br>Paid Off Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=2
            )
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=default_values,
                    name='Default Rate',
                    marker_color='red',
                    showlegend=True,
                    hovertemplate='Security: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Secured vs Unsecured Loans Comparison",
            title_x=0.5,
            height=800,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            barmode='group',
            template='plotly_white'
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Default Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="Interest Rate (%)", row=1, col=2)
        fig.update_yaxes(title_text="Average Loan Amount", row=2, col=1)
        fig.update_yaxes(title_text="Rate (%)", row=2, col=2)
        
        # Format y-axis for better readability
        fig.update_yaxes(tickformat='.1f', row=1, col=1)
        fig.update_yaxes(tickformat='.1f', row=1, col=2)
        fig.update_yaxes(tickformat=',.0f', row=2, col=1)
        fig.update_yaxes(tickformat='.1f', row=2, col=2)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating secured vs unsecured chart: {e}")
        return f"<div class='alert alert-danger'>Error creating secured vs unsecured chart: {str(e)}</div>"


def get_collateral_analysis_data(startup_id=None):
    """
    Fetch collateral analysis data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: Collateral analysis data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for collateral analysis data")
            return pd.DataFrame()
        
        # Look for collateral_analysis.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/collateral_analysis.csv"
        logger.info(f"Loading collateral analysis data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No collateral analysis data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['collateral_type', 'product_type', 'loan_grade', 'loan_status', 
                          'loan_count', 'avg_loan_amount', 'avg_collateral_value', 'avg_ltv_ratio', 
                          'avg_interest_rate', 'default_count', 'default_rate', 'paid_off_count', 
                          'paid_off_rate', 'avg_write_off_amount', 'total_write_off_amount']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in collateral analysis data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting collateral analysis data: {e}")
        return pd.DataFrame()


@cache_chart_data
def create_collateral_effectiveness_chart(df, startup_id=None):
    """
    Create collateral effectiveness analysis
    
    Args:
        df: DataFrame from the collateral_analysis.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No collateral analysis data available.</div>"
        
        print("DEBUG - Collateral Analysis Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['loan_count', 'avg_loan_amount', 'avg_collateral_value', 'avg_ltv_ratio',
                       'avg_interest_rate', 'default_count', 'default_rate', 'paid_off_count', 
                       'paid_off_rate', 'avg_write_off_amount', 'total_write_off_amount']
        
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Aggregate by collateral type
        collateral_agg = df_clean.groupby('collateral_type').agg({
            'loan_count': 'sum',
            'avg_loan_amount': 'mean',
            'avg_collateral_value': 'mean',
            'avg_ltv_ratio': 'mean',
            'avg_interest_rate': 'mean',
            'default_count': 'sum'
        }).reset_index()
        
        collateral_agg['default_rate'] = (collateral_agg['default_count'] / collateral_agg['loan_count'] * 100).round(2)
        
        print("Collateral aggregation data:")
        print(collateral_agg.to_string())
        
        # Create subplots
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Default Rate by Collateral Type', 
                          'Average LTV Ratio by Collateral Type',
                          'Interest Rate by Collateral Type',
                          'Loan Volume by Collateral Type'),
            specs=[[{"secondary_y": False}, {"secondary_y": False}],
                   [{"secondary_y": False}, {"secondary_y": False}]]
        )
        
        # Plot 1: Default Rate by Collateral Type
        if all(col in collateral_agg.columns for col in ['collateral_type', 'default_rate']):
            x_values = collateral_agg['collateral_type'].tolist()
            y_values = collateral_agg['default_rate'].tolist()
            
            print(f"Default Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate',
                    marker_color='red',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=True,
                    hovertemplate='Collateral: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                row=1, col=1
            )
        
        # Plot 2: Average LTV Ratio
        if all(col in collateral_agg.columns for col in ['collateral_type', 'avg_ltv_ratio']):
            x_values = collateral_agg['collateral_type'].tolist()
            y_values = collateral_agg['avg_ltv_ratio'].tolist()
            
            print(f"LTV Ratio - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='LTV Ratio',
                    marker_color='blue',
                    text=[f'{val:.2f}' for val in y_values],
                    textposition='auto',
                    showlegend=True,
                    hovertemplate='Collateral: %{x}<br>LTV Ratio: %{y:.2f}<extra></extra>'
                ),
                row=1, col=2
            )
        
        # Plot 3: Interest Rate by Collateral Type
        if all(col in collateral_agg.columns for col in ['collateral_type', 'avg_interest_rate']):
            x_values = collateral_agg['collateral_type'].tolist()
            y_values = collateral_agg['avg_interest_rate'].tolist()
            
            print(f"Interest Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Interest Rate',
                    marker_color='green',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    showlegend=True,
                    hovertemplate='Collateral: %{x}<br>Interest Rate: %{y:.2f}%<extra></extra>'
                ),
                row=2, col=1
            )
        
        # Plot 4: Loan Volume by Collateral Type
        if all(col in collateral_agg.columns for col in ['collateral_type', 'loan_count']):
            x_values = collateral_agg['collateral_type'].tolist()
            y_values = collateral_agg['loan_count'].tolist()
            
            print(f"Loan Count - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Loan Count',
                    marker_color='orange',
                    text=[f'{val:,}' for val in y_values],
                    textposition='auto',
                    showlegend=True,
                    hovertemplate='Collateral: %{x}<br>Loan Count: %{y:,}<extra></extra>'
                ),
                row=2, col=2
            )
        
        # Update layout
        fig.update_layout(
            title_text="Collateral Effectiveness Analysis",
            title_x=0.5,
            height=800,
            showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            template='plotly_white'
        )
        
        # Update y-axis labels
        fig.update_yaxes(title_text="Default Rate (%)", row=1, col=1)
        fig.update_yaxes(title_text="LTV Ratio", row=1, col=2)
        fig.update_yaxes(title_text="Interest Rate (%)", row=2, col=1)
        fig.update_yaxes(title_text="Number of Loans", row=2, col=2)
        
        # Format y-axis for better readability
        fig.update_yaxes(tickformat='.1f', row=1, col=1)
        fig.update_yaxes(tickformat='.2f', row=1, col=2)
        fig.update_yaxes(tickformat='.1f', row=2, col=1)
        fig.update_yaxes(tickformat=',.0f', row=2, col=2)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating collateral effectiveness chart: {e}")
        return f"<div class='alert alert-danger'>Error creating collateral effectiveness chart: {str(e)}</div>"


def get_ltv_analysis_data(startup_id=None):
    """
    Fetch LTV analysis data from S3
    
    Args:
        startup_id: Optional startup ID filter
        
    Returns:
        pd.DataFrame: LTV analysis data
    """
    try:
        bucket_name = 'dev-waafir-parquet-storage'
        
        # Get the latest folder
        latest_folder = get_latest_s3_folder(bucket_name, 'athena-results/')
        if not latest_folder:
            logger.warning("No S3 folders found for LTV analysis data")
            return pd.DataFrame()
        
        # Look for ltv_analysis.csv file
        base_prefix = 'athena-results/'
        file_key = f"{base_prefix}{latest_folder}/ltv_analysis.csv"
        logger.info(f"Loading LTV analysis data from: {file_key}")
        
        # Fetch the CSV from S3
        df = get_csv_from_s3(bucket_name, file_key)
        
        if df.empty:
            logger.warning(f"No LTV analysis data found in {file_key}")
            return pd.DataFrame()
        
        logger.info(f"Loaded {len(df)} rows with columns: {df.columns.tolist()}")
        
        # Validate expected columns
        expected_columns = ['ltv_bucket', 'collateral_type', 'product_type', 'loan_count', 
                          'avg_loan_amount', 'avg_interest_rate', 'avg_ltv_ratio', 
                          'default_count', 'default_rate']
        
        missing_columns = [col for col in expected_columns if col not in df.columns]
        if missing_columns:
            logger.warning(f"Missing expected columns in LTV analysis data: {missing_columns}")
        
        return df
        
    except Exception as e:
        logger.error(f"Error getting LTV analysis data: {e}")
        return pd.DataFrame()


@cache_chart_data
def create_ltv_analysis_chart(df, startup_id=None):
    """
    Create LTV ratio analysis
    
    Args:
        df: DataFrame from the ltv_analysis.csv file
        startup_id (str, optional): Startup ID for caching
        
    Returns:
        str: HTML string containing the Plotly chart
    """
    import plotly.offline as pyo
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    
    try:
        # Check if DataFrame is empty
        if df.empty:
            return "<div class='alert alert-warning'>No LTV analysis data available.</div>"
        
        print("DEBUG - LTV Analysis Data:")
        print(f"Data shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        print("Raw data sample:")
        print(df.head(10).to_string())
        
        # Clean and prepare data
        df_clean = df.copy()
        
        # Convert numeric columns to proper types
        numeric_cols = ['loan_count', 'avg_loan_amount', 'avg_ltv_ratio', 'avg_interest_rate',
                       'default_count', 'default_rate']
        
        for col in numeric_cols:
            if col in df_clean.columns:
                df_clean[col] = pd.to_numeric(df_clean[col], errors='coerce')
        
        # Aggregate by LTV bucket
        ltv_agg = df_clean.groupby('ltv_bucket').agg({
            'loan_count': 'sum',
            'avg_ltv_ratio': 'mean',
            'default_count': 'sum',
            'avg_interest_rate': 'mean'
        }).reset_index()
        
        ltv_agg['default_rate'] = (ltv_agg['default_count'] / ltv_agg['loan_count'] * 100).round(2)
        
        print("LTV aggregation data:")
        print(ltv_agg.to_string())
        
        # Define order for LTV buckets
        ltv_order = ['Very Low (<50%)', 'Low (50-70%)', 'Medium (70-90%)', 'High (90-110%)', 'Very High (>110%)', 'Unknown']
        ltv_agg['order'] = ltv_agg['ltv_bucket'].map({bucket: i for i, bucket in enumerate(ltv_order)})
        ltv_agg = ltv_agg.sort_values('order')
        
        # Remove the order column for plotting
        ltv_agg_plot = ltv_agg.drop('order', axis=1)
        
        # Create dual-axis chart
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        
        # Add default rate bars
        if all(col in ltv_agg_plot.columns for col in ['ltv_bucket', 'default_rate']):
            x_values = ltv_agg_plot['ltv_bucket'].tolist()
            y_values = ltv_agg_plot['default_rate'].tolist()
            
            print(f"Default Rate - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Bar(
                    x=x_values,
                    y=y_values,
                    name='Default Rate (%)',
                    marker_color='red',
                    text=[f'{val:.2f}%' for val in y_values],
                    textposition='auto',
                    yaxis='y',
                    hovertemplate='LTV Bucket: %{x}<br>Default Rate: %{y:.2f}%<extra></extra>'
                ),
                secondary_y=False
            )
        
        # Add loan count line
        if all(col in ltv_agg_plot.columns for col in ['ltv_bucket', 'loan_count']):
            x_values = ltv_agg_plot['ltv_bucket'].tolist()
            y_values = ltv_agg_plot['loan_count'].tolist()
            
            print(f"Loan Count - X: {x_values}, Y: {y_values}")
            
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=y_values,
                    mode='lines+markers',
                    name='Loan Count',
                    line=dict(color='blue', width=3),
                    marker=dict(size=8),
                    yaxis='y2',
                    hovertemplate='LTV Bucket: %{x}<br>Loan Count: %{y:,}<extra></extra>'
                ),
                secondary_y=True
            )
        
        # Update layout
        fig.update_layout(
            title_text="Default Rate by LTV Ratio Buckets",
            title_x=0.5,
            height=600,
            showlegend=True,
            template='plotly_white'
        )
        
        # Update y-axes
        fig.update_yaxes(title_text="Default Rate (%)", secondary_y=False)
        fig.update_yaxes(title_text="Number of Loans", secondary_y=True)
        fig.update_xaxes(title_text="LTV Ratio Bucket")
        
        # Format y-axis for better readability
        fig.update_yaxes(tickformat='.1f', secondary_y=False)
        fig.update_yaxes(tickformat=',.0f', secondary_y=True)
        
        # Convert to HTML
        return pyo.plot(fig, output_type='div', include_plotlyjs=False)
        
    except Exception as e:
        logger.error(f"Error creating LTV analysis chart: {e}")
        return f"<div class='alert alert-danger'>Error creating LTV analysis chart: {str(e)}</div>"
