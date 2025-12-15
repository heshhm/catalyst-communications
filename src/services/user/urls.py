from django.urls import path
from src.services.user.views import UserDashboardView

urlpatterns = [
    # User-related endpoints
    path("user/dashboard/", UserDashboardView.as_view(), name="user_dashboard"),
]