from django.urls import path
from src.services.user.views import VerifySessionView

urlpatterns = [
    # User-related endpoints
    path("session/<str:token>/verify/", VerifySessionView.as_view(), name="verify_session"),
]