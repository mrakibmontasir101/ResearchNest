import datetime

from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from applications.models import ApplicationTask
from config.apiutil import ok
from config.records import ago

from .models import Notification, notify


def create_deadline_reminders(user):
    """Remind once about open tasks due within three days (FR-NOT-04)."""
    soon = timezone.now().date() + datetime.timedelta(days=3)
    tasks = ApplicationTask.objects.filter(application__student=user, done=False, reminded=False, due_at__lte=soon)
    for task in tasks.select_related('application__professor'):
        notify(user, 'Application task due soon', f'{task.title} · {task.application.professor.name} · due {task.due_at:%d %b}', 'Deadline reminder')
        task.reminded = True
        task.save(update_fields=['reminded'])


def notifications_payload(user):
    create_deadline_reminders(user)
    return [{'id': n.id, 'title': n.title, 'body': n.body, 'time': ago(n.created_at), 'kind': n.kind, 'read': bool(n.read_at)}
            for n in Notification.objects.filter(recipient=user)[:100]]


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def notification_list(request):
    return ok(notifications_payload(request.user))


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def mark_read(request, notification_id):
    Notification.objects.filter(id=notification_id, recipient=request.user, read_at=None).update(read_at=timezone.now())
    return ok(notifications_payload(request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mark_all_read(request):
    Notification.objects.filter(recipient=request.user, read_at=None).update(read_at=timezone.now())
    return ok(notifications_payload(request.user))
