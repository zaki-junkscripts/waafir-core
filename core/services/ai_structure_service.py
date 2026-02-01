import copy
import json
import logging
import re
import time
from typing import Any, Dict, Iterable, List, Tuple

import requests
from django.conf import settings
from django.core.cache import cache
from django.db.models import Prefetch

from core.models import Document, DocumentArtifact, RequestLog
from core.utils.document_text_extractor import (
    DocumentTextExtractionError,
    extract_text_from_version,
)


logger = logging.getLogger(__name__)

# AWS Bedrock Retrieve operation has a 20000 character limit for retrievalQuery.text
# We truncate to 19900 to leave a small buffer
MAX_RAG_QUERY_LENGTH = 19900


def _truncate_rag_query(query: str) -> str:
    """
    Truncate query text to ensure it doesn't exceed AWS Bedrock's 20000 character limit.
    
    Args:
        query: The query text to potentially truncate
        
    Returns:
        Truncated query text (or original if within limit)
    """
    if not query:
        return query
    
    if len(query) <= MAX_RAG_QUERY_LENGTH:
        return query
    
    # Truncate and add indicator
    truncated = query[:MAX_RAG_QUERY_LENGTH]
    logger.warning(
        "RAG query truncated from %d to %d characters to meet AWS Bedrock limit",
        len(query),
        len(truncated)
    )
    return truncated

SUMMARY_PREFETCH = Prefetch(
    "latest_version__artifacts",
    queryset=DocumentArtifact.objects.filter(
        artifact_type=DocumentArtifact.ArtifactType.SUMMARY
    ),
)

SUMMARY_CACHE_TTL = getattr(settings, "AI_SUMMARY_CACHE_TTL", 900)
GENERIC_NAME_TOKENS = {"document", "file", "scan", "image", "untitled", "notes", "new", "doc"}
SENSITIVE_FRAGMENTS = ("token", "secret", "key", "authorization", "password")


def _truncate_for_log(value: str, limit: int) -> str:
    if not value:
        return ""
    if len(value) <= limit:
        return value
    return f"{value[:limit]}...(+{len(value) - limit} chars)"


def _safe_json_dump(payload: Dict[str, Any]) -> str:
    try:
        return json.dumps(payload)
    except TypeError:
        return str(payload)


def _redact_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    def _redact(value):
        if isinstance(value, dict):
            return {k: _redact(v) for k, v in value.items()}
        if isinstance(value, list):
            return [_redact(item) for item in value]
        if isinstance(value, str):
            lowered = value.lower()
            if any(fragment in lowered for fragment in SENSITIVE_FRAGMENTS):
                return "[redacted]"
        return value

    return {key: ("[redacted]" if any(fragment in key.lower() for fragment in SENSITIVE_FRAGMENTS) else _redact(value))
            for key, value in payload.items()}


def _log_rag_call(
    *,
    url: str,
    method: str,
    params: Dict[str, Any],
    response,
    duration_ms: float | None,
    error: str | None,
    correlation_id,
):
    if not getattr(settings, "REQUEST_LOGGING_ENABLED", False):
        return

    payload_limit = getattr(settings, "REQUEST_LOGGING_MAX_BODY_CHARS", 2000)
    response_limit = getattr(settings, "REQUEST_LOGGING_MAX_RESPONSE_CHARS", 1000)

    redacted = _redact_payload(params)
    payload_preview = _truncate_for_log(_safe_json_dump(redacted), payload_limit)
    response_text = ""
    status_code = None
    if response is not None:
        status_code = getattr(response, "status_code", None)
        try:
            response_text = response.text or ""
        except Exception:
            response_text = ""

    response_preview = _truncate_for_log(response_text, response_limit)

    try:
        RequestLog.objects.create(
            direction=RequestLog.Direction.RAG_OUTBOUND,
            method=method,
            path=url,
            status_code=status_code,
            duration_ms=round(duration_ms, 2) if duration_ms is not None else None,
            rag_url=url,
            rag_payload_preview=payload_preview,
            rag_response_preview=response_preview,
            rag_status_code=status_code,
            correlation_id=correlation_id,
            error_message=error or "",
        )
    except Exception:
        logger.exception("Failed to persist RAG outbound log entry")


def _summary_cache_key(version_id: str) -> str:
    return f"ai-summary:{version_id}"


