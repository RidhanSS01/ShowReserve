from django.contrib import admin
from django.urls import path

from showreserve.api import api

admin.site.site_header = "ShowReserve admin"
admin.site.site_title = "ShowReserve"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", api.urls),
]
