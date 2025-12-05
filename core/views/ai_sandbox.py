"""
AI Prompt Sandbox - Admin views for testing and managing AI prompts.
"""
import json
import logging
import time
from datetime import timedelta

from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

import requests

from core.models import AIPromptConfig, BusinessProfile, Dataroom, Document
from core.services.ai_structure_service import collect_documents, heuristic_structure
from core.utils.dataroom_template_loader import load_template, TemplateNotFound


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


@staff_member_required
def ai_sandbox_home(request):
    """Main AI Sandbox dashboard showing all prompt configurations."""
    prompts = AIPromptConfig.objects.all().order_by('feature', '-status', '-updated_at')
    
    # Group by feature
    features = {}
    for prompt in prompts:
        feature_display = prompt.get_feature_display()
        if feature_display not in features:
            features[feature_display] = {
                'feature_key': prompt.feature,
                'prompts': [],
                'committed': None,
            }
        features[feature_display]['prompts'].append(prompt)
        if prompt.status == AIPromptConfig.Status.COMMITTED:
            features[feature_display]['committed'] = prompt
    
    # Get available organizations for testing
    organizations = BusinessProfile.objects.filter(
        user_profile_type='startup'
    ).select_related('dataroom').order_by('company_name')[:50]
    
    # Get admin context to ensure sidebar menu is rendered properly
    context = admin.site.each_context(request)
    context.update({
        'title': 'AI Prompt Sandbox',
        'features': features,
        'organizations': organizations,
        'feature_choices': AIPromptConfig.FeatureType.choices,
    })
    
    return render(request, 'admin/ai_sandbox/home.html', context)


