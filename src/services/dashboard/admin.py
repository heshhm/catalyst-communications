from django.contrib import admin
from src.services.dashboard.models import VerificationReview


@admin.register(VerificationReview)
class VerificationReviewAdmin(admin.ModelAdmin):
    list_display = ('session', 'reviewer', 'status', 'rejection_code', 'started_at', 'completed_at')
    list_filter = ('status', 'rejection_code', 'created_at')
    search_fields = ('session__id', 'session__user_uuid', 'reviewer__email')
    readonly_fields = ('session', 'created_at', 'updated_at')

