from django.db import models
from src.services.user.models import VerificationSession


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

    REJECTION_REASONS = (
        ('ID_EXPIRED', 'Document Expired'),
        ('ID_BLURRY', 'Document Blurry / Unreadable'),
        ('FACE_MISMATCH', 'Face Does Not Match ID'),
        ('FRAUD_SUSPECTED', 'Suspected Fraud / Tampering'),
        ('DATA_MISMATCH', 'Data Mismatch'),
        ('OTHER', 'Other'),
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
    rejection_code = models.CharField(
        max_length=50,
        choices=REJECTION_REASONS,
        blank=True,
        null=True
    )
    notes = models.TextField(blank=True, null=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Review for Session {self.session.id}"