@staff_member_required
def ai_sandbox_edit(request, prompt_id=None):
    """Create or edit an AI prompt configuration."""
    if prompt_id:
        prompt = get_object_or_404(AIPromptConfig, pk=prompt_id)
    else:
        prompt = None
    
    if request.method == 'POST':
        feature = request.POST.get('feature')
        name = request.POST.get('name')
        description = request.POST.get('description', '')
        system_prompt = request.POST.get('system_prompt')
        user_prompt_template = request.POST.get('user_prompt_template')
        max_tokens = int(request.POST.get('max_tokens', 2000))
        temperature = float(request.POST.get('temperature', 0.2))
        
        # Parse template_structure if provided (only for ai_organize)
        template_structure = None
        if feature == AIPromptConfig.FeatureType.AI_ORGANIZE:
            template_structure_str = request.POST.get('template_structure', '').strip()
            if template_structure_str:
                try:
                    template_structure = json.loads(template_structure_str)
                except json.JSONDecodeError:
                    messages.error(request, 'Invalid JSON in template structure. Please check the format.')
                    return redirect('ai_sandbox_edit', prompt_id=prompt_id) if prompt_id else redirect('ai_sandbox_edit')
        
        if prompt:
            # Update existing
            prompt.feature = feature
            prompt.name = name
            prompt.description = description
            prompt.system_prompt = system_prompt
            prompt.user_prompt_template = user_prompt_template
            prompt.max_tokens = max_tokens
            prompt.temperature = temperature
            if template_structure is not None:
                prompt.template_structure = template_structure
            prompt.save()
            messages.success(request, f'Prompt "{name}" updated successfully.')
        else:
            # Get next version number
            max_version = AIPromptConfig.objects.filter(
                feature=feature
            ).aggregate(max_v=models.Max('version'))['max_v'] or 0
            
            prompt = AIPromptConfig.objects.create(
                feature=feature,
                name=name,
                description=description,
                system_prompt=system_prompt,
                user_prompt_template=user_prompt_template,
                max_tokens=max_tokens,
                temperature=temperature,
                template_structure=template_structure if feature == AIPromptConfig.FeatureType.AI_ORGANIZE else None,
                version=max_version + 1,
                status=AIPromptConfig.Status.DRAFT,
            )
            messages.success(request, f'Prompt "{name}" created successfully.')
        
        return redirect('ai_sandbox_edit', prompt_id=prompt.pk)
    
    # Get sample data for placeholders
    sample_placeholders = _get_sample_placeholders()
    
    # Format template_structure as JSON string for display
    template_structure_json = None
    default_template_json = None
    
    # Always load default template to show as fallback
    try:
        default_template = load_template('default', 'default')
        default_template_json = json.dumps(default_template, indent=2)
    except Exception as e:
        logger.warning(f"Could not load default template: {e}")
        # Use hardcoded default from default.json structure
        default_template_json = json.dumps({
            "Corporate Documents": {
                "Certificate of Incorporation": [],
                "Memorandum and Articles of Association": [],
                "Board Resolutions": [],
                "Shareholders' Agreements": [],
                "Cap Table": []
            },
            "Financial Statements": {
                "Audited Accounts": [],
                "Management Accounts": [],
                "Budgets and Forecasts": [],
                "Tax Filings": []
            },
            "Legal Documents": {
                "Contracts": [],
                "Litigation": [],
                "Regulatory Filings": []
            },
            "Operational Data": {
                "Customer Data": [],
                "Supplier Information": [],
                "Asset Registers": []
            },
            "Business Overview & Presentations": {
                "Pitch Decks": [],
                "Business Plans": [],
                "Investor Presentations": []
            }
        }, indent=2)
    
    if prompt:
        # Check if template_structure exists (field might not exist if migration not run)
        if hasattr(prompt, 'template_structure') and prompt.template_structure:
            template_structure_json = json.dumps(prompt.template_structure, indent=2)
        else:
            # Use default template if field doesn't exist or is empty
            template_structure_json = default_template_json
    
    # Get admin context to ensure sidebar menu is rendered properly
    context = admin.site.each_context(request)
    context.update({
        'title': 'Edit AI Prompt' if prompt else 'Create AI Prompt',
        'prompt': prompt,
        'feature_choices': AIPromptConfig.FeatureType.choices,
        'status_choices': AIPromptConfig.Status.choices,
        'sample_placeholders': json.dumps(sample_placeholders, indent=2),
        'template_structure_json': template_structure_json or default_template_json,
        'default_template_json': default_template_json,
    })
    
    return render(request, 'admin/ai_sandbox/edit.html', context)


