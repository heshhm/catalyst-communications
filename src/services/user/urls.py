from django.urls import path
from src.services.user.views import UserDashboardView, VerifySessionView

urlpatterns = [
    # User-related endpoints
    path("user/dashboard/", UserDashboardView.as_view(), name="user_dashboard"),
    path("verify/<str:token>/session/", VerifySessionView.as_view(), name="verify_session"),
]