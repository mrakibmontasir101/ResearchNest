from django.contrib import admin

from .models import ApplicationEntry, ApplicationTask

admin.site.register(ApplicationEntry)
admin.site.register(ApplicationTask)
