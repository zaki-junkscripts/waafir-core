from datetime import datetime
from .utils.theme import get_theme_context

def common_variables(request):
    context = {
        'year': datetime.now().year,
        **get_theme_context()
    }
    return context 