class ThemeColors:
    # Brand Colors
    PRIMARY = '#012B28'
    PRIMARY_LIGHT = '#023d39'
    PRIMARY_DARK = '#001a18'
    ACCENT = '#EBB42C'
    ACCENT_LIGHT = '#f0c251'
    ACCENT_DARK = '#d6a01b'
    
    # Neutral Colors
    GRAY_TEXT = '#4c5258'
    GRAY_LIGHT = '#6c757d'
    GRAY_LIGHTER = '#f8f9fa'
    WHITE = '#ffffff'
    BORDER = '#e4e4e4'
    BACKGROUND = '#f7f7ff'

def get_theme_context():
    """
    Returns a standardized theme context dictionary for use in templates
    """
    return {
        'theme': {
            'colors': {
                # Brand Colors
                'primary': ThemeColors.PRIMARY,
                'primary_light': ThemeColors.PRIMARY_LIGHT,
                'primary_dark': ThemeColors.PRIMARY_DARK,
                'accent': ThemeColors.ACCENT,
                'accent_light': ThemeColors.ACCENT_LIGHT,
                'accent_dark': ThemeColors.ACCENT_DARK,
                
                # Neutral Colors
                'gray_text': ThemeColors.GRAY_TEXT,
                'gray_light': ThemeColors.GRAY_LIGHT,
                'gray_lighter': ThemeColors.GRAY_LIGHTER,
                'white': ThemeColors.WHITE,
                'border': ThemeColors.BORDER,
                'background': ThemeColors.BACKGROUND,
            }
        }
    } 