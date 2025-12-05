"""
Jazzmin settings for the Waafir admin interface.
"""

# Jazzmin settings
JAZZMIN_SETTINGS = {
    # title of the window (Will default to current_admin_site.site_title if absent or None)
    "site_title": "Waafir Admin",
    # Title on the login screen (19 chars max) (defaults to current_admin_site.site_header if absent or None)
    "site_header": "Waafir Admin",
    # Title on the brand (19 chars max) (defaults to current_admin_site.site_header if absent or None)
    "site_brand": " ",
    # Logo to use for your site, must be present in static files, used for brand on top left
    "site_logo": 'assets/images/waafir-logo.png',
    # Logo to use for your site, must be present in static files, used for login form logo (defaults to site_logo)
    "login_logo": None,
    # Logo to use for login form in dark theme (defaults to login_logo)
    "login_logo_dark": None,
    # CSS classes that are applied to the logo above
    "site_logo_classes": "",
    # Relative path to a favicon for your site, will default to site_logo if absent (ideally 32x32 px)
    "site_icon": None,
    # Welcome text on the login screen
    "welcome_sign": "Welcome to Waafir Admin",
    # Copyright on the footer
    "copyright": "Waafir.io",
    # List of model admins to search from the search bar, search bar omitted if excluded
    # If you want to use a single search field you don't need to use a list, you can use a simple string 
    "search_model": ["core.CustomUser"],
    # Field name on user model that contains avatar ImageField/URLField/Charfield or a callable that receives the user
    "user_avatar": "profile_picture",
    ############
    # Top Menu #
    ############
    # Links to put along the top menu
    "topmenu_links": [
        {"name": "AI Sandbox", "url": "/admin/ai-sandbox/", "permissions": ["is_superuser"]},
    ],
    #############
    # User Menu #
    #############
    # Additional links to include in the user menu on the top right ("app" url type is not allowed)
    "usermenu_links": [],
    # Custom links to add to the side menu
    "custom_links": {
        "core": [
            {
                "name": "AI Prompt Sandbox",
                "url": "/admin/ai-sandbox/",
                "icon": "fas fa-flask",
                "permissions": ["is_superuser"],
            }
        ]
    },
    #############
    # Side Menu #
    #############
    # Whether to display the side menu
    "show_sidebar": True,
    # Whether to aut expand the menu
    "navigation_expanded": True,
    # Hide these apps when generating side menu e.g (auth)
    "hide_apps": [],
    # Hide these models when generating side menu (e.g auth.user)
    "hide_models": [
        "auth.group", 
        "audit.logentrymaskedemail",
        "social_django.usersocialauth",  # Hide Associations
        "social_django.nonce",          # Hide Nonces
        "social_django.association",         # Hide Partial (if exists)
    ],
   # List of apps (and optionally models) to base side menu ordering off of
    "order_with_respect_to": ["core", "auditlog"],

    # List of models to base side menu ordering within the core app
    "order_with_respect_to": ["core", "core.BusinessProfile", "core.CustomUser", "core.Dataroom", "core.GlobalSettings", "auditlog"],
    
    # Icons should be a font awesome class
    "icons": {
        "core.CustomUser": "fas fa-user-tie",
        "core.BusinessProfile": "fas fa-building",
        "core.UserBusinessProfile": "fas fa-user-plus",
        "core.GlobalSettings": "fas fa-cog",
        "core.AIPromptConfig": "fas fa-flask",
        "core.Dataroom": "fas fa-folder",
        "auditlog.LogEntry": "fas fa-history",
    },
    # Icons that are used when one is not manually specified
    "default_icon_parents": "fas fa-chevron-circle-right",
    "default_icon_children": "fas fa-circle",
    #################
    # Related Modal #
    #################
    # Use modals instead of popups
    "related_modal_active": True,
    #############
    # UI Tweaks #
    #############
    # Relative paths to custom CSS/JS scripts (must be present in static files)
    "custom_css": "assets/css/admin-custom.css",
    "custom_js": "js/admin/custom_admin.js",
    # Whether to show the UI customizer on the sidebar
    "show_ui_builder": False,
    ###############
    # Change view #
    ###############
    # Render out the change view as a single form, or in tabs, current options are
    # - single
    # - horizontal_tabs (default)
    # - vertical_tabs
    # - collapsible
    # - carousel
    "changeform_format": "horizontal_tabs",
    # override change forms on a per modeladmin basis
    "changeform_format_overrides": {
        "auth.user": "collapsible",
    },
    # Custom verbose names
    "verbose_app_names": {
        "core": "Organization Management",
    },
    "verbose_model_names": {
        "businessprofile": "Organizations",
        "userbusinessprofile": "Organization Users",
        "customuser": "Users",
    },
    
    # Button classes
    "button_classes": {
        "primary": "btn-outline-primary",
        "secondary": "btn-outline-secondary",
        "info": "btn-outline-info",
        "warning": "btn-outline-warning",
        "danger": "btn-outline-danger",
        "success": "btn-outline-success"
    },
}

# Update UI tweaks to use our color scheme
JAZZMIN_UI_TWEAKS = {
    "navbar_small_text": False,
    "footer_small_text": False,
    "body_small_text": False,
    "brand_small_text": False,
    "brand_colour": False,
    "accent": "accent-primary",
    "navbar": "navbar-dark",
    "no_navbar_border": False,
    "navbar_fixed": False,
    "layout_boxed": False,
    "footer_fixed": False,
    "sidebar_fixed": False,
    "sidebar": "sidebar-dark-primary",
    "sidebar_nav_small_text": False,
    "sidebar_disable_expand": False,
    "sidebar_nav_child_indent": False,
    "sidebar_nav_compact_style": False,
    "sidebar_nav_legacy_style": False,
    "sidebar_nav_flat_style": False,
    "theme": "default",  # Using a clean theme as base
    "dark_mode_theme": None,
    "button_classes": {
        "primary": "btn-primary",
        "secondary": "btn-secondary",
        "info": "btn-info",
        "warning": "btn-warning",
        "danger": "btn-danger",
        "success": "btn-success"
    },
    "actions_sticky_top": True
} 