@staff_member_required
@require_POST
def ai_sandbox_test(request, prompt_id):
    """
    Test an AI prompt against real data.
    Returns the AI response for review.
    """
    prompt = get_object_or_404(AIPromptConfig, pk=prompt_id)
    
    try:
        body = json.loads(request.body or '{}')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    organization_id = body.get('organization_id')
    stage = body.get('stage', 'seed')
    funding_type = body.get('funding_type', 'EQUITY')
    document_id = body.get('document_id')  # For AI Summary feature
    
    # Optional: Use custom prompts from request for live editing
    custom_system_prompt = body.get('custom_system_prompt')
    custom_user_prompt = body.get('custom_user_prompt')
    custom_template_structure = body.get('custom_template_structure')  # For AI Organize
    
    if not organization_id:
        return JsonResponse({'error': 'organization_id is required'}, status=400)
    
    try:
        business_profile = BusinessProfile.objects.get(id=organization_id)
    except BusinessProfile.DoesNotExist:
        return JsonResponse({'error': 'Organization not found'}, status=404)
    
    try:
        dataroom = business_profile.dataroom
    except Dataroom.DoesNotExist:
        return JsonResponse({'error': 'Organization has no dataroom'}, status=404)
    
    # Feature-specific handling
    if prompt.feature == 'ai_summary':
        # For AI Summary: require document_id and process only that document
        if not document_id:
            return JsonResponse({'error': 'document_id is required for AI Summary feature'}, status=400)
        
        try:
            from core.models.document import Document
            document = Document.objects.get(id=document_id, dataroom=dataroom, is_folder=False, archived=False)
        except Document.DoesNotExist:
            return JsonResponse({'error': 'Document not found'}, status=404)
        
        # Get document content for summary
        from core.utils.document_text_extractor import extract_text_from_version
        
        document_content = ''
        if document.latest_version:
            try:
                document_content = extract_text_from_version(document.latest_version)
                # Limit content size to avoid token limits
                document_content = document_content[:5000] if len(document_content) > 5000 else document_content
            except Exception as e:
                logger.warning(f"Failed to extract text from document {document.id}: {e}")
                document_content = ''
        
        # Build prompts for summary
        system_prompt = custom_system_prompt or prompt.system_prompt
        user_prompt_template = custom_user_prompt or prompt.user_prompt_template
        
        # Format system prompt - may not have placeholders
        try:
            system_prompt_formatted = system_prompt.format(
                stage=stage,
                funding_type=funding_type,
            )
        except KeyError:
            # If no placeholders, use as-is
            system_prompt_formatted = system_prompt
        
        user_prompt_formatted = user_prompt_template.format(
            document_name=document.document_name,
            document_content=document_content,
        )
        
        # No template needed for summary
        template = None
        
    elif prompt.feature == 'ai_rename':
        # For AI Rename: process all documents but focus on rename suggestions
        documents = collect_documents(
            dataroom,
            tenant_id=str(business_profile.id),
            dataroom_id=str(dataroom.id)
        )
        
        if not documents:
            return JsonResponse({
                'error': 'No documents found in dataroom',
                'hint': 'Please select an organization with documents in their dataroom.'
            }, status=400)
        
        # Build prompts
        system_prompt = custom_system_prompt or prompt.system_prompt
        user_prompt_template = custom_user_prompt or prompt.user_prompt_template
        
        # Format system prompt - may not have placeholders
        try:
            system_prompt_formatted = system_prompt.format(
                stage=stage,
                funding_type=funding_type,
            )
        except KeyError:
            system_prompt_formatted = system_prompt
        
        # For AI Rename, create a list of documents with their current names and summaries
        # Build documents list for the prompt
        documents_list_text = []
        for doc in documents[:20]:  # Limit to 20 documents to avoid token limits
            summary = doc.get('summary') or 'No summary available'
            current_name = doc.get('name', '')
            documents_list_text.append(
                f"Current filename: {current_name}\n"
                f"Document summary: {summary}"
            )
        
        # Check if template uses placeholders - if so, we need to handle them carefully
        has_current_name = '{current_name}' in user_prompt_template
        has_summary = '{summary}' in user_prompt_template
        
        if has_current_name or has_summary:
            # Template expects placeholders, but we have multiple documents
            # Create a prompt that lists all documents and asks for rename suggestions
            # Extract the base instructions from template
            base_instructions = user_prompt_template
            # Remove placeholder references for the combined format
            if has_current_name:
                base_instructions = base_instructions.replace('{current_name}', 'the document filename below')
            if has_summary:
                base_instructions = base_instructions.replace('{summary}', 'the document summary below')
            
            # Join documents list with newlines
            documents_text_joined = "\n".join([f"Document {i+1}:\n{text}" for i, text in enumerate(documents_list_text)])
            
            user_prompt_formatted = f"""{base_instructions}

Please analyze ALL of the following documents and suggest clearer names for each:

{documents_text_joined}

For each document, provide a rename suggestion with:
- Suggested name (under 50 characters)
- Reason for the rename

Return JSON with rename_suggestions array:
{{
  "rename_suggestions": [
    {{
      "current_name": "...",
      "suggested_name": "...",
      "reason": "..."
    }}
  ]
}}"""
        else:
            # Template doesn't use placeholders, append documents list
            user_prompt_formatted = user_prompt_template + "\n\nDocuments to analyze:\n\n" + "\n\n---\n\n".join(documents_list_text)
        
    else:
        # For AI Organize: use current full logic
        documents = collect_documents(
            dataroom,
            tenant_id=str(business_profile.id),
            dataroom_id=str(dataroom.id)
        )
        
        if not documents:
            return JsonResponse({
                'error': 'No documents found in dataroom',
                'hint': 'Please select an organization with documents in their dataroom.'
            }, status=400)
        
        # Load template from custom_template_structure (live edit), prompt config, or fallback
        template = None
        if custom_template_structure:
            # Use custom template from live edit
            try:
                template = json.loads(custom_template_structure)
            except json.JSONDecodeError:
                return JsonResponse({
                    'error': 'Invalid JSON in custom template structure. Please check the format.'
                }, status=400)
        else:
            # Use template from prompt config (same for all companies/types)
            template = prompt.template_structure if hasattr(prompt, 'template_structure') and prompt.template_structure else None
            if not template:
                # Fallback to default template file
                try:
                    template = load_template(stage, funding_type)
                except TemplateNotFound:
                    return JsonResponse({
                        'error': 'No template structure found. Please add a template structure in the AI Prompt Sandbox editor for the AI Organize prompt, or ensure the default template file exists.'
                    }, status=404)
        
        # Build the prompts
        system_prompt = custom_system_prompt or prompt.system_prompt
        user_prompt_template = custom_user_prompt or prompt.user_prompt_template
        
        # Format placeholders
        system_prompt_formatted = system_prompt.format(
            stage=stage,
            funding_type=funding_type,
        )
        
        # Build documents text for prompt
        document_lines = []
        for doc in documents:
            summary = doc.get('summary') or ''
            document_lines.append(
                f"* document_id: {doc['id']}\n"
                f"* document_name: {doc['name']}\n"
                f"* summary: {summary}"
            )
        documents_text = "\n\n".join(document_lines)
        
        user_prompt_formatted = user_prompt_template.format(
            stage=stage,
            funding_type=funding_type,
            template=json.dumps(template, indent=2),
            documents=documents_text,
        )
    
    # Call the RAG API
    rag_url = getattr(settings, 'RAG_SEARCH_API_URL', None)
    
    # Build result dictionary - only include variables that exist
    result = {
        'prompt': str(prompt.id),
        'prompt_name': prompt.name,
        'organization': business_profile.company_name,
        'system_prompt_formatted': system_prompt_formatted,
        'user_prompt_formatted': user_prompt_formatted,
        'user_prompt_length': len(user_prompt_formatted),
    }
    
    # Add feature-specific fields
    if prompt.feature == 'ai_summary':
        result['document_id'] = document_id
        if 'document' in locals():
            result['document_name'] = document.document_name
    elif prompt.feature == 'ai_rename':
        if 'documents' in locals():
            result['document_count'] = len(documents)
    else:  # ai_organize
        if 'documents' in locals():
            result['document_count'] = len(documents)
        if 'stage' in locals():
            result['stage'] = stage
        if 'funding_type' in locals():
            result['funding_type'] = funding_type
    
    if not rag_url:
        # Fall back to heuristic (only works for ai_organize)
        if prompt.feature == 'ai_organize' and 'documents' in locals() and 'template' in locals():
            logger.warning("RAG_SEARCH_API_URL not configured, using heuristic fallback")
            heuristic_result = heuristic_structure(documents, template)
            result['response'] = heuristic_result
            result['source'] = 'heuristic'
            result['warning'] = 'RAG API not configured. Using heuristic fallback.'
        else:
            result['error'] = 'RAG API not configured and no heuristic fallback available for this feature.'
            result['success'] = False
            return JsonResponse(result)
    else:
        # Call the API
        # Truncate query to avoid AWS Bedrock 20000 character limit
        truncated_query = _truncate_rag_query(user_prompt_formatted)
        request_body = {
            'q': truncated_query,
            'dataroom_id': f'dataroom-{dataroom.id}',
            'system_prompt': system_prompt_formatted,
            'max_tokens': prompt.max_tokens,
            'temperature': prompt.temperature,
        }
        
        start_time = time.perf_counter()
        response = None
        error_message = ""
        try:
            # Use exact same API call as original AI Organize
            # Reduced timeout to 30s to prevent server hang-ups
            response = requests.post(
                rag_url,
                json=request_body,
                headers={'Content-Type': 'application/json'},
                timeout=30
            )
            response.raise_for_status()  # Match original error handling
            duration_ms = (time.perf_counter() - start_time) * 1000
            
            result['duration_ms'] = round(duration_ms, 2)
            result['status_code'] = response.status_code
            
            data = response.json()
            content = data.get('response', data)
            
            # For ai_summary, response is markdown/text, not JSON - return as-is
            if prompt.feature == 'ai_summary':
                result['response'] = content if isinstance(content, str) else str(content)
                result['source'] = 'rag'
                result['success'] = True
            else:
                # For ai_organize and ai_rename, parse as JSON
                from core.services.ai_structure_service import _parse_model_response
                
                parsed = _parse_model_response(content)
                
                if parsed:
                    parsed.setdefault('source', 'rag')
                    # Use fallback if rename_suggestions is missing OR empty (for AI_ORGANIZE only)
                    if prompt.feature == 'ai_organize' and not parsed.get('rename_suggestions'):
                        from core.services.ai_structure_service import _fallback_rename_suggestions
                        if 'documents' in locals():
                            parsed['rename_suggestions'] = _fallback_rename_suggestions(documents)
                    result['response'] = parsed
                    result['source'] = 'rag'
                    result['success'] = True
                else:
                    # If parsing failed, log and return the raw content
                    logger.warning("Unable to parse AI response; showing raw content. Response: %s", 
                                  str(content)[:500] if isinstance(content, str) else str(content))
                    result['response'] = content if isinstance(content, (dict, str)) else str(content)
                    result['warning'] = 'Unable to parse AI response as JSON. Showing raw response.'
                    result['success'] = True
                
        except requests.Timeout as exc:
            error_message = "Request timeout"
            result['error'] = 'API request timed out after 30 seconds'
            result['success'] = False
            logger.error("RAG search timeout: %s", exc)
        except requests.ConnectionError as exc:
            error_message = f"Connection error: {exc}"
            result['error'] = 'Failed to connect to RAG API. The service may be unavailable.'
            result['success'] = False
            logger.error("RAG search connection error: %s", exc)
        except requests.HTTPError as exc:
            error_message = f"HTTPError: {exc}"
            result['error'] = f'API returned {response.status_code if response else "unknown"}: {exc}'
            result['response_text'] = getattr(exc.response, 'text', '')[:1000] if hasattr(exc, 'response') else ''
            result['success'] = False
            logger.error("RAG search HTTP error: %s -> %s", exc, getattr(exc.response, "text", "") if hasattr(exc, 'response') else "")
        except requests.RequestException as exc:
            error_message = f"Request exception: {exc}"
            result['error'] = f'Network error: {str(exc)}'
            result['success'] = False
            logger.error("RAG search request exception: %s", exc)
        except Exception as exc:
            error_message = str(exc)
            result['error'] = f'Unexpected error: {str(exc)}'
            result['success'] = False
            logger.exception("Unexpected error calling RAG search API: %s", exc)
        finally:
            # Ensure response is properly closed to prevent connection leaks
            if response is not None:
                try:
                    response.close()
                except Exception:
                    pass
    
    # Update prompt with test results
    prompt.last_test_at = timezone.now()
    prompt.last_test_result = json.dumps(result, default=str)
    prompt.last_test_success = result.get('success', False)
    prompt.save(update_fields=['last_test_at', 'last_test_result', 'last_test_success'])
    
    return JsonResponse(result)


