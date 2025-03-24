from django.urls import path
from .views.document_proxy import document_proxy_view

urlpatterns = [
    path('document/proxy/', document_proxy_view, name='document_proxy'),
] 