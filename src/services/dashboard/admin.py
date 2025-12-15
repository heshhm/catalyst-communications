from django.contrib import admin
from src.services.dashboard.models import VerificationReview, ImageVerification


class ImageVerificationInline(admin.TabularInline):
    model = ImageVerification
    extra = 0
    readonly_fields = ('image', 'verified_by', 'verified_at')
    fields = ('image', 'status', 'rejection_reason', 'rejection_notes', 'verified_by', 'verified_at')


@admin.register(VerificationReview)
class VerificationReviewAdmin(admin.ModelAdmin):
    list_display = ('session', 'reviewer', 'status', 'started_at', 'completed_at')
    list_filter = ('status', 'created_at')
    search_fields = ('session__id', 'session__user_uuid', 'reviewer__email')
    readonly_fields = ('session', 'created_at', 'updated_at')
    inlines = [ImageVerificationInline]


@admin.register(ImageVerification)
class ImageVerificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'review', 'image', 'status', 'rejection_reason', 'verified_by', 'verified_at')
    list_filter = ('status', 'rejection_reason')
    search_fields = ('review__session__id', 'review__session__user_uuid')
    readonly_fields = ('created_at', 'updated_at')
