import secrets

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models

ROLE_CHOICES = [
    ('student', 'Student'),
    ('professor', 'Verified professor'),
    ('lab_member', 'Verified lab member'),
    ('trusted_editor', 'Trusted editor'),
    ('admin', 'Administrator'),
]
ROLE_LABELS = dict(ROLE_CHOICES)
LABEL_TO_ROLE = {label: key for key, label in ROLE_CHOICES}

DEFAULT_SETTINGS = {
    'positions': True, 'followed': True, 'answers': True, 'decisions': True,
    'deadlines': True, 'messages': True, 'email': False, 'allowNonFollowers': True,
}


def new_token():
    return secrets.token_urlsafe(24)


class User(AbstractUser):
    """One account for every person. Extra roles are granted separately (FR-ACC-04)."""

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    email_verified = models.BooleanField(default=False)
    verification_token = models.CharField(max_length=64, blank=True)
    notification_settings = models.JSONField(default=dict, blank=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    def __str__(self):
        return self.email

    @property
    def display_name(self):
        return self.full_name or self.email.split('@')[0]

    def role_keys(self):
        keys = {'student'}
        keys.update(self.roles.filter(active=True).values_list('role', flat=True))
        if self.is_superuser:
            keys.add('admin')
        return keys

    def has_role(self, role):
        return role in self.role_keys()

    def get_settings(self):
        merged = dict(DEFAULT_SETTINGS)
        merged.update(self.notification_settings or {})
        return merged


class UserRole(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='roles')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    granted_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('user', 'role')

    def __str__(self):
        return f'{self.user} · {self.role}'


class StudentProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='student_profile')
    education = models.CharField(max_length=255, blank=True)
    target_degree = models.CharField(max_length=40, default='PhD')
    target_countries = models.CharField(max_length=255, blank=True)
    interests = models.TextField(blank=True, help_text='Comma-separated research interests')
    skills = models.TextField(blank=True)
    papers = models.TextField(blank=True)
    bio = models.TextField(blank=True)

    def interest_list(self):
        return [part.strip() for part in self.interests.split(',') if part.strip()]


class AuditEvent(models.Model):
    """Append-only log of security-sensitive actions (FR-ACC-08, FR-ADM-05)."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    event = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


def audit(actor, event, **metadata):
    return AuditEvent.objects.create(actor=actor if actor and actor.is_authenticated else None, event=event, metadata=metadata)


def grant_role(user, role, by=None):
    obj, _ = UserRole.objects.get_or_create(user=user, role=role, defaults={'granted_by': by})
    if not obj.active:
        obj.active = True
        obj.save(update_fields=['active'])
    audit(by, f'Role granted · {ROLE_LABELS[role]} · {user.email}')
    return obj
