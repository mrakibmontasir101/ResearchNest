from django.contrib import admin

from .models import DirectMessage, Follow, Post, UserBlock

admin.site.register(Post)
admin.site.register(Follow)
admin.site.register(DirectMessage)
admin.site.register(UserBlock)