@staff_member_required
@require_POST
def ai_sandbox_commit(request, prompt_id):
    """Commit a prompt as the active one for its feature."""
    prompt = get_object_or_404(AIPromptConfig, pk=prompt_id)
    
    # Commit the prompt
    prompt.commit(request.user)
    
    return JsonResponse({
        'success': True,
        'message': f'Prompt "{prompt.name}" is now active for {prompt.get_feature_display()}',
        'committed_at': prompt.committed_at.isoformat(),
    })


@staff_member_required
@require_POST
def ai_sandbox_duplicate(request, prompt_id):
    """Duplicate a prompt for editing."""
    prompt = get_object_or_404(AIPromptConfig, pk=prompt_id)
    
    new_prompt = prompt.duplicate()
    
    return JsonResponse({
        'success': True,
        'message': f'Created copy: {new_prompt.name}',
        'new_prompt_id': str(new_prompt.id),
        'redirect_url': f'/admin/ai-sandbox/edit/{new_prompt.id}/',
    })


@staff_member_required
@require_POST
def ai_sandbox_delete(request, prompt_id):
    """Delete a draft prompt."""
    prompt = get_object_or_404(AIPromptConfig, pk=prompt_id)
    
    if prompt.status == AIPromptConfig.Status.COMMITTED:
        return JsonResponse({
            'error': 'Cannot delete a committed prompt. Archive it first or commit a different version.'
        }, status=400)
    
    prompt_name = prompt.name
    prompt.delete()
    
    return JsonResponse({
        'success': True,
        'message': f'Prompt "{prompt_name}" deleted.'
    })


