"""
URL routing configuration for airfare_core application.
"""

from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('fares/', views.fares_table_view, name='fares_table'),
    path('simulator/', views.simulator_view, name='simulator'),
    path('api/health/', views.health_check_view, name='api_health'),
    path('api/chart-data/', views.api_chart_data, name='api_chart_data'),
    path('api/trigger-scrape/', views.api_trigger_scrape, name='api_trigger_scrape'),
    path('api/simulate-index/', views.api_simulate_index, name='api_simulate_index'),
    path('export/csv/', views.export_fares_csv, name='export_csv'),
]
