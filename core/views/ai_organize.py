import json
import logging
from io import BytesIO

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from core.models import Dataroom, Transaction
from core.permissions import can_view_dataroom_documents
from core.services.ai_structure_service import (
    build_payload,
    collect_documents,
    invoke_structure_model,
)
from core.utils.dataroom_template_loader import TemplateNotFound, load_template
from core.utils.profile_utils import get_active_business_profile


logger = logging.getLogger(__name__)


def _get_or_create_dataroom(business_profile):
    try:
        return business_profile.dataroom
    except Dataroom.DoesNotExist:
        return Dataroom.objects.create(
            name=f"{business_profile.company_name} Dataroom",
            business_profile=business_profile,
        )


def _default_funding_type(business_profile) -> str:
    transaction = (
        business_profile.transactions.filter(status="ACTIVE")
        .order_by("-created_at")
        .first()
    )
    if transaction:
        return transaction.transaction_type
    return Transaction.TRANSACTION_TYPE_CHOICES[0][0]


def _cache_key(user_id: int) -> str:
    timestamp = timezone.now().timestamp()
    return f"ai-organize:{user_id}:{int(timestamp * 1000)}"


@login_required(login_url="login")
@require_POST
def suggest_dataroom_structure(request):
    user_profile = get_active_business_profile(request)
    if not user_profile:
        return JsonResponse({"error": "No active organization selected."}, status=400)

    business_profile = user_profile.business_profile
    if not can_view_dataroom_documents(request.user, business_profile):
        return JsonResponse({"error": "You do not have permission to view this dataroom."}, status=403)

    try:
        dataroom = _get_or_create_dataroom(business_profile)
    except Exception as exc:
        logger.exception("Unable to load dataroom for profile %s", business_profile.id)
        return JsonResponse({"error": "Unable to load dataroom."}, status=500)

    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    force_refresh = body.get("force_refresh", False)
    stage = (body.get("stage") or business_profile.business_segment or "seed").lower()
    funding_type = body.get("funding_type") or _default_funding_type(business_profile)

    shared_cache_key = f"ai-organize:data:{dataroom.id}:{stage}:{funding_type}"
    shared_cache = None if force_refresh else cache.get(shared_cache_key)

    if shared_cache:
        documents = shared_cache["documents"]
        template = shared_cache["template"]
        ai_result = shared_cache["result"]
    else:
        documents = collect_documents(
            dataroom,
            tenant_id=str(business_profile.id),
            dataroom_id=str(dataroom.id)
        )
        if not documents:
            return JsonResponse({"error": "No documents found in the dataroom."}, status=400)

        # Load template from prompt config (same for all companies/types)
        from core.models import AIPromptConfig
        prompt_config = AIPromptConfig.get_active_prompt('ai_organize')
        if prompt_config and prompt_config.template_structure:
            template = prompt_config.template_structure
        else:
            # Fallback to default template file
            try:
                template = load_template(stage, funding_type)
            except TemplateNotFound:
                return JsonResponse({"error": "No template structure found. Please configure the template in AI Prompt Config."}, status=404)

        payload = build_payload(
            tenant_id=str(business_profile.id),
            dataroom_id=str(dataroom.id),
            stage=stage,
            funding_type=funding_type,
            template=template,
            documents=documents,
        )

        ai_result = invoke_structure_model(payload, correlation_id=getattr(request, "correlation_id", None))

        cache.set(
            shared_cache_key,
            {"documents": documents, "template": template, "result": ai_result},
            getattr(settings, "AI_STRUCTURE_CACHE_TTL", 900),
        )

    cache_payload = {
        "result": ai_result,
        "template": template,
        "documents": documents,
        "stage": stage,
        "funding_type": funding_type,
        "generated_at": timezone.now().isoformat(),
        "user_id": request.user.id,
        "business_profile_id": str(business_profile.id),
        "metadata": {
            "company_name": business_profile.company_name,
            "generated_by": request.user.get_full_name() or request.user.email,
        },
    }
    cache_key = _cache_key(request.user.id)
    cache_timeout = getattr(settings, "AI_STRUCTURE_CACHE_TTL", 900)
    cache.set(cache_key, cache_payload, cache_timeout)

    return JsonResponse(
        {
            "result": ai_result,
            "template": template,
            "documents": documents,
            "stage": stage,
            "funding_type": funding_type,
            "cache_key": cache_key,
        }
    )


@login_required(login_url="login")
@require_GET
def export_structure_report(request):
    cache_key = request.GET.get("cache_key")
    export_format = request.GET.get("format", "json").lower()

    if not cache_key:
        return JsonResponse({"error": "Missing cache_key parameter."}, status=400)

    cached = cache.get(cache_key)
    if not cached or cached.get("user_id") != request.user.id:
        return JsonResponse({"error": "Export session has expired. Please rerun AI Organise."}, status=404)

    if export_format == "json":
        payload = json.dumps(cached["result"], indent=2)
        response = HttpResponse(payload, content_type="application/json")
        response["Content-Disposition"] = 'attachment; filename="ai-organize.json"'
        return response

    if export_format != "pdf":
        return JsonResponse({"error": "Unsupported export format."}, status=400)

    pdf_bytes = _build_pdf(cached)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="ai-organize.pdf"'
    return response


def _build_pdf(cached_payload: dict) -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter

    metadata = cached_payload.get("metadata", {})
    result = cached_payload.get("result", {})
    missing = result.get("missing_sections", [])
    score = result.get("completeness_score", 0)
    mappings = result.get("document_mappings", [])

    y = height - 50
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(40, y, "AI Organise Summary")

    pdf.setFont("Helvetica", 10)
    y -= 20
    pdf.drawString(40, y, f"Company: {metadata.get('company_name', 'N/A')}")
    y -= 15
    pdf.drawString(40, y, f"Stage: {cached_payload.get('stage')} | Funding: {cached_payload.get('funding_type')}")
    y -= 15
    pdf.drawString(40, y, f"Completeness Score: {score}%")

    y -= 30
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "Missing Sections")
    pdf.setFont("Helvetica", 10)
    y -= 15

    if not missing:
        pdf.drawString(60, y, "None 🎉")
        y -= 20
    else:
        for item in missing:
            if y < 60:
                pdf.showPage()
                y = height - 50
            pdf.drawString(60, y, f"- {item}")
            y -= 15

    y -= 10
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "Suggested Placements")
    pdf.setFont("Helvetica", 10)
    y -= 20

    if not mappings:
        pdf.drawString(60, y, "No placement data available.")
    else:
        for assignment in mappings:
            if y < 60:
                pdf.showPage()
                y = height - 50
            line = f"{assignment['document_name']}  →  {assignment['suggested_path']}"
            pdf.drawString(60, y, line)
            y -= 15

    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()

