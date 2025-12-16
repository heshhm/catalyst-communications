from django.urls import path
from django.views.generic import TemplateView
from src.services.user.views import VerifySessionView

urlpatterns = [
    # Landing page
    path("verif-landing/", TemplateView.as_view(template_name="landing.html"), name="verif_landing"),
    
    # User-related endpoints
    path("session/<str:token>/verify/", VerifySessionView.as_view(), name="verify_session"),
]