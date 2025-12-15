from django.urls import path, include

urlpatterns = [
    path("", include("src.services.user.urls")),
    path("", include("src.services.dashboard.urls"))
]