def _extract_summary(document, *, tenant_id: str = None, dataroom_id: str = None) -> str | None:
    """
    Extract summary for a document.
    First checks METADATA artifacts (from background extraction), then cache.
    Does NOT call API (metadata extraction is background async process).
    """
    version = getattr(document, "latest_version", None)
    if not version:
        return None

    # PRIORITY 1: Check for pre-computed metadata from background extraction
    try:
        metadata_artifact = DocumentArtifact.objects.filter(
            document_version=version,
            artifact_type=DocumentArtifact.ArtifactType.METADATA,
            status='completed',
        ).first()
        
        if metadata_artifact and metadata_artifact.text:
            logger.debug("Using METADATA artifact summary for document %s", document.id)
            return metadata_artifact.text
    except Exception as exc:
        logger.warning("Error checking metadata artifact for %s: %s", document.id, exc)

    cache_key = _summary_cache_key(str(version.id))
    
    # PRIORITY 2: Check cache - this is shared with Summary feature
    cached_summary = cache.get(cache_key)
    if cached_summary:
        logger.debug("Summary cache HIT for document %s (version %s)", document.id, version.id)
        return cached_summary

    logger.debug("Summary cache MISS for document %s (version %s)", document.id, version.id)

    # Fallback to old logic: check artifacts
    try:
        artifacts = list(version.artifacts.all())
    except Exception:
        artifacts = []

    for artifact in artifacts:
        if (
            artifact.artifact_type == DocumentArtifact.ArtifactType.SUMMARY
            and artifact.text
        ):
            # Cache artifact summary - shared across features
            cache.set(cache_key, artifact.text, SUMMARY_CACHE_TTL)
            logger.debug("Cached artifact summary for document %s", document.id)
            return artifact.text

    # Final fallback: extract text excerpt
    excerpt = _extract_version_excerpt(version)
    if excerpt:
        # Cache excerpt as well - prevents re-extraction
        cache.set(cache_key, excerpt, SUMMARY_CACHE_TTL)
        logger.debug("Cached excerpt for document %s", document.id)
    return excerpt



def _extract_version_excerpt(version, limit: int = 1200) -> str | None:
    if not version:
        return None

    try:
        text = extract_text_from_version(version)
    except DocumentTextExtractionError:
        return None
    except Exception as exc:
        logger.warning("Unexpected error extracting text for %s: %s", version.id, exc)
        return None

    sanitized = " ".join(text.split())
    if not sanitized:
        return None
    if len(sanitized) > limit:
        return sanitized[:limit] + "..."
    return sanitized


def collect_documents(dataroom, *, tenant_id: str = None, dataroom_id: str = None) -> List[Dict[str, Any]]:
    """
    Serialize the latest state of documents for the AI lambda.
    Uses stored DocumentArtifact metadata (summary, rename, folder) instead of making live API calls.
    Filters out archived documents.
    """
    max_docs = getattr(settings, "AI_STRUCTURE_MAX_DOCUMENTS", 200)
    
    # Query for active documents with their artifacts
    qs = (
        Document.objects.filter(
            dataroom=dataroom,
            archived=False,
            is_folder=False,
        )
        .select_related("latest_version")
        .prefetch_related("latest_version__artifacts")
        .order_by("-updated_at")
    )

    docs_list = list(qs[:max_docs])
    
    documents: List[Dict[str, Any]] = []
    for doc in docs_list:
        latest = getattr(doc, "latest_version", None)
        if not latest:
            continue
            
        # Find METADATA artifact
        artifact = next(
            (a for a in latest.artifacts.all() 
             if a.artifact_type == DocumentArtifact.ArtifactType.METADATA 
             and a.status == 'completed'),
            None
        )
        
        # extract metadata
        summary = artifact.text if artifact else None
        rename = artifact.rename_suggestion if artifact else None
        folder = artifact.suggested_folder if artifact else None
        language = artifact.detected_language if artifact else None
        highlights = artifact.highlights if artifact else None

        documents.append(
            {
                "id": str(doc.id),
                "name": doc.document_name,
                "path": doc.document_path,
                "mime_type": doc.document_type or "",
                "size_bytes": doc.size or 0,
                "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
                "latest_version_id": str(latest.id),
                "s3_uri": latest.document_path,
                "summary": summary,
                "rename_suggestion": rename,
                "suggested_folder": folder,
                "language": language,
                "highlights": highlights,
            }
        )
    
    return documents


