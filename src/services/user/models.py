import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django_resized import ResizedImageField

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

