from django.urls import path
from src.services.dashboard.views import (
    UserDashboardView,
    VerificationQueueView,
    SessionDetailView,
    CompleteReviewView,
    ApplicantsListView,
    IncompleteSessionsView,
    DeleteSessionView,
    PerformOCRView,
    LoginView,
    LogoutView,
    TestCreateSessionLink,
)

urlpatterns = [
    # Auth
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    
    # Dashboard home
    path("dashboard/", UserDashboardView.as_view(), name="user_dashboard"),
    
    # Verification queue
    path("dashboard/queue/", VerificationQueueView.as_view(), name="verification_queue"),
    
    # Incomplete sessions queue
    path("dashboard/incomplete/", IncompleteSessionsView.as_view(), name="incomplete_sessions"),
    
    # Session detail/review
    path("dashboard/session/<uuid:session_id>/", SessionDetailView.as_view(), name="session_detail"),
    
    # Complete review API
    path("dashboard/complete-review/<uuid:session_id>/", CompleteReviewView.as_view(), name="complete_review"),
    
    # OCR processing API
    path("dashboard/perform-ocr/<uuid:session_id>/", PerformOCRView.as_view(), name="perform_ocr"),
    
    # Applicants list
    path("dashboard/applicants/", ApplicantsListView.as_view(), name="applicants_list"),

    # Delete session (POST)
    path("dashboard/delete-session/<uuid:session_id>/", DeleteSessionView.as_view(), name="delete_session"),

    # TEST GET SESSION LINK
    path("dashboard/test-create-session-link/", TestCreateSessionLink.as_view(), name="test_create_session_link"),
]