from django.conf import settings
from django.db.models import Q
from django.http import HttpResponseForbidden, JsonResponse
from django.utils.dateparse import parse_datetime
from django.utils.timezone import make_aware
from django.views import View

from core.models import RequestLog


class RequestLogFeedView(View):
    """
    Lightweight JSON feed for recent HTTP/RAG activity.
    Access is restricted via either a shared token or authenticated session.
    """

    http_method_names = ["get"]

    def dispatch(self, request, *args, **kwargs):
        token = request.headers.get("X-Log-Token") or request.GET.get("token")
        shared_secret = getattr(settings, "REQUEST_LOG_ACCESS_TOKEN", None)

        if shared_secret:
            if token != shared_secret:
                return HttpResponseForbidden("Invalid log access token.")
        elif not request.user.is_authenticated:
            return HttpResponseForbidden("Authentication required.")

        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        limit = min(max(int(request.GET.get("limit", 200)), 1), 1000)
        direction = request.GET.get("direction")
        correlation_id = request.GET.get("correlation_id")
        search = request.GET.get("search")
        since = request.GET.get("since")

        queryset = RequestLog.objects.all()

        if direction:
            queryset = queryset.filter(direction=direction.lower())
        if correlation_id:
            queryset = queryset.filter(correlation_id=correlation_id)
        if since:
            parsed = parse_datetime(since)
            if parsed and parsed.tzinfo is None:
                parsed = make_aware(parsed)
            if parsed:
                queryset = queryset.filter(created_at__gte=parsed)
        if search:
            queryset = queryset.filter(
                Q(path__icontains=search)
                | Q(body_preview__icontains=search)
                | Q(response_preview__icontains=search)
                | Q(rag_payload_preview__icontains=search)
                | Q(rag_response_preview__icontains=search)
                | Q(error_message__icontains=search)
            )

        queryset = queryset.order_by("-created_at")[:limit]

        results = [
            {
                "id": str(log.request_id),
                "correlation_id": str(log.correlation_id) if log.correlation_id else None,
                "direction": log.direction,
                "method": log.method,
                "path": log.path,
                "status_code": log.status_code,
                "duration_ms": log.duration_ms,
                "ip_address": log.ip_address,
                "user": log.user.email if log.user else None,
                "query_params": log.query_params,
                "body_preview": log.body_preview,
                "response_preview": log.response_preview,
                "rag_url": log.rag_url,
                "rag_status_code": log.rag_status_code,
                "rag_payload_preview": log.rag_payload_preview,
                "rag_response_preview": log.rag_response_preview,
                "error_message": log.error_message,
                "created_at": log.created_at.isoformat(),
            }
            for log in queryset
        ]

        return JsonResponse({"results": results})

