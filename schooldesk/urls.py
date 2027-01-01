"""URL configuration for schooldesk project.

Routes the top-level admin and the `results` app.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("results.urls")),
]

# Serve uploaded media (school logos etc.) directly from MEDIA_ROOT in
# DEBUG mode so /media/logos/<file> resolves to the file on disk. In
# production, the fronting web server (nginx, Apache) serves these.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
