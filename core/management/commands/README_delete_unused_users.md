# Delete Unused Users Management Command

This Django management command helps you identify and delete users who don't have any business profiles attached to them.

## Purpose

The script is designed for cleaning up the database by removing unused user accounts. It:

1. Lists all regular users (non-staff, non-superuser) without any business profile connections
2. Shows detailed information about each user
3. Allows you to delete them one by one with confirmation

## Usage in Production

To run this command in production:

```bash
python manage.py delete_unused_users
```

## How It Works

The script uses Django's annotation and filtering capabilities to accurately identify users without business profiles:

1. It annotates each user with counts of their business relationships:
   - `business_profile_count`: Number of UserBusinessProfile relationships
   - `owned_profile_count`: Number of owned BusinessProfiles

2. It then filters users where:
   - `business_profile_count = 0` (No UserBusinessProfile relationships)
   - `owned_profile_count = 0` (Not an owner of any BusinessProfile)
   - `is_staff = False` (Not staff)
   - `is_superuser = False` (Not superuser)

## Features

- Lists eligible users with detailed information including:
  - Email and user ID
  - Full name and username
  - Account creation date and days since creation
  - Last login date
  - Onboarding completion status
  - NDA signing status
- Allows skipping individual users
- Provides option to quit the deletion process at any point
- Shows a summary of deleted and remaining users at the end

## Safety Features

- Automatically excludes staff and superusers
- Requires explicit confirmation before starting deletion
- Shows error messages if deletion fails for any reason
- Allows quitting the process at any point

## Example Output

```
Found 5 users without business profiles (excluding staff and superusers):
================================================================================
1. user1@example.com (ID: 123)
   Name: John Doe
   Username: user1
   Created: 2023-01-15 (180 days ago)
   Last login: 2023-01-16 12:30
   Onboarding completed: No
   NDA signed: No

2. user2@example.com (ID: 456)
   Name: Jane Smith
   Username: user2
   Created: 2022-12-01 (225 days ago)
   Last login: Never
   Onboarding completed: No
   NDA signed: Yes

...
================================================================================
Do you want to proceed with deletion? (yes/no): yes
Delete user: user1@example.com? (yes/no/quit): yes
Deleted user: user1@example.com (Username: user1)
Delete user: user2@example.com? (yes/no/quit): no
Skipped user: user2@example.com
...
Operation completed. 3 users deleted, 2 users remaining without business profiles. 