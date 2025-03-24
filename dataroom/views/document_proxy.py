import json
import requests
import uuid
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required


@login_required
@csrf_exempt
@require_http_methods(["GET", "POST"])
def document_proxy_view(request):
    """
    Simple proxy view to fetch documents from S3 or other sources and serve them
    directly through our server to avoid CORS issues.
    """
    try:
        # Handle file_url parameter from GET requests
        file_url = request.GET.get('file_url')
        
        # If no file_url in GET, try to get it from POST JSON body
        if not file_url and request.method == 'POST':
            try:
                data = json.loads(request.body)
                file_url = data.get('file_url')
            except (json.JSONDecodeError, AttributeError):
                pass
        
        if not file_url:
            return HttpResponse('No file URL provided', status=400)
        
        # Fetch the file from the remote URL
        response = requests.get(
            file_url, 
            stream=True,  # Stream to handle large files
            timeout=10,   # Timeout after 10 seconds
            headers={
                'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36',
            }
        )
        
        if not response.ok:
            return HttpResponse(f'Failed to fetch document: {response.status_code}', status=response.status_code)
        
        # Set the appropriate content type for PDF files
        content_type = response.headers.get('Content-Type', 'application/octet-stream')
        if 'application/pdf' not in content_type and file_url.lower().endswith('.pdf'):
            content_type = 'application/pdf'
            
        # Create a streaming response with the same content type
        proxy_response = HttpResponse(
            streaming_content=response.iter_content(chunk_size=8192),
            content_type=content_type,
            status=response.status_code
        )
        
        # Copy relevant headers
        for header in ['Content-Disposition', 'Content-Length', 'Last-Modified']:
            if header in response.headers:
                proxy_response[header] = response.headers[header]
        
        # Add headers to prevent caching issues
        proxy_response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        proxy_response['Pragma'] = 'no-cache'
        proxy_response['Expires'] = '0'
        
        # Add headers to help with cross-origin issues
        proxy_response['X-Frame-Options'] = 'SAMEORIGIN'
        
        return proxy_response
        
    except requests.RequestException as e:
        return HttpResponse(f'Request error: {str(e)}', status=500)
    except Exception as e:
        return HttpResponse(f'Unexpected error: {str(e)}', status=500)


# Keep this function for backward compatibility but it's no longer used
@login_required
def document_view_proxy(request):
    """
    Proxy view to embed a PDF directly in an iframe.
    This is kept for backward compatibility but is no longer used.
    """
    try:
        file_url = request.GET.get('url')
        document_name = request.GET.get('name', 'Document')
        
        if not file_url:
            return HttpResponse('No file URL provided', status=400)
        
        # Create direct proxy URL
        proxy_url = f'/dataroom/document/proxy/?file_url={file_url}'
        
        # Create a simple HTML page with the PDF embedded directly
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Viewing: {document_name}</title>
            <style>
                body, html {{
                    margin: 0;
                    padding: 0;
                    height: 100%;
                    overflow: hidden;
                }}
                iframe {{
                    width: 100%;
                    height: 100%;
                    border: none;
                }}
            </style>
        </head>
        <body>
            <iframe src="{proxy_url}" id="pdf-viewer" allowfullscreen></iframe>
        </body>
        </html>
        """
        
        return HttpResponse(html_content)
        
    except Exception as e:
        return HttpResponse(f'Error: {str(e)}', status=500) 