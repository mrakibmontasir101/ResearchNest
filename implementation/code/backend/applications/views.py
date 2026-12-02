import datetime

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from academics.models import ProfessorProfile
from config.apiutil import error, ok

from .models import STATUS_CHOICES, ApplicationEntry, ApplicationTask

VALID_STATUS = {s for s, _ in STATUS_CHOICES}


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def application_payload(entry):
    p = entry.professor
    return {
        'id': entry.id, 'professorId': p.id, 'professor': p.name,
        'university': p.university.name if p.university else '', 'status': entry.status,
        'contacted': entry.contacted_at.isoformat() if entry.contacted_at else '',
        'deadline': entry.deadline.isoformat() if entry.deadline else '', 'notes': entry.private_notes,
        'tasks': [{'id': t.id, 'title': t.title, 'due': t.due_at.isoformat(), 'done': t.done} for t in entry.tasks.all()],
    }


def applications_for(user):
    qs = ApplicationEntry.objects.filter(student=user).select_related('professor__university').prefetch_related('tasks')
    return [application_payload(e) for e in qs]


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def application_list(request):
    if request.method == 'POST':
        professor = ProfessorProfile.objects.filter(id=request.data.get('professorId')).first()
        if not professor:
            return error('Professor not found.', 404)
        entry, created = ApplicationEntry.objects.get_or_create(
            student=request.user, professor=professor,
            defaults={'contacted_at': datetime.date.today(), 'status': 'Emailed'})
        if not created:
            return error('This professor is already in your tracker.', 409)
    return ok(applications_for(request.user))


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def application_detail(request, app_id):
    entry = ApplicationEntry.objects.filter(id=app_id, student=request.user).first()  # ownership check (FR-ACC-07)
    if not entry:
        return error('Application not found.', 404)
    if request.method == 'DELETE':
        entry.delete()
        return ok(applications_for(request.user))
    data = request.data
    if 'status' in data:
        if data['status'] not in VALID_STATUS:
            return error('Unknown status.')
        entry.status = data['status']
    if 'contacted' in data:
        entry.contacted_at = parse_date(data['contacted'])
    if 'deadline' in data:
        entry.deadline = parse_date(data['deadline'])
    if 'notes' in data:
        entry.private_notes = str(data['notes'])
    entry.save()
    return ok(application_payload(entry))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_task(request, app_id):
    entry = ApplicationEntry.objects.filter(id=app_id, student=request.user).first()
    if not entry:
        return error('Application not found.', 404)
    due = parse_date(request.data.get('due'))
    title = (request.data.get('title') or '').strip()
    if not title or not due:
        return error('A task needs a title and a due date.')
    ApplicationTask.objects.create(application=entry, title=title[:255], due_at=due)
    return ok(application_payload(entry))


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def task_detail(request, task_id):
    task = ApplicationTask.objects.filter(id=task_id, application__student=request.user).first()
    if not task:
        return error('Task not found.', 404)
    if request.method == 'DELETE':
        entry = task.application
        task.delete()
        return ok(application_payload(entry))
    if 'done' in request.data:
        task.done = bool(request.data['done'])
    task.save()
    return ok(application_payload(task.application))
