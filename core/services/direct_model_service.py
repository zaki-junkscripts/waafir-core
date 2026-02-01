"""
Direct Model API Service

This service handles communication with the Direct Model API for document
metadata extraction (summary, language, highlights, suggested folder, rename).
Uses S3 document attachments for direct document analysis.
"""

import json
import logging
import re
import time
from typing import Any, Optional

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


# Default VDR folder names (fallback if not configured in DB)
DEFAULT_VDR_FOLDERS = [
    "Financial Statements",
    "Audited Financials",
    "Tax Returns",
    "Legal Documents",
    "Contracts & Agreements",
    "Corporate Documents",
    "Cap Table & Equity",
    "IP & Technology",
    "HR & Employment",
    "Insurance",
    "Real Estate & Leases",
    "Regulatory & Compliance",
    "Customer & Sales",
    "Operations",
    "Marketing & Branding",
    "Investor Materials",
    "Due Diligence",
    "Other",
]


def get_metadata_prompt_config():
    """
    Load the AI Metadata prompt configuration from database.
    Returns dict with system_prompt, user_prompt_template, vdr_folders, max_tokens, temperature.
    Falls back to defaults if not found.
    """
    from core.models import AIPromptConfig
    
    prompt_config = AIPromptConfig.get_active_prompt('ai_metadata')
    
    if prompt_config:
        # Extract VDR folders from template_structure if available
        vdr_folders = DEFAULT_VDR_FOLDERS
        if prompt_config.template_structure and 'vdr_folders' in prompt_config.template_structure:
            vdr_folders = prompt_config.template_structure['vdr_folders']
        
        return {
            'system_prompt': prompt_config.system_prompt,
            'user_prompt_template': prompt_config.user_prompt_template,
            'vdr_folders': vdr_folders,
            'max_tokens': prompt_config.max_tokens,
            'temperature': prompt_config.temperature,
        }
    
    # Fallback defaults
    logger.warning("No committed AI Metadata prompt found, using defaults")
    return {
        'system_prompt': 'You are a financial analyst expert at analyzing business documents and extracting key information. Always respond with valid JSON.',
        'user_prompt_template': None,  # Use inline default
        'vdr_folders': DEFAULT_VDR_FOLDERS,
        'max_tokens': 2048,
        'temperature': 0.3,
    }


class DirectModelAPIError(Exception):
    """Custom exception for Direct Model API errors."""
    pass


