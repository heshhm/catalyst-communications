from django.urls import path
from .views import InitiateVerificationView

urlpatterns = [
    path('initiate-verification/', InitiateVerificationView.as_view(), name='initiate-verification'),
]