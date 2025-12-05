from .base_model import BaseModel
from .business_profile import BusinessProfile
from .countries import Countries
from .custom_user import CustomUser
from .document import Document
from .document_access import DocumentAccess
from .document_version import DocumentVersion
from .document_artifact import DocumentArtifact
from .document_version_request import DocumentVersionRequest
from .dataroom import Dataroom
from .favorite import Favorite
from .invoice import Invoice
from .kyc_aml import KYC_AML
from .otp_code import OTPCode
from .sharelink import Sharelink
from .shareholders import Shareholders
from .user_business_profile import UserBusinessProfile
from .company_invitation import CompanyInvitation
from .global_settings import GlobalSettings
from .ai_prompt_config import AIPromptConfig
from .subscription import SubscriptionPlan, Subscription, UsageLog, UNLIMITED
from .transaction.transaction import Transaction
from .transaction.investor_commitment import InvestorCommitment
from .transaction.transaction_document import TransactionDocument
from .transaction.transaction_access import TransactionAccess
from .transaction.transaction_investor_document_permission import TransactionInvestorDocumentPermission
from auditlog.registry import auditlog
from .request_log import RequestLog

# Register models for audit logging
auditlog.register(CustomUser)
auditlog.register(BusinessProfile)
auditlog.register(Document)
auditlog.register(DocumentVersion)
auditlog.register(DocumentVersionRequest)
auditlog.register(DocumentAccess)
auditlog.register(KYC_AML)
auditlog.register(Shareholders)
auditlog.register(Invoice)
auditlog.register(CompanyInvitation)
auditlog.register(TransactionDocument)
# auditlog.register(TransactionAccess)

# Register additional models for audit logging
auditlog.register(Countries)
auditlog.register(Dataroom)
auditlog.register(Favorite)
auditlog.register(Sharelink)
auditlog.register(UserBusinessProfile)
auditlog.register(GlobalSettings)
auditlog.register(AIPromptConfig)
auditlog.register(Transaction)
auditlog.register(InvestorCommitment)
auditlog.register(SubscriptionPlan)
auditlog.register(Subscription)
auditlog.register(UsageLog)
# auditlog.register(TransactionInvestorDocumentPermission)

__all__ = [
    'BaseModel',
    'BusinessProfile',
    'Countries',
    'CustomUser',
    'Dataroom',
    'Document',
    'DocumentAccess',
    'DocumentVersion',
    'DocumentArtifact',
    'DocumentVersionRequest',
    'Favorite',
    'Invoice',
    'KYC_AML',
    'OTPCode',
    'Sharelink',
    'Shareholders',
    'UserBusinessProfile',
    'CompanyInvitation',
    'Transaction',
    'InvestorCommitment',
    'TransactionDocument',
    # 'TransactionAccess',
    # 'TransactionInvestorDocumentPermission',
    'RequestLog',
    'AIPromptConfig',
    'DataroomTemplate',
]