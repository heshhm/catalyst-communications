from src.commons.handlers import handler404, handler500
from core.settings import MEDIA_ROOT, STATIC_ROOT

from django.contrib import admin
from django.urls import path, include, re_path
from django.views.static import serve
from django.views.generic import RedirectView


handler404 = handler404
handler500 = handler500

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('src.api.urls')),

    path('accounts/', include('allauth.urls')),
    path("", include('src.services.urls')),

    path('', RedirectView.as_view(url='/user/dashboard/', permanent=False)),
]

urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': MEDIA_ROOT}),
    re_path(r'^static/(?P<path>.*)$', serve, {'document_root': STATIC_ROOT}),
]