import json
import logging
import uuid
from django.db import models
from django.core.cache import cache
from django.core.exceptions import ValidationError
from .base_model import BaseModel

logger = logging.getLogger(__name__)


class AIPromptConfig(BaseModel):
    """
    Store AI prompts for different features.
    Supports versioning, testing, and committing prompts.
    """
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class FeatureType(models.TextChoices):
        AI_ORGANIZE = 'ai_organize', 'AI Organize (Structure Suggestion)'
        AI_SUMMARY = 'ai_summary', 'AI Summary (Document Summary)'  # Legacy - use AI_METADATA
        AI_RENAME = 'ai_rename', 'AI Rename (Rename Suggestions)'  # Legacy - use AI_METADATA
        AI_METADATA = 'ai_metadata', 'AI Metadata (Summary, Language, Highlights, Folder, Rename)'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        TESTING = 'testing', 'Testing'
        COMMITTED = 'committed', 'Committed (Active)'
        ARCHIVED = 'archived', 'Archived'

    feature = models.CharField(
        max_length=50,
        choices=FeatureType.choices,
        verbose_name="AI Feature",
        help_text="Which AI feature this prompt is for"
    )

    name = models.CharField(
        max_length=255,
        verbose_name="Prompt Name",
        help_text="A descriptive name for this prompt version"
    )

    description = models.TextField(
        blank=True,
        verbose_name="Description",
        help_text="Notes about what this prompt does or changes made"
    )

    system_prompt = models.TextField(
        verbose_name="System Prompt",
        help_text="The system prompt that sets the AI's behavior/role"
    )

    user_prompt_template = models.TextField(
        verbose_name="User Prompt Template",
        help_text="The user prompt template. Use placeholders like {stage}, {funding_type}, {documents}, {template} etc."
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        verbose_name="Status",
        help_text="Current status of this prompt configuration"
    )

    version = models.PositiveIntegerField(
        default=1,
        verbose_name="Version",
        help_text="Version number of this prompt"
    )

    # Configuration options
    max_tokens = models.PositiveIntegerField(
        default=4000,  # Increased for complete JSON responses with all fields
        verbose_name="Max Tokens",
        help_text="Maximum tokens for AI response"
    )

    temperature = models.FloatField(
        default=0.2,
        verbose_name="Temperature",
        help_text="AI temperature (0.0-1.0). Lower = more deterministic"
    )

    # Template structure (only for AI Organize)
    template_structure = models.JSONField(
        null=True,
        blank=True,
        verbose_name="Folder Template Structure",
        help_text="JSON structure defining the folder hierarchy. Only used for AI Organize. Each leaf node should contain an empty array. Example: {\"Corporate Documents\": {\"Certificate\": []}}"
    )

    # Tracking
    committed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Committed At",
        help_text="When this prompt was committed as active"
    )

    committed_by = models.ForeignKey(
        'core.CustomUser',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='committed_prompts',
        verbose_name="Committed By"
    )

    # Test results tracking
    last_test_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Last Tested At"
    )

    last_test_result = models.TextField(
        blank=True,
        verbose_name="Last Test Result",
        help_text="JSON result of the last test run"
    )

    last_test_success = models.BooleanField(
        null=True,
        verbose_name="Last Test Successful"
    )

    class Meta:
        verbose_name = "AI Prompt Configuration"
        verbose_name_plural = "AI Prompt Configurations"
        db_table = 'ai_prompt_config'
        ordering = ['-updated_at']
        constraints = [
            # Only one committed prompt per feature
            models.UniqueConstraint(
                fields=['feature'],
                condition=models.Q(status='committed'),
                name='unique_committed_per_feature'
            )
        ]

    def __str__(self):
        return f"{self.get_feature_display()} - {self.name} (v{self.version})"

    def clean(self):
        super().clean()
        # Validate temperature range
        if self.temperature < 0 or self.temperature > 1:
            raise ValidationError({'temperature': 'Temperature must be between 0 and 1'})

    def save(self, *args, **kwargs):
        # Clear cache when saving
        cache.delete(f'ai_prompt:{self.feature}')
        super().save(*args, **kwargs)

    def commit(self, user):
        """Commit this prompt as the active one for its feature."""
        from django.utils import timezone

        # Archive any existing committed prompt for this feature
        AIPromptConfig.objects.filter(
            feature=self.feature,
            status=self.Status.COMMITTED
        ).exclude(pk=self.pk).update(status=self.Status.ARCHIVED)

        # Commit this prompt
        self.status = self.Status.COMMITTED
        self.committed_at = timezone.now()
        self.committed_by = user
        self.save()

        # Clear cache
        cache.delete(f'ai_prompt:{self.feature}')

        logger.info(
            "AI Prompt committed: feature=%s, name=%s, version=%s, by=%s",
            self.feature, self.name, self.version, user.email
        )

    def duplicate(self):
        """Create a copy of this prompt as a new draft."""
        # Get the highest version for this feature
        max_version = AIPromptConfig.objects.filter(
            feature=self.feature
        ).aggregate(models.Max('version'))['version__max'] or 0

        return AIPromptConfig.objects.create(
            feature=self.feature,
            name=f"{self.name} (Copy)",
            description=f"Duplicated from: {self.name}\n\n{self.description}",
            system_prompt=self.system_prompt,
            user_prompt_template=self.user_prompt_template,
            status=self.Status.DRAFT,
            version=max_version + 1,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            template_structure=self.template_structure,
        )

    @classmethod
    def get_active_prompt(cls, feature: str):
        """
        Get the active (committed) prompt for a feature.
        Uses caching for performance - prompts rarely change, so cache for 1 hour.
        Cache is automatically invalidated when a prompt is committed via save() method.
        """
        cache_key = f'ai_prompt:{feature}'
        prompt = cache.get(cache_key)

        if prompt is None:
            prompt = cls.objects.filter(
                feature=feature,
                status=cls.Status.COMMITTED
            ).first()

            if prompt:
                # Cache for 1 hour (3600 seconds) since prompts rarely change
                # Cache is cleared automatically when prompt is saved/committed
                cache.set(cache_key, prompt, 3600)
                logger.debug("Loaded and cached prompt config for feature: %s (v%d)", feature, prompt.version)
            else:
                logger.debug("No committed prompt found for feature: %s", feature)

        return prompt

    @classmethod
    def create_default_prompts(cls):
        """Create default prompt configurations for all features."""
        defaults = {
            cls.FeatureType.AI_ORGANIZE: {
                'name': 'Default AI Organize Prompt',
                'description': 'Default prompt for organizing documents in a VDR structure',
                'system_prompt': 'You are a junior investment banker assembling a virtual data room (VDR) for a {stage} stage company raising {funding_type}.',
                'user_prompt_template': '''You will be given:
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
{template}

Documents:
{documents}''',
                'max_tokens': 4000,  # Increased for complete JSON responses with all fields
                'temperature': 0.2,
                'template_structure': {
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
                },
            },
            cls.FeatureType.AI_SUMMARY: {
                'name': 'Default AI Summary Prompt',
                'description': 'Default prompt for generating document summaries',
                'system_prompt': 'You are an expert document analyst helping to summarize business documents for investors.',
                'user_prompt_template': '''Analyze the following document and provide:
1. A concise summary (2-3 sentences)
2. Key highlights (bullet points)
3. Suggested VDR folder path based on document type

Document Name: {document_name}
Document Content:
{document_content}

Return your response in the following format:
**Summary:**
[Your summary here]

**Key Highlights:**
- [Point 1]
- [Point 2]

**Suggested VDR Folder Path:**
[Folder > Subfolder > Category]''',
                'max_tokens': 2000,  # Increased for complete summary responses
                'temperature': 0.3,
            },
            cls.FeatureType.AI_RENAME: {
                'name': 'Default AI Rename Prompt',
                'description': 'Default prompt for suggesting document renames',
                'system_prompt': 'You are an expert in investor communications helping to name business documents clearly.',
                'user_prompt_template': '''Analyze the following document name and suggest a clearer, more investor-friendly name.

Current filename: {current_name}
Document summary: {summary}

Requirements:
- Keep the suggested name under 50 characters
- Make it descriptive and professional
- Include relevant dates or identifiers if appropriate
- Explain why the rename improves clarity

Return JSON:
{{
  "suggested_name": "...",
  "reason": "..."
}}''',
                'max_tokens': 2000,  # Increased for complete JSON responses with multiple rename suggestions
                'temperature': 0.2,
            },
            cls.FeatureType.AI_METADATA: {
                'name': 'Default AI Metadata Prompt',
                'description': 'Unified prompt for extracting document metadata: summary, language, highlights, suggested folder, and rename suggestion',
                'system_prompt': 'You are a financial analyst expert at analyzing business documents and extracting key information. Always respond with valid JSON.',
                'user_prompt_template': '''Analyze the following document and extract metadata for a virtual data room (VDR).

Document path: {document_path}
Document content:
{document_content}

Provide the following in JSON format:
1. summary: A 2-3 sentence summary capturing important information (what period/company it relates to)
2. language: The document language (e.g., English, Spanish, French)
3. highlights: Key highlights (noteworthy figures, entities, events, or unusual disclosures) - array of 3-5 strings
4. suggested_folder: The most appropriate VDR folder from this list: {vdr_folders}
5. rename_suggestion: If the current filename is unclear/generic, suggest a better name (max 50 chars) with reason

Respond in JSON format only:
{{
    "summary": "...",
    "language": "...",
    "highlights": ["...", "...", "..."],
    "suggested_folder": "...",
    "rename_suggestion": {{
        "suggested_name": "..." or null,
        "reason": "..." or null
    }}
}}''',
                'max_tokens': 2048,
                'temperature': 0.3,
                'template_structure': {
                    "vdr_folders": [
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
                        "Other"
                    ]
                },
            },
        }

        created = []
        updated = []
        
        # Token defaults by feature
        token_defaults = {
            cls.FeatureType.AI_ORGANIZE: 4000,
            cls.FeatureType.AI_SUMMARY: 2000,
            cls.FeatureType.AI_RENAME: 2000,
            cls.FeatureType.AI_METADATA: 2048,
        }
        
        for feature, config in defaults.items():
            # Check if committed prompt already exists
            existing_committed = cls.objects.filter(
                feature=feature,
                status=cls.Status.COMMITTED
            ).first()
            
            if existing_committed:
                # Update existing committed prompt if it has old token values
                expected_tokens = token_defaults.get(feature)
                if existing_committed.max_tokens != expected_tokens:
                    existing_committed.max_tokens = expected_tokens
                    existing_committed.save(update_fields=['max_tokens'])
                    updated.append(feature)
                    logger.info("Updated existing committed AI prompt for feature: %s (max_tokens: %d)", feature, expected_tokens)
                
                # Also update ALL other prompts for this feature (draft, testing, etc.)
                other_prompts = cls.objects.filter(
                    feature=feature
                ).exclude(pk=existing_committed.pk)
                updated_count = other_prompts.update(max_tokens=expected_tokens)
                if updated_count > 0:
                    logger.info("Updated %d other prompt(s) for feature: %s (max_tokens: %d)", updated_count, feature, expected_tokens)
                
                continue
            
            # Create new prompt with explicit UUID
            prompt = cls.objects.create(
                id=uuid.uuid4(),  # Explicitly generate UUID
                feature=feature,
                status=cls.Status.COMMITTED,
                version=1,
                **config
            )
            created.append(feature)
            logger.info("Created default AI prompt for feature: %s", feature)
            
            # Also update any existing non-committed prompts for this feature
            other_prompts = cls.objects.filter(feature=feature).exclude(pk=prompt.pk)
            expected_tokens = token_defaults.get(feature)
            updated_count = other_prompts.update(max_tokens=expected_tokens)
            if updated_count > 0:
                logger.info("Updated %d existing prompt(s) for feature: %s (max_tokens: %d)", updated_count, feature, expected_tokens)

        return created, updated

