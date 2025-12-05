import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

from core.utils.s3_utils import get_s3_client


logger = logging.getLogger(__name__)

_LOCAL_TEMPLATE_DIR = Path(settings.BASE_DIR) / "core" / "data" / "vdr_templates"


class TemplateNotFound(Exception):
    """Raised when a template cannot be located on any backend."""


def _build_template_key(stage: str, funding_type: str) -> str:
    stage_part = (stage or "default").strip().lower()
    funding_part = (funding_type or "default").strip().upper()
    return f"{stage_part}__{funding_part}.json"


def _load_from_s3(stage: str, funding_type: str) -> Dict[str, Any] | None:
    bucket = getattr(settings, "AI_TEMPLATE_S3_BUCKET", None)
    if not bucket:
        return None

    prefix = getattr(settings, "AI_TEMPLATE_S3_PREFIX", "").strip("/")
    key = "/".join(filter(None, [prefix, _build_template_key(stage, funding_type)]))

    s3_client = get_s3_client()
    try:
        logger.debug("Fetching AI template from s3://%s/%s", bucket, key)
        response = s3_client.get_object(Bucket=bucket, Key=key)
        body = response["Body"].read()
        return json.loads(body)
    except s3_client.exceptions.NoSuchKey:
        logger.info("Template %s not found in bucket %s", key, bucket)
        return None
    except (ClientError, BotoCoreError) as exc:
        logger.warning("Unable to fetch template from S3 (%s/%s): %s", bucket, key, exc)
        return None


def _load_from_disk(stage: str, funding_type: str) -> Dict[str, Any] | None:
    candidate = _LOCAL_TEMPLATE_DIR / _build_template_key(stage, funding_type)
    if candidate.exists():
        try:
            return json.loads(candidate.read_text())
        except json.JSONDecodeError as exc:
            logger.error("Template %s is not valid JSON: %s", candidate, exc)
    return None


def load_template(stage: str | None = None, funding_type: str | None = None) -> Dict[str, Any]:
    """
    Load a VDR template from AI Prompt Config (same for all companies/types).
    
    Priority order:
    1. Database (AIPromptConfig.template_structure for ai_organize)
    2. Default template file (fallback)

    Args:
        stage: Company stage (not used anymore, kept for backward compatibility)
        funding_type: Funding type (not used anymore, kept for backward compatibility)

    Returns:
        dict: Template hierarchy suitable for prompting the AI model.

    Raises:
        TemplateNotFound: If no template could be located.
    """
    # Load from prompt config (same template for all)
    try:
        from core.models import AIPromptConfig
        prompt = AIPromptConfig.get_active_prompt('ai_organize')
        if prompt and prompt.template_structure:
            logger.info("Loaded template structure from AI Prompt Config")
            return prompt.template_structure
    except Exception as e:
        logger.warning("Error loading template from prompt config: %s", e)

    # Fall back to default template file
    default_path = _LOCAL_TEMPLATE_DIR / "default.json"
    if default_path.exists():
        logger.info("Falling back to default template file")
        return json.loads(default_path.read_text())
    
    raise TemplateNotFound("No template found in prompt config or default file")

