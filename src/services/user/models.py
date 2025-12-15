import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django_resized import ResizedImageField
import secrets

def user_avatar_path(instance, filename):
    ext = filename.split(".")[-1]
    return f"avatars/{uuid.uuid4()}/{uuid.uuid4()}.{ext}"


class User(AbstractUser):
    email = models.EmailField(unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.email = self.email.lower().strip() if self.email else self.email
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email or self.username


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    bio = models.TextField(blank=True, null=True)
    location = models.CharField(max_length=255, blank=True, null=True)
    birth_date = models.DateField(blank=True, null=True)
    avatar = ResizedImageField(
        size=[300, 300], crop=['middle', 'center'], quality=85,
        force_format="JPEG", upload_to=user_avatar_path,
        null=True, blank=True
    )


class ClientApp(models.Model):
    """
    The Tenant Model.
    - Binds 1-to-1 with the Django User (authentication).
    - Holds the API Key for backend-to-backend communication.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='client_app'
    )
    # 32 bytes = 43 chars in urlsafe base64. 64 length provides ample room.
    api_key = models.CharField(max_length=64, unique=True, blank=True, editable=False)
    webhook_url = models.URLField(max_length=500, blank=True, null=True,
                                  help_text="Client endpoint to receive the final JSON payload.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        # Automatically generate API key if it doesn't exist
        if not self.api_key:
            self.api_key = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} (Client)"


class VerificationSession(models.Model):
    """
    The Core Session Model.
    - ID is the UUID (Session Token).
    - Tracks progress via JSON.
    """
    STATUS_CHOICES = (
        ('INITIATED', 'Initiated'),
        ('CAPTURING', 'Capturing Data'),
        ('COMPLETED_PENDING_MANUAL_VERIFICATION', 'Pending Manual Verification'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    )

    # The Session Token (PK)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Relationship to Tenant
    client = models.ForeignKey(
        ClientApp,
        on_delete=models.CASCADE,
        related_name='sessions'
    )

    # Client's Reference ID
    user_uuid = models.CharField(
        max_length=255,
        help_text="The unique ID of the user on the Client's platform."
    )

    # Progress State Machine (e.g., {'initiated': True, 'face': True})
    progress = models.JSONField(default=dict)

    # Status Workflow
    status = models.CharField(
        max_length=50,
        choices=STATUS_CHOICES,
        default='INITIATED'
    )

    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Session {self.id} - {self.status}"