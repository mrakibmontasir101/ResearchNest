from django.contrib import admin

from .models import Answer, ContentReport, Question

admin.site.register(Question)
admin.site.register(Answer)
admin.site.register(ContentReport)
