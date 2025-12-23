import json
import logging
from datetime import date
from io import BytesIO

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from core.models import Dataroom, Transaction, Document, Subscription
from core.models.transaction.transaction_document import TransactionDocument
from core.permissions import can_view_dataroom_documents, can_modify_transaction_attributes
from core.services.ai_structure_service import (
    build_payload,
    collect_documents,
    invoke_structure_model,
)
from core.utils.dataroom_template_loader import TemplateNotFound, load_template
from core.utils.profile_utils import get_active_business_profile
from core.utils.dataroom_helpers import get_document_latest_version_number, normalize_virtual_path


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


@login_required(login_url="login")
@require_POST
def create_transaction_from_ai_organize(request):
    """
    Create a new transaction and add documents from AI organize suggestions.
    
    This endpoint:
    1. Creates a transaction with the provided details
    2. Adds all documents from the AI organize cache to the transaction
    3. Maintains the document order from the AI organize suggestions
    
    Expected POST data:
    - cache_key: The cache key from the AI organize results
    - transaction_type: Transaction type (EQUITY, CONVERTIBLE_DEBT, etc.)
    - currency: Currency code (USD, GBP, EUR, AED)
    - target_size: Target transaction size
    - target_closing_date: Target closing date (YYYY-MM-DD)
    - custom_transaction_type: Optional custom type if transaction_type is OTHER
    """
    user_profile = get_active_business_profile(request)
    if not user_profile:
        return JsonResponse({"success": False, "error": "No active organization selected."}, status=400)

    business_profile = user_profile.business_profile

    # Check if user has permission to create transactions
    if not can_modify_transaction_attributes(request.user, business_profile):
        return JsonResponse({
            "success": False,
            "error": "You do not have permission to create transactions. Only owners, admins, and editors can create transactions."
        }, status=403)

    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Invalid JSON payload."}, status=400)

    # Validate required fields
    cache_key = body.get("cache_key")
    transaction_type = body.get("transaction_type")
    currency = body.get("currency")
    target_size = body.get("target_size")
    target_closing_date = body.get("target_closing_date")
    custom_transaction_type = body.get("custom_transaction_type", "")

    if not all([cache_key, transaction_type, currency, target_size, target_closing_date]):
        return JsonResponse({
            "success": False,
            "error": "Missing required fields: cache_key, transaction_type, currency, target_size, and target_closing_date are required."
        }, status=400)

    # Validate transaction type
    valid_transaction_types = [choice[0] for choice in Transaction.TRANSACTION_TYPE_CHOICES]
    if transaction_type not in valid_transaction_types:
        return JsonResponse({"success": False, "error": "Invalid transaction type."}, status=400)

    # Validate currency
    valid_currencies = [choice[0] for choice in Transaction.CURRENCY_CHOICES]
    if currency not in valid_currencies:
        return JsonResponse({"success": False, "error": "Invalid currency."}, status=400)

    # Validate target_size
    try:
        target_size = float(target_size)
        if target_size <= 0:
            return JsonResponse({"success": False, "error": "Target size must be greater than zero."}, status=400)
    except (ValueError, TypeError):
        return JsonResponse({"success": False, "error": "Invalid target size."}, status=400)

    # Validate date
    try:
        closing_date = date.fromisoformat(target_closing_date)
        if closing_date < date.today():
            return JsonResponse({"success": False, "error": "Target closing date cannot be in the past."}, status=400)
    except (ValueError, TypeError):
        return JsonResponse({"success": False, "error": "Invalid date format. Use YYYY-MM-DD."}, status=400)

    # Get cached AI organize data
    cached = cache.get(cache_key)
    if not cached or cached.get("user_id") != request.user.id:
        return JsonResponse({
            "success": False,
            "error": "AI Organise session has expired. Please rerun AI Organise."
        }, status=404)

    # Check subscription limits
    try:
        subscription = business_profile.subscription
        can_add, message = subscription.can_add_transaction()
        if not can_add:
            return JsonResponse({
                "success": False,
                "error": message,
                "action": "upgrade_required",
                "upgrade_url": "/subscription/"
            }, status=400)
    except Subscription.DoesNotExist:
        return JsonResponse({
            "success": False,
            "error": "No active subscription found. Please subscribe to create transactions.",
            "action": "subscribe_required",
            "upgrade_url": "/subscription/"
        }, status=400)

    # Create the transaction without mutating the dataroom structure
    try:
        transaction = Transaction.objects.create(
            owner=request.user,
            startup=business_profile,
            transaction_type=transaction_type,
            custom_transaction_type=custom_transaction_type,
            currency=currency,
            target_size=target_size,
            target_closing_date=closing_date,
            status='ACTIVE',
            created_from_ai_organize=True  # Flag that this uses AI-suggested structure
        )

        # Update usage tracking
        try:
            subscription.update_usage('transaction_created')
        except Exception:
            pass

        # Get dataroom (for resolving documents), but do not modify it
        try:
            dataroom = business_profile.dataroom
        except Dataroom.DoesNotExist:
            dataroom = None

        if not dataroom:
            return JsonResponse({
                "success": False,
                "error": "No dataroom found for this business profile."
            }, status=400)

        # Load mapping data: prefer client-provided mappings, else use cached AI mappings
        client_mappings = body.get("mappings")
        ai_result = cached.get("result", {}) if cached else {}
        ai_mappings = ai_result.get("document_mappings", [])
        rename_suggestions = ai_result.get("rename_suggestions", [])

        # Build rename lookup by document_id or document_name
        rename_lookup = {}
        for suggestion in rename_suggestions:
            key = suggestion.get("document_id") or suggestion.get("current_name")
            if key:
                rename_lookup[key] = suggestion.get("suggested_name")

        mappings_source = client_mappings if isinstance(client_mappings, list) else ai_mappings

        # Normalize and filter mappings (include flag defaults to True)
        normalized_mappings = []
        for mapping in mappings_source:
            include = mapping.get("include", True)
            if include is False:
                continue
            normalized_mappings.append({
                "document_id": mapping.get("document_id"),
                "document_name": mapping.get("document_name"),
                "suggested_path": mapping.get("suggested_path", "") or "",
                "display_name": mapping.get("display_name") or mapping.get("suggested_name"),
                "version": mapping.get("version")
            })

        # Fetch documents in one go for quick lookups
        documents_qs = Document.objects.filter(
            dataroom=dataroom,
            archived=False
        ).select_related("latest_version", "parent")

        doc_by_id = {str(doc.id): doc for doc in documents_qs}
        doc_by_name = {}
        for doc in documents_qs:
            # Prefer first occurrence for a given name
            doc_by_name.setdefault(doc.document_name, doc)

        added_count = 0

        for mapping in normalized_mappings:
            document = None
            if mapping["document_id"]:
                document = doc_by_id.get(str(mapping["document_id"]))
            if not document and mapping["document_name"]:
                document = doc_by_name.get(mapping["document_name"])
            if not document:
                logger.warning("Skipping mapping; document not found: %s", mapping)
                continue

            suggested_path = normalize_virtual_path(mapping.get("suggested_path"))
            display_name = mapping.get("display_name") or rename_lookup.get(
                mapping.get("document_id") or mapping.get("document_name")
            )

            if TransactionDocument.objects.filter(
                transaction=transaction,
                document=document
            ).exists():
                continue

            version_number = get_document_latest_version_number(
                document,
                version_override=mapping.get("version")
            )

            TransactionDocument.objects.create(
                transaction=transaction,
                document=document,
                uploaded_by=request.user,
                version=version_number,
                is_latest=True,
                suggested_path=suggested_path,
                display_name=display_name
            )
            added_count += 1

        logger.info(
            "Created transaction %s from AI Organize with %s documents (soft-link only, dataroom unchanged)",
            transaction.id,
            added_count
        )

        return JsonResponse({
            "success": True,
            "message": f"Transaction created successfully with {added_count} documents.",
            "transaction_id": transaction.id,
            "documents_added": added_count
        })

    except Exception as e:
        logger.exception("Error creating transaction from AI Organize: %s", str(e))
        return JsonResponse({
            "success": False,
            "error": f"Failed to create transaction: {str(e)}"
        }, status=500)