def build_payload(
    *,
    tenant_id: str,
    dataroom_id: str,
    stage: str,
    funding_type: str,
    template: Dict[str, Any],
    documents: List[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "tenant_id": tenant_id,
        "dataroom_id": dataroom_id,
        "stage": stage,
        "funding_type": funding_type,
        "template": template,
        "documents": documents,
    }


def _get_active_prompt_config(feature: str):
    """
    Get the active (committed) prompt configuration from the database.
    Returns None if no committed prompt exists.
    """
    try:
        from core.models import AIPromptConfig
        return AIPromptConfig.get_active_prompt(feature)
    except Exception as exc:
        logger.warning("Failed to load prompt config for %s: %s", feature, exc)
        return None


def _build_structure_prompt_from_template(payload: Dict[str, Any], template_str: str) -> str:
    """
    Build the AI Organise prompt using a template string from the database.
    Supports placeholders: {stage}, {funding_type}, {template}, {documents}
    """
    stage = payload.get('stage', 'seed')
    funding_type = payload.get('funding_type', 'equity')
    template_json = json.dumps(payload["template"], indent=2)
    
    # Format documents with their summaries
    document_lines = []
    for doc in payload["documents"]:
        summary = _strip_key_highlights(doc.get("summary") or "")
        line = (
            f"* document_id: {doc['id']}\n"
            f"* document_name: {doc['name']}\n"
            f"* summary: {summary}"
        )
        
        # Include rename suggestion if available
        rename = doc.get("rename_suggestion")
        if rename and isinstance(rename, dict) and rename.get("suggested_name"):
            line += f"\n* rename_suggestion: {rename.get('suggested_name')} (reason: {rename.get('reason', '')})"
            
        # Include suggested folder if available
        if doc.get("suggested_folder"):
            line += f"\n* suggested_folder: {doc.get('suggested_folder')}"
            
        document_lines.append(line)
    documents_text = "\n\n".join(document_lines)
    
    # Replace placeholders in template
    try:
        return template_str.format(
            stage=stage,
            funding_type=funding_type,
            template=template_json,
            documents=documents_text,
        )
    except KeyError as exc:
        logger.warning("Template placeholder error: %s. Falling back to hardcoded prompt.", exc)
        return _build_structure_prompt(payload)


def invoke_structure_model(payload: Dict[str, Any], *, correlation_id=None) -> Dict[str, Any]:
    """
    Send the Stage 1 prompt to the Direct Model API.
    Uses POST request with JSON body including system_prompt, max_tokens, and temperature.
    
    Now supports loading prompts from the database via AIPromptConfig model.
    If a committed prompt exists, it will be used instead of hardcoded prompts.
    """
    from core.services.direct_model_service import DirectModelAPIClient, get_metadata_prompt_config
    
    # We use DIRECT_MODEL_API_URL now
    api_url = getattr(settings, "DIRECT_MODEL_API_URL", None)
    if not api_url:
        logger.warning("DIRECT_MODEL_API_URL is not configured; falling back to heuristic output.")
        return heuristic_structure(payload["documents"], payload["template"])

    stage = payload.get("stage", "seed")
    funding_type = payload.get("funding_type", "equity")
    
    # Try to load prompt configuration from database
    prompt_config = _get_active_prompt_config('ai_organize')
    
    if prompt_config:
        # Use database prompt and template_structure
        logger.info("Using database prompt config: %s (v%d)", prompt_config.name, prompt_config.version)
        system_prompt = prompt_config.system_prompt.format(
            stage=stage,
            funding_type=funding_type,
        )
        
        # Use template_structure from prompt config (same template for all companies/types)
        # Prioritize prompt config template_structure over payload template
        if prompt_config.template_structure:
            payload = payload.copy()
            payload["template"] = prompt_config.template_structure
            logger.debug("Using template_structure from prompt config (same for all companies/types)")
        elif not payload.get("template"):
            # Fallback: try to load from default template file
            from core.utils.dataroom_template_loader import load_template, TemplateNotFound
            try:
                payload = payload.copy()
                payload["template"] = load_template(stage, funding_type)
                logger.debug("Using template from fallback loader")
            except TemplateNotFound:
                logger.warning("No template found in prompt config or fallback")
        
        prompt = _build_structure_prompt_from_template(
            payload,
            prompt_config.user_prompt_template
        )
        max_tokens = prompt_config.max_tokens
        temperature = prompt_config.temperature
        
    else:
        # Fallback to hardcoded prompts (legacy)
        logger.info("No active ai_organize prompt config found. Using legacy hardcoded prompts.")
        system_prompt = "You are an expert investment banker..."
        prompt = _build_structure_prompt(payload)
        max_tokens = 4000
        temperature = 0.0

    # Initialize client
    client = DirectModelAPIClient(
        base_url=settings.DIRECT_MODEL_API_URL,
        poll_interval=2, 
        max_poll_attempts=settings.DIRECT_MODEL_MAX_POLL_ATTEMPTS,
        timeout=settings.DIRECT_MODEL_TIMEOUT
    )
    
    try:
        start_time = time.time()
        
        # Submit execution
        request_id = client.submit_request(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            s3_attachment=None # Text only request
        )
        
        _log_rag_call(
            url=api_url,
            method="POST",
            params={"system": system_prompt, "user": prompt[:500] + "..."},
            response=None,
            duration_ms=None,
            error=None,
            correlation_id=correlation_id
        )
        
        # Poll for result
        result = client.poll_for_result(request_id)
        duration_ms = (time.time() - start_time) * 1000
        
        if result["status"] == "completed":
            response_text = result.get("text", "")
            
            _log_rag_call(
                url=api_url,
                method="POST",
                params={"request_id": request_id},
                response=type('Response', (), {'status_code': 200, 'text': response_text}),
                duration_ms=duration_ms,
                error=None,
                correlation_id=correlation_id
            )
            
            return _parse_model_response(response_text)
            
        else:
            raise Exception(f"Direct API failed: {result.get('raw', {})}")

    except Exception as exc:
        logger.error("Error invoking structure model via Direct API: %s", exc)
        
        _log_rag_call(
            url=api_url,
            method="POST",
            params={},
            response=None,
            duration_ms=(time.time() - start_time) * 1000 if 'start_time' in locals() else 0,
            error=str(exc),
            correlation_id=correlation_id
        )
        
        # Fallback to heuristic
        return heuristic_structure(payload["documents"], payload["template"])


def _truncate_summary_to_words(text: str, max_words: int = 100) -> str:
    """
    Truncate text to a maximum number of words.
    
    Args:
        text: The text to truncate
        max_words: Maximum number of words to keep (default: 100)
    
    Returns:
        Truncated text with "..." appended if truncated
    """
    if not text:
        return ""
    
    words = text.split()
    if len(words) <= max_words:
        return text
    
    truncated = " ".join(words[:max_words])
    return truncated + "..."


def _strip_key_highlights(text: str) -> str:
    """
    Strip Key Highlights section from summary for organize prompt.
    Keeps only Summary and Suggested VDR Folder Path which are useful for organization.
    
    Args:
        text: The full summary text from RAG
    
    Returns:
        Summary text with Key Highlights section removed
    """
    if not text:
        return ""
    
    # Remove **Key Highlights:** section and everything after it until the next section or end
    # Pattern matches "**Key Highlights:**" followed by content until "**" (next section) or "---" or end
    cleaned = re.sub(
        r'\*\*Key Highlights:\*\*[\s\S]*?(?=\*\*[^*]|\n---|\Z)',
        '',
        text,
        flags=re.IGNORECASE
    )
    
    # Clean up any extra whitespace/newlines
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    
    return cleaned.strip()


def _build_structure_prompt(payload: Dict[str, Any]) -> str:
    """
    Build the AI Organise prompt according to the specification.
    Uses the role of a junior investment banker and includes structured summaries.
    Summaries are truncated to 100 words max to keep URL size manageable for GET requests.
    """
    stage = payload.get('stage', 'seed')
    funding_type = payload.get('funding_type', 'equity')
    template_str = json.dumps(payload["template"], indent=2)
    
    # Format documents with their summaries (strip Key Highlights to reduce noise)
    document_lines = []
    for doc in payload["documents"]:
        summary = _strip_key_highlights(doc.get("summary") or "")
        document_lines.append(
            f"* document_id: {doc['id']}\n"
            f"* document_name: {doc['name']}\n"
            f"* summary: {summary}"
        )
    
    documents_text = "\n\n".join(document_lines)

    prompt = f"""You will be given:
A folder taxonomy (specific to the company's stage and the type of funding being raised)
A list of documents, each containing:
* document_id
* document_name
* summary (structured summary including a suggested folder path)

Your task is to analyse all summaries and produce a complete, investor-ready VDR structure.

Return JSON only with the following keys:

{{
  "suggested_structure": {{
      // Full template hierarchy.
      // Each leaf node must contain an array of document_names assigned to that path.
      // Empty leaves should remain empty.
  }},
  "missing_sections": [
      // List template paths where no documents have been provided
      // but which are expected for this stage of company & fundraising type.
  ],
  "completeness_score": 0-100,
      // Score based on % of required sections populated.
      // Weight governance, financial statements, legal, and commercial documents more heavily.
  "document_mappings": [
      {{
        "document_id": "...",
        "document_name": "...",
        "suggested_path": "Section/Subsection/Subfolder"
      }}
  ],
  "rename_suggestions": [
      {{
        "document_id": "...",
        "current_name": "...",
        "suggested_name": "...",  // MUST be concise, max 50 characters
        "reason": "..."  // MUST be specific and explain WHY this rename improves clarity
      }}
  ]
}}

Additional instructions:
Use only the folder paths provided in the taxonomy — do not invent new folder names.
If a summary's suggested path conflicts with the taxonomy, choose the closest valid folder and explain in reason.
For rename suggestions: be liberal in suggesting renames to improve investor readability. Recommend renaming when current names are unclear, inconsistent, non-descriptive, too technical, or could benefit from better context. Keep suggested_name under 50 characters and provide a SPECIFIC reason explaining what issue the rename solves (e.g., "Generic filename lacks context - new name identifies the agreement type and date" or "Technical filename unclear to investors - new name describes document purpose"). Avoid generic reasons. Aim for 5-10 rename suggestions per run.
Treat investor-readiness as the priority: highlight any missing financials, legal agreements, governance documents, or commercial pipeline items.
Ensure the JSON is syntactically valid and contains no commentary outside the JSON object.

Return JSON only.

Folder taxonomy:
{template_str}

Documents:
{documents_text}"""
    
    return prompt


def _parse_model_response(content) -> Dict[str, Any] | None:
    if isinstance(content, dict):
        return content

    if not isinstance(content, str):
        return None

    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


# --- Heuristic fallback ---------------------------------------------------- #

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+")


def heuristic_structure(documents, template):
    structure = copy.deepcopy(template)
    leaf_paths = list(_walk_leaf_paths(structure))
    if not leaf_paths:
        structure = {"Uncategorized": []}
        leaf_paths = [(["Uncategorized"], structure["Uncategorized"])]

    assignments = []
    for document in documents:
        tokens = _tokenize(document["name"])
        matched_path = _match_path(tokens, leaf_paths)
        _insert_into_structure(structure, matched_path, document["name"])
        assignments.append(
            {
                "document_id": document["id"],
                "document_name": document["name"],
                "suggested_path": "/".join(matched_path),
            }
        )

    missing_sections = [
        "/".join(path) for path, node in _walk_leaf_paths(structure) if len(node) == 0
    ]

    total_leafs = len(list(_walk_leaf_paths(structure)))
    filled_leafs = len(
        [1 for _, node in _walk_leaf_paths(structure) if len(node) > 0]
    )
    completeness = int((filled_leafs / total_leafs) * 100) if total_leafs else 0

    return {
        "suggested_structure": structure,
        "missing_sections": missing_sections,
        "completeness_score": completeness,
        "document_mappings": assignments,
        "source": "heuristic",
        "rename_suggestions": _fallback_rename_suggestions(documents),
    }


def _walk_leaf_paths(
    structure: Dict[str, Any], prefix: Iterable[str] | None = None
) -> Iterable[Tuple[List[str], List[str]]]:
    prefix = list(prefix or [])
    for key, value in structure.items():
        current_path = prefix + [key]
        if isinstance(value, dict):
            yield from _walk_leaf_paths(value, current_path)
        elif isinstance(value, list):
            yield current_path, value


def _tokenize(name: str) -> List[str]:
    return [token.lower() for token in TOKEN_PATTERN.findall(name or "")]


def _match_path(tokens: List[str], leaf_paths: List[Tuple[List[str], List[str]]]) -> List[str]:
    if not tokens or not leaf_paths:
        return leaf_paths[0][0]

    best_score = -1
    best_path = leaf_paths[0][0]
    for path, _node in leaf_paths:
        haystack = "/".join(path).lower()
        score = sum(1 for token in tokens if token in haystack)
        if score > best_score:
            best_score = score
            best_path = path
    return best_path


def _insert_into_structure(structure: Dict[str, Any], path: List[str], name: str):
    node: Any = structure
    for idx, part in enumerate(path):
        if isinstance(node, dict):
            if part not in node:
                node[part] = [] if idx == len(path) - 1 else {}
            node = node[part]
        else:
            # path references array branch; append directly
            break

    if isinstance(node, list):
        node.append(name)


def _fallback_rename_suggestions(documents: List[Dict[str, Any]], limit: int = 10) -> List[Dict[str, str]]:
    priority: List[Dict[str, str]] = []
    secondary: List[Dict[str, str]] = []

    for doc in documents:
        name = (doc.get("name") or "").strip()
        summary = (doc.get("summary") or "").strip()
        if not name:
            continue

        # Try to derive from summary if available
        if summary:
            suggested = _derive_name_from_summary(summary, default=name)
        else:
            # No summary - intelligently clean up the filename itself
            suggested = _derive_name_from_filename(name)
        
        if not suggested or suggested.lower() == name.lower():
            continue

        # Generate specific reason based on what makes the name ambiguous
        reason = _generate_rename_reason(name)

        entry = {
            "document_id": doc.get("id"),
            "current_name": name,
            "suggested_name": suggested,
            "reason": reason,
        }

        if _looks_ambiguous(name):
            priority.append(entry)
        else:
            secondary.append(entry)

        if len(priority) >= limit:
            break

    combined = priority + secondary
    return combined[:limit]


def _derive_name_from_summary(summary: str, default: str, max_words: int = 4) -> str:
    """
    Derive a concise filename from summary, max 4 words and 50 characters.
    Handles new RAG summary format with VDR path and structured sections.
    """
    import re
    
    if not summary:
        return default
    
    # Try to extract from "Suggested VDR Folder Path" if present
    vdr_match = re.search(
        r'\*\*Suggested VDR Folder Path:\*\*\s*\n\s*(.+)',
        summary,
        re.IGNORECASE
    )
    if vdr_match:
        vdr_path = vdr_match.group(1).strip()
        # Take the last part of the path (most specific)
        parts = vdr_path.split('>')
        if parts:
            last_part = parts[-1].strip()
            if last_part and len(last_part) <= 50:
                return last_part
    
    # Extract actual summary text (skip markdown formatting)
    # Remove --- markers
    text = re.sub(r'^---\s*$', '', summary, flags=re.MULTILINE)
    # Remove **Summary:** heading
    text = re.sub(r'\*\*Summary:\*\*', '', text, flags=re.IGNORECASE)
    # Remove **Suggested VDR Folder Path:** section and everything after
    text = re.sub(
        r'\*\*Suggested VDR Folder Path:\*\*[\s\S]*',
        '',
        text,
        flags=re.IGNORECASE
    )
    
    # Clean and extract first meaningful sentence
    text = text.strip()
    if not text:
        return default
    
    # Take first sentence or first 100 chars
    sentences = re.split(r'[.!?]\s+', text)
    if sentences:
        first_sentence = sentences[0].strip()
        # Remove "The document is" or similar prefixes
        first_sentence = re.sub(r'^(The document is|This document|This is)\s+', '', first_sentence, flags=re.IGNORECASE)
        
        # Clean and extract keywords
        clean = re.sub(r'[^A-Za-z0-9\s\-\&]', '', first_sentence).strip()
        if clean:
            words = clean.split()[:max_words]
            candidate = ' '.join(words).title()
            
            # Hard limit at 50 characters
            if len(candidate) > 50:
                candidate = candidate[:47] + '...'
            
            if candidate and candidate.lower() != default.lower():
                return candidate
    
    return default


def _derive_name_from_filename(filename: str) -> str:
    """Intelligently clean up a filename when no summary is available."""
    # Remove extension
    base = filename.rsplit(".", 1)[0]
    original_base = base
    
    # Replace underscores with spaces
    base = base.replace("_", " ")
    
    # Remove common technical suffixes like "_page-0001", "-v1", etc.
    base = re.sub(r"[-_]\s*page[-_]?\d+", "", base, flags=re.IGNORECASE)
    base = re.sub(r"[-_]\s*v\d+", "", base, flags=re.IGNORECASE)
    
    # Remove date prefixes in format YYYYMM or YYYYMMDD at start with separator
    base = re.sub(r"^\d{6,8}\s*[-–—]\s*", "", base)
    
    # Clean up extra whitespace
    base = " ".join(base.split())
    
    # Convert to proper title case
    base = base.title()
    
    # Remove trailing punctuation and clean up
    base = re.sub(r"\s*[-–—:;,]\s*$", "", base)
    base = base.strip()
    
    # If we have a pattern like "Company Name - Document Type" or "Company Name – Document Type"
    # Keep the more specific/descriptive part (usually after the separator)
    # But only if both parts are substantial
    if " - " in base or " – " in base or " — " in base:
        # Split on common separators
        parts = re.split(r"\s+[-–—]\s+", base)
        if len(parts) >= 2:
            # Check if last part is more descriptive (has meaningful keywords)
            last_part = parts[-1].strip()
            first_parts = " ".join(parts[:-1]).strip()
            
            # Keywords that indicate descriptive content
            descriptive_keywords = {
                'profile', 'profiles', 'certificate', 'structure', 'shareholding',
                'agreement', 'contract', 'deck', 'plan', 'report', 'statement',
                'forecast', 'projection', 'license', 'overview', 'update', 'pitch',
                'incorporation', 'register', 'financial', 'legal', 'nda'
            }
            
            last_lower = last_part.lower()
            has_descriptive = any(kw in last_lower for kw in descriptive_keywords)
            
            # If last part has descriptive keywords and is not too short, prefer it
            if has_descriptive and len(last_part.split()) >= 1:
                base = last_part
            # If first part is just a company name and last part is substantial, prefer last
            elif len(first_parts.split()) >= 3 and len(last_part.split()) >= 2:
                base = last_part
    
    # Limit length but be smart about it
    if len(base) > 50:
        # Try to cut at word boundary near 50 chars
        words = base.split()
        result = []
        length = 0
        for word in words:
            if length + len(word) + 1 <= 47:  # +1 for space
                result.append(word)
                length += len(word) + 1
            else:
                break
        if result:
            base = " ".join(result) + "..."
        else:
            base = base[:47] + "..."
    
    # Remove any trailing punctuation again after truncation
    base = re.sub(r"\s*[.,:;!?-–—]\s*$", "", base)
    base = base.strip()
    
    # If result is empty or too similar to original (just whitespace/case changes), return original
    if not base or len(base) < 3:
        return filename
    
    base_normalized = base.lower().replace(" ", "")
    orig_normalized = original_base.lower().replace("_", "").replace(" ", "").replace("-", "")
    if base_normalized == orig_normalized:
        return filename
    
    return base


def _generate_rename_reason(name: str) -> str:
    """Generate a specific reason explaining why a filename should be renamed."""
    base = name.rsplit(".", 1)[0].lower()
    
    # Check for very short names
    if len(base) <= 5:
        return "Filename too short to be descriptive for investors"
    
    # Check for generic tokens
    if any(token in base for token in GENERIC_NAME_TOKENS):
        return "Generic filename lacks business context"
    
    # Check for technical/numbered naming
    if re.fullmatch(r"(doc|file)\d+", base.replace(" ", "")):
        return "Technical filename unclear - new name describes content"
    
    # Check for underscores (technical naming)
    if "_" in base:
        return "Technical naming convention - new name more investor-friendly"
    
    # Check for names starting with 'new'
    if base.startswith("new "):
        return "Temporary naming detected - new name identifies document type"
    
    # Default for other ambiguous cases
    return "Current name lacks clarity - new name improves readability"


def _looks_ambiguous(name: str) -> bool:
    """Check if a filename is ambiguous or unclear for investors."""
    base = name.rsplit(".", 1)[0].lower()
    
    # Short names are almost always ambiguous
    if len(base) <= 15:
        return True
    
    # Generic tokens indicate unclear naming
    if any(token in base for token in GENERIC_NAME_TOKENS):
        return True
    
    # Technical naming patterns
    if "_" in base or base.startswith("new "):
        return True
    
    # Numbered documents are ambiguous
    if re.fullmatch(r"(doc|file)\d+", base.replace(" ", "")):
        return True
    
    # Contains multiple numbers (likely technical/sequential naming)
    if len(re.findall(r"\d+", base)) >= 2:
        return True
    
    # No spaces usually means technical naming
    if " " not in base and len(base) > 5:
        return True
    
    # All lowercase without proper capitalization
    if base == base.lower() and not base.startswith("e") and len(base) > 3:
        return True
    
    return False
