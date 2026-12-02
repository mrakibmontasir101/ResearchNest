from django.contrib import admin

from .models import EditHistory, EditSuggestion, ProfileClaim

admin.site.register(ProfileClaim)
admin.site.register(EditSuggestion)
admin.site.register(EditHistory)
