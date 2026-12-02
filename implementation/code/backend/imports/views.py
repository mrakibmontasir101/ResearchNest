from django.db.models import Max
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from academics.models import Paper, ProfessorProfile, University
from accounts.models import audit
from config.apiutil import error, forbidden, ok

from .models import ImportJob
from .openalex import run_import


def jobs_payload():
    return [{'id': j.id, 'scope': j.scope, 'status': j.status, 'processed': j.processed, 'errors': j.errors,
             'date': (j.finished_at or j.started_at).strftime('%d %b %Y %H:%M'), 'summary': j.summary}
            for j in ImportJob.objects.all()[:30]]


def import_stats():
    last = ImportJob.objects.filter(status__in=['Completed', 'Partial']).aggregate(m=Max('finished_at'))['m']
    return {'works': Paper.objects.count(), 'authors': ProfessorProfile.objects.count(),
            'institutions': University.objects.count(), 'lastRefresh': last.strftime('%d %b %Y') if last else 'Never'}


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def import_jobs(request):
    if not request.user.has_role('admin'):
        return forbidden('Only an administrator can manage imports.')
    if request.method == 'POST':
        keywords = [k for k in (request.data.get('keywords') or '').split(',') if k.strip()]
        countries = [c for c in (request.data.get('countries') or '').split(',') if c.strip()]
        if not keywords:
            return error('Enter at least one research keyword.')
        job = run_import(keywords[:5], countries, per_keyword=min(int(request.data.get('perKeyword') or 20), 50), user=request.user)
        audit(request.user, f'Import job finished · {job.status} · {job.processed} works')
    return ok({'jobs': jobs_payload(), 'stats': import_stats()})
