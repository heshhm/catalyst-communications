from .models import User, UserProfile, ClientApp, APIKey, VerificationSession, SessionImage
from django.contrib import admin


admin.site.register(User)
admin.site.register(UserProfile)
admin.site.register(ClientApp)
admin.site.register(APIKey)
admin.site.register(VerificationSession)
admin.site.register(SessionImage)
