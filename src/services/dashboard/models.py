from django.db import models
from src.services.user.models import VerificationSession, SessionImage


class VerificationReview(models.Model):
    """
    Tracks the manual verification review of a session.
    Links to who reviewed it, when, and the overall decision.
    """
    REVIEW_STATUS_CHOICES = (
        ('PENDING', 'Pending Review'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
    )

    session = models.OneToOneField(
        VerificationSession,
        on_delete=models.CASCADE,
        related_name='review'
    )
    reviewer = models.ForeignKey(
        'user.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviews_conducted'
    )
    status = models.CharField(
        max_length=20,
        choices=REVIEW_STATUS_CHOICES,
        default='PENDING'
    )
    notes = models.TextField(blank=True, null=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Review for Session {self.session.id}"


class ImageVerification(models.Model):
    """
    Tracks the manual verification status of each uploaded image.
    """
    STATUS_CHOICES = (
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    )

    REJECTION_REASONS = (
        ('BLURRY', 'Image is blurry or unclear'),
        ('WRONG_DOCUMENT', 'Wrong document type'),
        ('PARTIAL', 'Document is partially visible'),
        ('GLARE', 'Excessive glare on document'),
        ('EXPIRED', 'Document is expired'),
        ('MISMATCH', 'Document does not match face'),
        ('TAMPERED', 'Document appears tampered'),
        ('LOW_QUALITY', 'Low image quality'),
        ('OTHER', 'Other reason'),
    )

    review = models.ForeignKey(
        VerificationReview,
        on_delete=models.CASCADE,
        related_name='image_verifications'
    )
    image = models.ForeignKey(
        SessionImage,
        on_delete=models.CASCADE,
        related_name='verifications'
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING'
    )
    rejection_reason = models.CharField(
        max_length=50,
        choices=REJECTION_REASONS,
        blank=True,
        null=True
    )
    rejection_notes = models.TextField(blank=True, null=True)
    verified_by = models.ForeignKey(
        'user.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='image_verifications'
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['review', 'image']

    def __str__(self):
        return f"{self.image.get_category_display()} - {self.status}"
