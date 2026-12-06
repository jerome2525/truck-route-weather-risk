from django.urls import path

from planner.api.views import GeocodeView, HealthView, PlanView

urlpatterns = [
    path('plan/', PlanView.as_view()),
    path('geocode/', GeocodeView.as_view()),
    path('health/', HealthView.as_view()),
]