class DirectModelAPIClient:
    """
    Client for the Direct Model API that supports document attachments.
    
    The API is async - submit_request returns a requestId, and poll_for_result
    retrieves the result by polling until completion.
    """
    
    def __init__(
        self, 
        base_url: Optional[str] = None, 
        poll_interval: Optional[int] = None, 
        max_poll_attempts: Optional[int] = None, 
        timeout: Optional[int] = None
    ):
        self.base_url = base_url or getattr(
            settings, 
            'DIRECT_MODEL_API_URL',
            'https://vhzdwmnm4g.execute-api.us-east-1.amazonaws.com/model/direct'
        )
        self.poll_interval = poll_interval or getattr(settings, 'DIRECT_MODEL_POLL_INTERVAL', 2)
        self.max_poll_attempts = max_poll_attempts or getattr(settings, 'DIRECT_MODEL_MAX_POLL_ATTEMPTS', 30)
        self.timeout = timeout or getattr(settings, 'DIRECT_MODEL_TIMEOUT', 60)
    
    def submit_request(
        self,
        prompt: str,
        system_prompt: str = "",
        max_tokens: int = 2048,
        temperature: float = 0.3,
        s3_attachment: Optional[str] = None,
    ) -> str:
        """
        Submit a request to the Direct Model API.
        
        Args:
            prompt: The user prompt/query
            system_prompt: System instructions for the model
            max_tokens: Maximum tokens in response
            temperature: Model temperature (0-1)
            s3_attachment: Optional S3 URI for document attachment
            
        Returns:
            requestId for polling
        """
        # Build user message content (text + optional document attachment)
        user_content = []
        
        # Add document attachment first if provided
        if s3_attachment:
            # Convert HTTPS URL to S3 URI if needed
            s3_uri = s3_attachment
            if s3_attachment.startswith('https://') and '.s3.' in s3_attachment:
                # Parse HTTPS URL: https://bucket.s3.region.amazonaws.com/key
                # Convert to: s3://bucket/key
                match = re.match(r'https://([^.]+)\.s3\.[^/]+\.amazonaws\.com/(.+)', s3_attachment)
                if match:
                    bucket, key = match.groups()
                    s3_uri = f"s3://{bucket}/{key}"
                    logger.info("Converted HTTPS URL to S3 URI: %s", s3_uri)
            
            # Get file extension for format
            file_ext = s3_uri.split('.')[-1].lower()
            
            # Sanitize document name - only alphanumeric, whitespace, hyphens, parentheses, brackets
            # Remove extension and path, keep only filename without extension
            raw_name = s3_uri.split('/')[-1]
            # Remove extension
            if '.' in raw_name:
                raw_name = raw_name.rsplit('.', 1)[0]
            # Replace any remaining invalid characters with hyphens
            doc_name = re.sub(r'[^a-zA-Z0-9\s\-\(\)\[\]]', '-', raw_name)
            # Replace multiple consecutive hyphens/spaces with single
            doc_name = re.sub(r'-+', '-', doc_name)
            doc_name = re.sub(r'\s+', ' ', doc_name)
            doc_name = doc_name.strip('-').strip()
            
            # Ensure name is not empty
            if not doc_name:
                doc_name = "document"
            
            logger.info("Document name sanitized: %s -> %s (format: %s)", raw_name, doc_name, file_ext)
            
            user_content.append({
                "document": {
                    "format": file_ext,
                    "name": doc_name,
                    "source": {
                        "s3Location": {
                            "uri": s3_uri
                        }
                    }
                }
            })
        
        # Add text prompt
        user_content.append({"text": prompt})
        
        # Build payload in Bedrock Converse format
        payload = {
            "system": [{"text": system_prompt}] if system_prompt else [],
            "messages": [
                {
                    "role": "user",
                    "content": user_content
                }
            ],
            "inferenceConfig": {
                "maxTokens": max_tokens,
                "temperature": temperature
            }
        }
        
        logger.info(
            "Submitting Direct Model API request: url=%s, attachment=%s, max_tokens=%d, temperature=%.2f",
            self.base_url, s3_attachment or "none", max_tokens, temperature
        )
        
        try:
            response = requests.post(
                self.base_url,
                json=payload,
                timeout=self.timeout
            )
            response.raise_for_status()
            data = response.json()
            
            request_id = data.get("requestId")
            if not request_id:
                raise DirectModelAPIError("No requestId in response")
            
            logger.info("Direct Model API request submitted successfully: requestId=%s", request_id)
            return request_id
            
        except requests.RequestException as e:
            error_body = ""
            if hasattr(e, 'response') and e.response is not None:
                try:
                    error_body = e.response.text[:500]
                except Exception:
                    pass
            logger.error("Direct Model API submit error: %s | Body: %s", e, error_body)
            raise DirectModelAPIError(f"Failed to submit request: {e}")
    
    def poll_for_result(self, request_id: str) -> dict[str, Any]:
        """
        Poll the Direct Model API for the result of a request.
        
        Args:
            request_id: The requestId from submit_request
            
        Returns:
            The complete API response with the model output
        """
        poll_url = f"{self.base_url}/{request_id}"
        logger.info("Starting to poll for result: url=%s, max_attempts=%d, interval=%ds", 
                    poll_url, self.max_poll_attempts, self.poll_interval)
        
        for attempt in range(self.max_poll_attempts):
            try:
                response = requests.get(poll_url, timeout=self.timeout)
                response.raise_for_status()
                data = response.json()
                
                status = data.get("status", "").upper()
                
                # If output is present, it means the job is completed (API returns raw Bedrock response)
                if "output" in data:
                    # Extract the text response from the nested structure
                    output = data.get("output", {})
                    message = output.get("message", {})
                    content = message.get("content", [])
                    
                    if content and isinstance(content, list):
                        text = content[0].get("text", "")
                        logger.info("Poll completed for %s: status=COMPLETED (inferred), text_length=%d", 
                                   request_id, len(text))
                        return {"status": "completed", "text": text, "raw": data}
                    
                    logger.info("Poll completed for %s: status=COMPLETED (inferred), no content", request_id)
                    return {"status": "completed", "text": "", "raw": data}
                
                elif status == "COMPLETED":
                    # Keep this for backward compatibility if API changes
                    output = data.get("output", {})
                    message = output.get("message", {})
                    content = message.get("content", [])
                    
                    if content and isinstance(content, list):
                        text = content[0].get("text", "")
                        logger.info("Poll completed for %s: status=COMPLETED, text_length=%d", 
                                   request_id, len(text))
                        return {"status": "completed", "text": text, "raw": data}
                    
                    return {"status": "completed", "text": "", "raw": data}
                
                elif status == "FAILED":
                    error = data.get("error", "Unknown error")
                    raise DirectModelAPIError(f"Request failed: {error}")
                
                elif status in ("PENDING", "PROCESSING") or response.status_code == 202:
                    logger.debug(
                        "Polling attempt %d/%d for %s - status: %s",
                        attempt + 1, self.max_poll_attempts, request_id, status or "PENDING"
                    )
                    time.sleep(self.poll_interval)
                else:
                    # If we get here, it's an unknown state. But if status indicates pending, we should have caught it.
                    # If status is empty and no output, it might be a weird state.
                    logger.warning("Unknown response format for %s: %s", request_id, data)
                    time.sleep(self.poll_interval)
                    continue
                

                    
            except requests.RequestException as e:
                # Log detailed error info including response body if available
                error_details = str(e)
                if hasattr(e, 'response') and e.response is not None:
                    try:
                        error_details = f"{e} | Response: {e.response.text[:500]}"
                    except Exception:
                        pass
                logger.warning(
                    "Poll attempt %d/%d failed for %s: %s",
                    attempt + 1, self.max_poll_attempts, request_id, error_details
                )
                time.sleep(self.poll_interval)
        
        raise DirectModelAPIError(
            f"Polling timed out after {self.max_poll_attempts} attempts"
        )
    
    def extract_document_metadata(self, s3_uri: str) -> dict[str, Any]:
        """
        Extract metadata from a document using the Direct Model API.
        Sends document as S3 attachment - no text extraction needed.
        Loads prompts from database (AIPromptConfig) for configurability.
        
        Args:
            s3_uri: The S3 URI of the document (e.g., s3://bucket/path/file.pdf)
            
        Returns:
            Dictionary with keys: summary, language, highlights, suggested_folder, rename_suggestion
        """
        # Load prompt config from database
        config = get_metadata_prompt_config()
        system_prompt = config['system_prompt']
        vdr_folders = config['vdr_folders']
        max_tokens = config['max_tokens']
        temperature = config['temperature']
        
        # Build prompt - document is sent as attachment, so prompt just asks for analysis
        prompt = self._build_metadata_prompt(vdr_folders)
        
        try:
            # Submit the request with S3 document attachment
            request_id = self.submit_request(
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                s3_attachment=s3_uri
            )
            
            # Poll for result
            result = self.poll_for_result(request_id)
            text = result.get("text", "")
            
            # Parse JSON response
            metadata = self._parse_json_response(text)
            
            # Validate required fields
            required_fields = ['summary', 'language', 'highlights', 'suggested_folder']
            for field in required_fields:
                if field not in metadata:
                    metadata[field] = "" if field != "highlights" else []
            
            return metadata
            
        except Exception as e:
            logger.error("Failed to extract document metadata: %s", e)
            raise DirectModelAPIError(f"Metadata extraction failed: {e}")
    
    def _build_metadata_prompt(self, vdr_folders: list) -> str:
        """Build the metadata extraction prompt for the attached document."""
        return f"""Analyze the attached document and extract the following metadata for a virtual data room (VDR).

Provide the following in JSON format:
1. summary: A 2-3 sentence summary capturing important information (what period/company it relates to)
2. language: The document language (e.g., English, Spanish, French)
3. highlights: Key highlights (noteworthy figures, entities, events, or unusual disclosures) - array of 3-5 strings
4. suggested_folder: The most appropriate VDR folder from: {', '.join(vdr_folders)}
5. rename_suggestion: If the filename is unclear, suggest a better name (max 50 chars) with reason

Respond in JSON format only:
{{
    "summary": "...",
    "language": "...",
    "highlights": ["...", "...", "..."],
    "suggested_folder": "...",
    "rename_suggestion": {{"suggested_name": "..." or null, "reason": "..." or null}}
}}"""
    
    def _parse_json_response(self, text: str) -> dict[str, Any]:
        """Parse JSON from model response, handling markdown code blocks."""
        # Remove markdown code blocks if present
        text = text.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            # Skip first and last lines (the ``` markers)
            text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        
        # Remove any leading "json" language identifier
        if text.startswith("json"):
            text = text[4:].strip()
        
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.error("Failed to parse JSON response: %s\nResponse: %s", e, text[:500])
            raise DirectModelAPIError(f"Invalid JSON response: {e}")


# Singleton instance for convenience
_client: Optional[DirectModelAPIClient] = None


def get_client() -> DirectModelAPIClient:
    """Get or create the Direct Model API client singleton."""
    global _client
    if _client is None:
        _client = DirectModelAPIClient()
    return _client
