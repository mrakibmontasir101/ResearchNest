from django.conf import settings
from django.contrib.auth import authenticate, login, logout, password_validation
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated

from config.apiutil import error, forbidden, ok

from .models import LABEL_TO_ROLE, ROLE_LABELS, AuditEvent, StudentProfile, User, UserRole, audit, grant_role, new_token


def user_payload(user):
    roles = [ROLE_LABELS[r] for r in ['student', 'professor', 'lab_member', 'trusted_editor', 'admin'] if user.has_role(r)]
    name = user.display_name
    return {'id': user.id, 'name': name, 'email': user.email, 'roles': roles, 'verified': user.email_verified,
            'initials': ''.join(part[0] for part in name.split()[:2]).upper() or 'U'}


@api_view(['POST'])
@permission_classes([AllowAny])
def register(request):
    email = (request.data.get('email') or '').strip().lower()
    password = request.data.get('password') or ''
    name = (request.data.get('name') or '').strip()
    if not email or '@' not in email:
        return error('Enter a valid email address.')
    if User.objects.filter(email__iexact=email).exists():
        return error('An account with this email already exists.')
    try:
        password_validation.validate_password(password)
    except ValidationError as exc:
        return error(' '.join(exc.messages))
    base = email.split('@')[0][:120]
    username, n = base, 1
    while User.objects.filter(username=username).exists():
        n += 1
        username = f'{base}{n}'
    user = User.objects.create_user(username=username, email=email, password=password, full_name=name,
                                    verification_token=new_token())
    StudentProfile.objects.create(user=user)
    send_mail('Verify your ResearchNest account',
              f'Your verification code is: {user.verification_token}', None, [email], fail_silently=True)
    data = {'detail': 'Account created. Check your email for the verification code.'}
    if settings.SHOW_VERIFICATION_CODES:  # no real email server in this deployment
        data['demoToken'] = user.verification_token
    return ok(data)


@api_view(['POST'])
@permission_classes([AllowAny])
def verify_email(request):
    token = (request.data.get('token') or '').strip()
    user = User.objects.filter(verification_token=token).first() if token else None
    if not user:
        return error('This verification code is not valid.')
    user.email_verified = True
    user.verification_token = ''
    user.save(update_fields=['email_verified', 'verification_token'])
    login(request, user)
    return ok(user_payload(user))


@api_view(['POST'])
@permission_classes([AllowAny])
def login_view(request):
    email = (request.data.get('email') or '').strip().lower()
    user = authenticate(request, email=email, password=request.data.get('password') or '')
    if not user:
        return error('Email or password is incorrect.', 401)
    if not user.email_verified and not user.is_superuser:
        return error('Please verify your email before signing in.', 403)
    login(request, user)
    return ok(user_payload(user))


@api_view(['POST'])
def logout_view(request):
    logout(request)
    return ok()


@api_view(['GET'])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def me(request):
    if not request.user.is_authenticated:
        return error('Not signed in.', 401)
    return ok(user_payload(request.user))


@api_view(['POST'])
@permission_classes([AllowAny])
def password_reset(request):
    # Same answer whether or not the email exists (FR-ACC-03).
    email = (request.data.get('email') or '').strip().lower()
    user = User.objects.filter(email__iexact=email).first()
    if user:
        from django.contrib.auth.tokens import default_token_generator
        send_mail('ResearchNest password reset', f'Reset code: {default_token_generator.make_token(user)}',
                  None, [user.email], fail_silently=True)
    return ok({'detail': 'If this email is registered, reset instructions have been sent.'})


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_account(request):
    if request.data.get('confirmation') != 'DELETE':
        return error('Type DELETE to confirm.')
    user = request.user
    audit(None, f'Account deleted · user #{user.id}')
    logout(request)
    user.delete()  # cascades to profile, tracker, messages and notifications (FR-ACC-06)
    return ok()


def profile_payload(user):
    profile, _ = StudentProfile.objects.get_or_create(user=user)
    return {'name': user.display_name, 'education': profile.education, 'degree': profile.target_degree,
            'countries': profile.target_countries, 'interests': profile.interests, 'skills': profile.skills,
            'papers': profile.papers, 'bio': profile.bio}


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def student_profile(request):
    if request.method == 'PATCH':
        profile, _ = StudentProfile.objects.get_or_create(user=request.user)
        data = request.data
        if 'name' in data:
            request.user.full_name = str(data['name'])[:150]
            request.user.save(update_fields=['full_name'])
        mapping = {'education': 'education', 'degree': 'target_degree', 'countries': 'target_countries',
                   'interests': 'interests', 'skills': 'skills', 'papers': 'papers', 'bio': 'bio'}
        for key, field in mapping.items():
            if key in data:
                setattr(profile, field, str(data[key]))
        profile.save()
    return ok(profile_payload(request.user))


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def notification_settings(request):
    current = request.user.get_settings()
    for key in current:
        if key in request.data:
            current[key] = bool(request.data[key])
    request.user.notification_settings = current
    request.user.save(update_fields=['notification_settings'])
    return ok(current)


# ---------- administration (FR-ADM-01, FR-ADM-05) ----------

def admin_users_payload():
    return [{**user_payload(u), 'active': u.is_active} for u in User.objects.order_by('-date_joined')[:200]]


def audit_payload():
    return [{'id': e.id, 'event': e.event, 'actor': e.actor.display_name if e.actor else 'System',
             'date': e.created_at.strftime('%d %b %Y %H:%M')} for e in AuditEvent.objects.select_related('actor')[:100]]


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def change_roles(request, user_id):
    if not request.user.has_role('admin'):
        return forbidden('Only an administrator may change roles.')
    target = User.objects.filter(id=user_id).first()
    if not target:
        return error('User not found.', 404)
    if 'active' in request.data:
        target.is_active = bool(request.data['active'])
        target.save(update_fields=['is_active'])
        audit(request.user, f"Account {'enabled' if target.is_active else 'disabled'} · {target.email}")
    if 'grant' in request.data:
        role = LABEL_TO_ROLE.get(request.data['grant'])
        if not role or role == 'student':
            return error('Unknown role.')
        grant_role(target, role, by=request.user)
    if 'revoke' in request.data:
        role = LABEL_TO_ROLE.get(request.data['revoke'])
        if role and role != 'student':
            UserRole.objects.filter(user=target, role=role).update(active=False)
            audit(request.user, f"Role revoked · {request.data['revoke']} · {target.email}")
    return ok({**user_payload(target), 'active': target.is_active})
