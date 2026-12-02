from django.conf import settings
from django.db import models

from academics.models import Lab, ProfessorProfile

EDIT_STATUS = [(s, s) for s in ['Pending', 'Approved', 'Rejected', 'Rolled back']]
CLAIM_STATUS = [(s, s) for s in ['Verification email sent', 'Manual review', 'Approved', 'Rejected']]


class ProfileClaim(models.Model):
    claimant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='claims')
    claim_type = models.CharField(max_length=30, default='Professor profile')
    target_label = models.CharField(max_length=255)
    professor = models.ForeignKey(ProfessorProfile, null=True, blank=True, on_delete=models.SET_NULL)
    lab = models.ForeignKey(Lab, null=True, blank=True, on_delete=models.SET_NULL)
    institution = models.CharField(max_length=255)
    university_email = models.EmailField()
    token = models.CharField(max_length=64)
    status = models.CharField(max_length=30, choices=CLAIM_STATUS, default='Verification email sent')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class EditSuggestion(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='edit_suggestions')
    entity_type = models.CharField(max_length=20)
    entity_id = models.PositiveIntegerField()
    entity_label = models.CharField(max_length=255)
    field_name = models.CharField(max_length=60)
    old_value = models.TextField(blank=True)
    proposed_value = models.TextField()
    source_url = models.URLField(max_length=500)
    status = models.CharField(max_length=20, choices=EDIT_STATUS, default='Pending')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reviewer_label = models.CharField(max_length=100, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class EditHistory(models.Model):
    """Append-only history. A rollback is stored as a new reverse entry (FR-EDT-05)."""

    suggestion = models.ForeignKey(EditSuggestion, null=True, blank=True, on_delete=models.SET_NULL, related_name='history')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    entity_type = models.CharField(max_length=20)
    entity_id = models.PositiveIntegerField()
    field_name = models.CharField(max_length=60)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    action = models.CharField(max_length=20, default='apply')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
