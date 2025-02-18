class ThemeColors:
    PRIMARY = '#012b28'
    PRIMARY_LIGHT = '#023d39'
    PRIMARY_DARK = '#011a18'
    GRAY_TEXT = '#666666'
    GRAY_LIGHT = '#888888'
    GRAY_LIGHTER = '#f8f8f8'
    WHITE = '#ffffff'
    BORDER = '#eeeeee'
    BACKGROUND = '#f4f4f4'

def get_theme_context():
    """
    Returns a standardized theme context dictionary for use in templates
    """
    return {
        'theme': {
            'colors': {
                'primary': ThemeColors.PRIMARY,
                'primary_light': ThemeColors.PRIMARY_LIGHT,
                'primary_dark': ThemeColors.PRIMARY_DARK,
                'gray_text': ThemeColors.GRAY_TEXT,
                'gray_light': ThemeColors.GRAY_LIGHT,
                'gray_lighter': ThemeColors.GRAY_LIGHTER,
                'white': ThemeColors.WHITE,
                'border': ThemeColors.BORDER,
                'background': ThemeColors.BACKGROUND,
            }
        }
    } 