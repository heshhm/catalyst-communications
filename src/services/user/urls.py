from django.urls import path
from src.services.user.views import UserDashboardView, VerifySessionView

urlpatterns = [
    # User-related endpoints
    path("dashboard/", UserDashboardView.as_view(), name="user_dashboard"),
    path("session/<str:token>/verify/", VerifySessionView.as_view(), name="verify_session"),
]