@staff_member_required
def ai_sandbox_test_page(request, prompt_id):
    """Dedicated test page for a prompt."""
    prompt = get_object_or_404(AIPromptConfig, pk=prompt_id)
    
    # Get organizations with datarooms that have documents
    organizations = BusinessProfile.objects.filter(
        user_profile_type='startup',
        dataroom__isnull=False,
    ).select_related('dataroom').order_by('company_name')
    
    # Filter to those with documents
    org_with_docs = []
    for org in organizations:
        doc_count = Document.objects.filter(
            dataroom=org.dataroom,
            archived=False,
            is_folder=False
        ).count()
        if doc_count > 0:
            org_with_docs.append({
                'id': str(org.id),
                'name': org.company_name,
                'stage': org.business_segment,
                'doc_count': doc_count,
            })
    
    # Stage and funding options
    from core.models.business_profile import BusinessProfile as BP
    from core.models.transaction.transaction import Transaction
    
    stage_choices = [
        {'value': s.value, 'label': s.label}
        for s in BP.BusinessStage
    ]
    
    funding_choices = Transaction.TRANSACTION_TYPE_CHOICES
    
    # Get template_structure JSON for live editing (only for AI Organize)
    template_structure_json = None
    if prompt.feature == AIPromptConfig.FeatureType.AI_ORGANIZE:
        if hasattr(prompt, 'template_structure') and prompt.template_structure:
            template_structure_json = json.dumps(prompt.template_structure, indent=2)
        else:
            # Fallback to default template
            try:
                default_template = load_template('default', 'default')
                template_structure_json = json.dumps(default_template, indent=2)
            except Exception:
                template_structure_json = json.dumps({
                    "Corporate Documents": {
                        "Certificate of Incorporation": [],
                        "Memorandum and Articles of Association": [],
                        "Board Resolutions": [],
                        "Shareholders' Agreements": [],
                        "Cap Table": []
                    },
                    "Financial Statements": {
                        "Audited Accounts": [],
                        "Management Accounts": [],
                        "Budgets and Forecasts": [],
                        "Tax Filings": []
                    },
                    "Legal Documents": {
                        "Contracts": [],
                        "Litigation": [],
                        "Regulatory Filings": []
                    },
                    "Operational Data": {
                        "Customer Data": [],
                        "Supplier Information": [],
                        "Asset Registers": []
                    },
                    "Business Overview & Presentations": {
                        "Pitch Decks": [],
                        "Business Plans": [],
                        "Investor Presentations": []
                    }
                }, indent=2)
    
    # Get admin context to ensure sidebar menu is rendered properly
    context = admin.site.each_context(request)
    context.update({
        'title': f'Test: {prompt.name}',
        'prompt': prompt,
        'organizations': json.dumps(org_with_docs),
        'stage_choices': stage_choices,
        'funding_choices': funding_choices,
        'feature_type': prompt.feature,  # Pass feature type to template
        'template_structure_json': template_structure_json,  # For live editing
    })
    
    return render(request, 'admin/ai_sandbox/test.html', context)


