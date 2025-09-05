class ErrorMessages:
    # Authentication related messages
    LOGIN_FAILED = "An error occurred during login. Please try again."
    INVALID_CREDENTIALS = "Invalid username or password."
    CREDENTIALS_REQUIRED = "Both username and password are required."
    LOGOUT_ERROR = "An error occurred during logout."
    
    # Registration related messages
    REGISTRATION_FAILED = "An unexpected error occurred during registration. Please try again."
    ALL_FIELDS_REQUIRED = "All fields are required."
    PASSWORDS_MISMATCH = "Passwords do not match."
    USERNAME_EXISTS = "Username already exists."
    EMAIL_EXISTS = "Email already exists."
    INTEGRITY_ERROR = "An error occurred while creating your account. Please try a different username or email."
    
    # Middleware related messages
    AUTHENTICATION_REQUIRED = "Please log in to access this page."
    TWO_FACTOR_REQUIRED = "Two-factor authentication is required."
    ONBOARDING_REQUIRED = "Please complete the onboarding process."

class SuccessMessages:
    LOGOUT_SUCCESS = "You have been successfully logged out."
    LOGIN_SUCCESS = "Successfully logged in."
    REGISTRATION_SUCCESS = "Account created successfully." 