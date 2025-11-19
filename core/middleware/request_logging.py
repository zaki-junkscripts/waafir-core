import json
import logging
import time
import uuid
from typing import Any, Dict

from django.conf import settings
from django.http import HttpRequest, HttpResponse

from core.models import RequestLog

logger = logging.getLogger(__name__)


SENSITIVE_SUBSTRINGS = ("password", "token", "secret", "authorization", "api_key", "apikey", "key", "cookie")


class RequestLoggingMiddleware:
    """
    Persist lightweight metadata for every incoming HTTP request to support
    transparent monitoring in staging environments.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.enabled = getattr(settings, "REQUEST_LOGGING_ENABLED", False)
        self.max_body_chars = getattr(settings, "REQUEST_LOGGING_MAX_BODY_CHARS", 2000)
        self.max_response_chars = getattr(settings, "REQUEST_LOGGING_MAX_RESPONSE_CHARS", 1000)
        self.excluded_prefixes = getattr(
            settings,
            "REQUEST_LOGGING_EXCLUDE_PREFIXES",
            ["/static/", "/media/"],
        )

    def __call__(self, request: HttpRequest):
        if not self.enabled or self._should_skip(request.path):
            return self.get_response(request)

        request_id = uuid.uuid4()
        request.request_id = request_id
        request.correlation_id = request_id

        body_preview = self._extract_body(request)
        start = time.perf_counter()
        response: HttpResponse | None = None
        try:
            response = self.get_response(request)
            return response
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            try:
                self._persist_log(request, response, body_preview, duration_ms, request_id)
            except Exception:
                logger.exception("Failed to persist request log for %s", request.path)

    def _should_skip(self, path: str) -> bool:
        if not path:
            return False
        # Always exclude Stripe webhook endpoint to prevent body consumption
        # which breaks signature verification
        if path.startswith("/api/stripe/webhook"):
            return True
        return any(path.startswith(prefix) for prefix in self.excluded_prefixes or [])

    def _extract_body(self, request: HttpRequest) -> str:
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return ""
        content_type = (request.META.get("CONTENT_TYPE") or "").lower()
        if "multipart/form-data" in content_type:
            return "[multipart payload omitted]"
        try:
            raw_body = request.body
        except Exception:
            return "[unavailable]"
        if not raw_body:
            return ""
        try:
            decoded = raw_body.decode("utf-8")
        except UnicodeDecodeError:
            return "[binary payload omitted]"
        decoded = decoded.strip()
        if not decoded:
            return ""
        try:
            parsed = json.loads(decoded)
            sanitized = self._redact_structure(parsed)
            preview = json.dumps(sanitized)
        except ValueError:
            preview = decoded
        return self._truncate(preview, self.max_body_chars)

    def _extract_response(self, response: HttpResponse | None) -> str:
        if not response or not hasattr(response, "content"):
            return ""
        if getattr(response, "streaming", False):
            return "[streaming response]"
        try:
            content = response.content.decode("utf-8")
        except UnicodeDecodeError:
            return "[binary response]"
        return self._truncate(content, self.max_response_chars)

    def _persist_log(
        self,
        request: HttpRequest,
        response: HttpResponse | None,
        body_preview: str,
        duration_ms: float,
        request_id: uuid.UUID,
    ) -> None:
        headers = self._capture_headers(request)
        query_params = self._capture_query_params(request)
        ip_address = self._resolve_ip(request)
        response_preview = self._extract_response(response)
        status_code = getattr(response, "status_code", None)

        RequestLog.objects.create(
            request_id=request_id,
            correlation_id=request_id,
            direction=RequestLog.Direction.INBOUND,
            method=request.method,
            path=request.get_full_path(),
            status_code=status_code,
            duration_ms=round(duration_ms, 2),
            ip_address=ip_address,
            user=request.user if getattr(request, "user", None) and request.user.is_authenticated else None,
            query_params=query_params,
            headers=headers,
            body_preview=body_preview,
            response_preview=self._redact_text(response_preview),
        )

    def _capture_headers(self, request: HttpRequest) -> Dict[str, str]:
        tracked = getattr(
            settings,
            "REQUEST_LOGGING_HEADER_WHITELIST",
            ["User-Agent", "Referer", "Content-Type", "X-Request-ID"],
        )
        header_map: Dict[str, str] = {}
        for header in tracked:
            meta_key = header.upper().replace("-", "_")
            value = request.META.get(f"HTTP_{meta_key}") or request.META.get(meta_key)
            if value:
                header_map[header] = self._redact_text(value)
        return header_map

    def _capture_query_params(self, request: HttpRequest) -> Dict[str, Any]:
        params: Dict[str, Any] = {}
        for key, values in request.GET.lists():
            redacted_key = key
            redacted_values = [self._redact_value(key, value) for value in values]
            params[redacted_key] = redacted_values if len(redacted_values) > 1 else redacted_values[0]
        return params

    def _resolve_ip(self, request: HttpRequest) -> str:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR", "")

    def _truncate(self, value: str, limit: int) -> str:
        if not value or len(value) <= limit:
            return self._redact_text(value)
        truncated = value[:limit]
        remainder = len(value) - limit
        return f"{self._redact_text(truncated)}...(+{remainder} chars)"

    def _redact_structure(self, data: Any):
        if isinstance(data, dict):
            return {key: self._redact_structure(self._redact_value(key, value)) for key, value in data.items()}
        if isinstance(data, list):
            return [self._redact_structure(item) for item in data]
        return data

    def _redact_value(self, key: str, value: Any):
        if isinstance(value, (dict, list)):
            return self._redact_structure(value)
        if key and any(fragment in key.lower() for fragment in SENSITIVE_SUBSTRINGS):
            return "[redacted]"
        if isinstance(value, str):
            return self._redact_text(value)
        return value

    def _redact_text(self, value: str | None) -> str:
        if not value:
            return ""
        lowered = value.lower()
        if any(fragment in lowered for fragment in SENSITIVE_SUBSTRINGS):
            return "[redacted]"
        return value

