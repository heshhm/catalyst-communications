import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django_resized import ResizedImageField
import secrets

def user_avatar_path(instance, filename):
    ext = filename.split(".")[-1]
    return f"avatars/{uuid.uuid4()}/{uuid.uuid4()}.{ext}"


def session_upload_path(instance, filename):
    # Files will be stored as: uploads/clients/sess_<uuid>/face/filename.jpg
    return f'uploads/clients/sess_{instance.session.id}/{instance.category}/{filename}'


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
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='client_app'
    )
    webhook_url = models.URLField(
        max_length=500,
        blank=True,
        null=True,
        help_text="Endpoint to receive the final JSON payload."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} (Client)"


class APIKey(models.Model):
    # TODO IN JANUARY BEFORE PROD : [ hash keys in future & rotate when lost & revoke ]
    KEY_TYPES = (
        ('LIVE', 'Live'),
        ('TEST', 'Test'),
    )

    client = models.ForeignKey(
        ClientApp,
        on_delete=models.CASCADE,
        related_name='api_keys'
    )

    # The actual secret key
    key = models.CharField(max_length=64, unique=True)

    # Friendly name (e.g., "Mobile App Key", "Backend Server Key")
    label = models.CharField(max_length=100, default="Default Key")

    # Environment Control
    environment = models.CharField(max_length=10, choices=KEY_TYPES, default='TEST')

    # Usage / Rate Limiting logic
    usage_limit = models.IntegerField(
        default=0,
        help_text="Max requests allowed. 0 for unlimited."
    )
    usage_count = models.IntegerField(default=0, editable=False)

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        # Auto-generate a secure key like 'sk_live_...' or 'sk_test_...'
        if not self.key:
            prefix = "sk_live_" if self.environment == 'LIVE' else "sk_test_"
            self.key = f"{prefix}{secrets.token_urlsafe(32)}"
        super().save(*args, **kwargs)

    @property
    def has_remaining_quota(self):
        if self.usage_limit == 0:
            return True
        return self.usage_count < self.usage_limit

    def __str__(self):
        return f"{self.label} ({self.environment}) - {self.client.user.username}"


class VerificationSession(models.Model):
    STATUS_CHOICES = (
        ('INITIATED', 'Initiated'),
        ('CAPTURING', 'Capturing Data'),
        ('COMPLETED_PENDING_MANUAL_VERIFICATION', 'Pending Manual Verification'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    client = models.ForeignKey(
        ClientApp,
        on_delete=models.CASCADE,
        related_name='sessions'
    )

    # Track the specific key used (optional, but good for debugging)
    api_key_used = models.ForeignKey(
        APIKey,
        on_delete=models.SET_NULL,
        null=True,
        related_name='sessions'
    )

    # Flags if this session is just a test (inherits from API Key type)
    is_test_mode = models.BooleanField(default=False)

    user_uuid = models.CharField(max_length=255)
    progress = models.JSONField(default=dict)
    status = models.CharField(
        max_length=50,
        choices=STATUS_CHOICES,
        default='INITIATED'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Session {self.id} ({'TEST' if self.is_test_mode else 'LIVE'})"

    class Meta:
        # Prevent race conditions: Only one active session per client-user pair
        constraints = [
            models.UniqueConstraint(
                fields=['client', 'user_uuid'],
                condition=models.Q(status__in=['INITIATED', 'CAPTURING', 'COMPLETED_PENDING_MANUAL_VERIFICATION']),
                name='unique_active_session_per_user'
            )
        ]
        indexes = [
            models.Index(fields=['client', 'user_uuid', 'status']),
        ]


class SessionImage(models.Model):
    CATEGORY_CHOICES = (
        ('FACE', 'Face Capture'),  # Expecting 3 of these
        ('ID_CARD', 'ID Card'),  # Expecting 2 of these (Front/Back)
    )

    session = models.ForeignKey(
        VerificationSession,
        on_delete=models.CASCADE,
        related_name='images'
    )

    image = models.ImageField(upload_to=session_upload_path)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    
    # OCR fields for ID card images
    ocr_performed = models.BooleanField(default=False)
    ocr_data = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_category_display()} for {self.session.id}  - {self.category}"