from django.conf import settings
from django.db import models

# Maps a notification kind to the user setting that controls it (FR-NOT-06).
KIND_SETTING = {
    'Matching position': 'positions', 'Followed profile': 'followed', 'Lab Q&A': 'answers',
    'Community edit': 'decisions', 'Deadline reminder': 'deadlines', 'Message': 'messages',
}


class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=255)
    body = models.CharField(max_length=500, blank=True)
    kind = models.CharField(max_length=40)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


def notify(user, title, body='', kind='General'):
    """Create an in-app notification if the user's preferences allow this kind."""
    key = KIND_SETTING.get(kind)
    if key and not user.get_settings().get(key, True):
        return None
    return Notification.objects.create(recipient=user, title=title, body=body[:500], kind=kind)
