from django.conf import settings
from django.db import connection
from django.http import FileResponse, HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from academics.models import SavedProfessor
from accounts.models import User
from accounts.views import admin_users_payload, audit_payload, profile_payload, user_payload
from applications.views import applications_for
from claims.models import ProfileClaim
from claims.views import claim_payload, edits_payload
from community.views import answerable_labs, questions_payload, reports_payload
from imports.views import import_stats, jobs_payload
from notifications.views import notifications_payload
from social.models import Follow
from social.views import conversations_payload, posts_payload

from .records import build_records


@api_view(['GET'])
@permission_classes([AllowAny])
def health(request):
    """Health check: the cloud platform calls this to see if the app is alive."""
    try:
        connection.ensure_connection()
        db_ok = True
    except Exception:
        db_ok = False
    return Response({'status': 'ok' if db_ok else 'degraded', 'database': db_ok},
                    status=200 if db_ok else 503)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def bootstrap(request):
    """Everything the signed-in user's workspace needs, in one request."""
    user = request.user
    latest_claim = ProfileClaim.objects.filter(claimant=user).first()
    data = {
        'user': user_payload(user),
        'records': build_records(user),
        'saved': list(SavedProfessor.objects.filter(user=user).values_list('professor_id', flat=True)),
        'applications': applications_for(user),
        'questions': questions_payload(user),
        'answerableLabs': answerable_labs(user),
        'posts': posts_payload(user),
        'followed': list(Follow.objects.filter(follower=user).values_list('target_label', flat=True)),
        'conversations': conversations_payload(user),
        'people': [{'id': u.id, 'name': u.display_name, 'email': u.email} for u in
                   User.objects.filter(is_active=True, email_verified=True).exclude(id=user.id).order_by('full_name')[:200]],
        'notifications': notifications_payload(user),
        'profile': profile_payload(user),
        'edits': edits_payload(user),
        'claim': claim_payload(latest_claim) if latest_claim else None,
        'settings': user.get_settings(),
        'admin': None,
    }
    if user.has_role('admin'):
        data['admin'] = {
            'users': admin_users_payload(), 'audit': audit_payload(), 'reports': reports_payload(),
            'imports': jobs_payload(), 'stats': import_stats(),
            'claims': [claim_payload(c) for c in ProfileClaim.objects.select_related('claimant')[:50]],
        }
    return Response(data)


def spa(request):
    """Serve the built React app for any non-API URL."""
    index = settings.FRONTEND_DIST / 'index.html'
    if index.exists():
        return FileResponse(open(index, 'rb'), content_type='text/html')
    return HttpResponse('ResearchNest API is running. Build the frontend to see the web app.', content_type='text/plain')
