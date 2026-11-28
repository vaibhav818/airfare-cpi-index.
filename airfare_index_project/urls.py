"""
URL configuration for airfare_index_project project.
"""

from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('airfare_core.urls')),
]