@staff_member_required
@require_GET
def ai_sandbox_get_documents(request):
    """Get documents for a dataroom (for AI Summary file selection)."""
    organization_id = request.GET.get('organization_id')
    
    if not organization_id:
        return JsonResponse({'error': 'organization_id is required'}, status=400)
    
    try:
        business_profile = BusinessProfile.objects.get(id=organization_id)
    except BusinessProfile.DoesNotExist:
        return JsonResponse({'error': 'Organization not found'}, status=404)
    
    try:
        dataroom = business_profile.dataroom
    except Dataroom.DoesNotExist:
        return JsonResponse({'error': 'Organization has no dataroom'}, status=404)
    
    # Get all non-folder, non-archived documents
    documents = Document.objects.filter(
        dataroom=dataroom,
        is_folder=False,
        archived=False
    ).order_by('document_name').values('id', 'document_name')
    
    return JsonResponse({
        'documents': list(documents)
    })


@staff_member_required
@require_POST
def ai_sandbox_create_defaults(request):
    """Create default prompt configurations."""
    created, updated = AIPromptConfig.create_default_prompts()
    
    msg_parts = []
    if created:
        msg_parts.append(f'Created default prompts for: {", ".join(created)}')
    if updated:
        msg_parts.append(f'Updated token values for: {", ".join(updated)}')
    
    if msg_parts:
        messages.success(request, ' '.join(msg_parts))
    else:
        messages.info(request, 'All default prompts already exist and are up to date.')
    
    return redirect('ai_sandbox_home')


