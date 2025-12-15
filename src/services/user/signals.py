from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings
from .models import User, UserProfile, ClientApp, APIKey

@receiver(post_save, sender=User)
def provision_client_account(sender, instance, created, **kwargs):
    """
    Orchestrates the setup of a new Client Account:
    1. Creates UserProfile
    2. Creates ClientApp (Tenant)
    3. Generates a default TEST API Key with 1000 requests
    """
    if created:
        # 1. Create Profile
        UserProfile.objects.create(user=instance)

        # 2. Create Client App (Tenant)
        client_app = ClientApp.objects.create(user=instance)

        # 3. Create Default Test Key
        APIKey.objects.create(
            client=client_app,
            label="Default Test Key",
            environment='TEST',
            usage_limit=1000
        )

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    """
    Ensures the profile is saved if the user is saved (redundancy check).
    """
    if hasattr(instance, 'profile'):
        instance.profile.save()
    if hasattr(instance, 'client_app'):
        instance.client_app.save()