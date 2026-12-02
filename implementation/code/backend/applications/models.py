from django.conf import settings
from django.db import models

from academics.models import ProfessorProfile

STATUS_CHOICES = [(s, s) for s in ['Emailed', 'Replied', 'Interview', 'Accepted', 'Rejected']]


class ApplicationEntry(models.Model):
    """Private tracker entry. Only the owning student can read or change it."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='applications')
    professor = models.ForeignKey(ProfessorProfile, on_delete=models.CASCADE, related_name='applications')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Emailed')
    contacted_at = models.DateField(null=True, blank=True)
    deadline = models.DateField(null=True, blank=True)
    private_notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('student', 'professor')
        ordering = ['-updated_at']


class ApplicationTask(models.Model):
    application = models.ForeignKey(ApplicationEntry, on_delete=models.CASCADE, related_name='tasks')
    title = models.CharField(max_length=255)
    due_at = models.DateField()
    done = models.BooleanField(default=False)
    reminded = models.BooleanField(default=False)

    class Meta:
        ordering = ['due_at']
