from enum import Enum

# Enum for Business stage
class BusinessStageEnum(Enum):
    SEED = 'seed'
    EARLY_STAGE = 'early_stage'
    GROWTH_STAGE = 'growth_stage'
    EXPANSION_STAGE = 'expansion_stage'

# Enum for User Profile Types
class UserProfileTypeEnum(Enum):
    INVESTOR = 'investor'
    STARTUP = 'startup'

# Enum for User Roles
class UserRoleEnum(Enum):
    SUPER_ADMIN = 'superAdmin'
    ADMIN = 'admin'
