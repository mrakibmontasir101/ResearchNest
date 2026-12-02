from django.conf import settings
from django.db import models

RECRUITING_CHOICES = [
    ('Recruiting', 'Recruiting'),
    ('Not recruiting', 'Not recruiting'),
    ('Unknown', 'Unknown'),
    ('Needs verification', 'Needs verification'),
]
SOURCE_CHOICES = [('Imported', 'Imported'), ('Community edit', 'Community edit'), ('Verified owner', 'Verified owner')]


class University(models.Model):
    openalex_id = models.CharField(max_length=40, unique=True, null=True, blank=True)
    name = models.CharField(max_length=255)
    country = models.CharField(max_length=100, blank=True)
    institution_type = models.CharField(max_length=60, blank=True)
    website = models.URLField(blank=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='Imported')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class ProfessorProfile(models.Model):
    openalex_author_id = models.CharField(max_length=40, unique=True, null=True, blank=True)
    name = models.CharField(max_length=255)
    university = models.ForeignKey(University, null=True, blank=True, on_delete=models.SET_NULL, related_name='professors')
    field = models.CharField(max_length=150, blank=True)
    topics = models.JSONField(default=list, blank=True)
    description = models.TextField(blank=True)
    works_count = models.PositiveIntegerField(default=0)
    cited_by_count = models.PositiveIntegerField(default=0)
    recruiting_state = models.CharField(max_length=30, choices=RECRUITING_CHOICES, default='Unknown')
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='Imported')
    claimed_by = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='claimed_professor')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class Paper(models.Model):
    openalex_work_id = models.CharField(max_length=40, unique=True, null=True, blank=True)
    title = models.TextField()
    doi = models.CharField(max_length=255, blank=True)
    publication_date = models.DateField(null=True, blank=True)
    citation_count = models.PositiveIntegerField(default=0)
    landing_url = models.URLField(max_length=500, blank=True)
    abstract = models.TextField(blank=True)
    topics = models.JSONField(default=list, blank=True)
    work_type = models.CharField(max_length=60, blank=True)
    university = models.ForeignKey(University, null=True, blank=True, on_delete=models.SET_NULL, related_name='papers')
    professors = models.ManyToManyField(ProfessorProfile, related_name='papers', blank=True)
    imported_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title[:80]


class Lab(models.Model):
    university = models.ForeignKey(University, null=True, blank=True, on_delete=models.SET_NULL, related_name='labs')
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    research_areas = models.JSONField(default=list, blank=True)
    recruiting_state = models.CharField(max_length=30, choices=RECRUITING_CHOICES, default='Unknown')
    funding_note = models.CharField(max_length=255, blank=True)
    website = models.URLField(blank=True)
    professors = models.ManyToManyField(ProfessorProfile, related_name='labs', blank=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='Community edit')
    last_verified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class LabMembership(models.Model):
    lab = models.ForeignKey(Lab, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='lab_memberships')
    membership_role = models.CharField(max_length=60, default='Member')
    verified_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('lab', 'user')


class SavedProfessor(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='saved_professors')
    professor = models.ForeignKey(ProfessorProfile, on_delete=models.CASCADE, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'professor')
