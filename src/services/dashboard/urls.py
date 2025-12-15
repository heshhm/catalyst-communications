from django.urls import path
from src.services.dashboard.views import (
    UserDashboardView,
    VerificationQueueView,
    SessionDetailView,
    VerifyImageView,
    CompleteReviewView,
    ApplicantsListView,
)

urlpatterns = [
    # Dashboard home
    path("dashboard/", UserDashboardView.as_view(), name="user_dashboard"),
    
    # Verification queue
    path("dashboard/queue/", VerificationQueueView.as_view(), name="verification_queue"),
    
    # Session detail/review
    path("dashboard/session/<uuid:session_id>/", SessionDetailView.as_view(), name="session_detail"),
    
    # Image verification API
    path("dashboard/verify-image/<int:verification_id>/", VerifyImageView.as_view(), name="verify_image"),
    
    # Complete review API
    path("dashboard/complete-review/<uuid:session_id>/", CompleteReviewView.as_view(), name="complete_review"),
    
    # Applicants list
    path("dashboard/applicants/", ApplicantsListView.as_view(), name="applicants_list"),
]