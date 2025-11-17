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


@lru_cache(maxsize=32)
def load_template(stage: str | None, funding_type: str | None) -> Dict[str, Any]:
    """
    Load a VDR template from S3 or the local fallback directory.

    Args:
        stage: Company stage (seed, growth_stage, etc.)
        funding_type: Funding type (EQUITY, VENTURE_DEBT, etc.)

    Returns:
        dict: Template hierarchy suitable for prompting the AI model.

    Raises:
        TemplateNotFound: If no template could be located.
    """

    template = _load_from_s3(stage, funding_type)
    if not template:
        template = _load_from_disk(stage, funding_type)

    if not template:
        default_path = _LOCAL_TEMPLATE_DIR / "default.json"
        if default_path.exists():
            logger.info(
                "Falling back to default dataroom template for stage=%s funding=%s",
                stage,
                funding_type,
            )
            return json.loads(default_path.read_text())
        raise TemplateNotFound(f"No template found for stage={stage} funding={funding_type}")

    return template