def _get_sample_placeholders():
    """
    Get sample placeholder values for the prompt editor UI.
    
    This is ONLY used for display purposes in the prompt editor to show
    what placeholders look like. It's NOT used in actual API calls.
    
    The template structure here should match the actual template files
    in core/data/vdr_templates/ to give accurate examples.
    """
    return {
        'stage': 'seed',
        'funding_type': 'EQUITY',
        'template': {
            'Corporate Documents': {
                'Certificate of Incorporation': [],
                'Memorandum and Articles of Association': [],
                'Board Resolutions': [],
                'Shareholders\' Agreements': [],
                'Cap Table': [],
            },
            'Financial Statements': {
                'Audited Accounts': [],
                'Management Accounts': [],
                'Budgets and Forecasts': [],
                'Tax Filings': [],
            },
            'Legal Documents': {
                'Contracts': [],
                'Litigation': [],
                'Regulatory Filings': [],
            },
            'Operational Data': {
                'Customer Data': [],
                'Supplier Information': [],
                'Asset Registers': [],
            },
            'Business Overview & Presentations': {
                'Pitch Decks': [],
                'Business Plans': [],
                'Investor Presentations': [],
            },
        },
        'documents': '''* document_id: abc-123
* document_name: Company Pitch Deck.pdf
* summary: A pitch deck outlining the company's vision...

* document_id: def-456
* document_name: Financial_Model_2024.xlsx
* summary: Financial projections for 2024-2027...''',
        'document_name': 'example_document.pdf',
        'document_content': 'This is sample document content...',
        'current_name': 'doc1_final_v2.pdf',
        'summary': 'A legal agreement between...',
    }


# Import models at module level for admin view
from django.db import models

