from urllib.parse import urlparse

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from academics.models import RECRUITING_CHOICES, Lab, LabMembership, ProfessorProfile, University
from accounts.models import audit, grant_role, new_token
from config.apiutil import error, forbidden, ok
from notifications.models import notify

from .models import EditHistory, EditSuggestion, ProfileClaim

TRUSTED_MIN_EDITS, TRUSTED_MIN_RATE = 10, 0.9
VALID_RECRUITING = {c for c, _ in RECRUITING_CHOICES}

# Which model attribute each editable field changes, per entity type (FR-EDT-02).
FIELD_MAP = {
    'Professor': {'Research topics': 'topics', 'Recruiting status': 'recruiting_state', 'Profile details': 'description'},
    'Lab': {'Research topics': 'research_areas', 'Recruiting status': 'recruiting_state', 'Lab website': 'website',
            'Funding note': 'funding_note', 'Profile details': 'description'},
    'University': {'University website': 'website'},
}
MODELS = {'Professor': ProfessorProfile, 'Lab': Lab, 'University': University}


def find_entity(name):
    for kind, model in MODELS.items():
        obj = model.objects.filter(name__iexact=name.strip()).first()
        if obj:
            return kind, obj
    return None, None


def owner_of(kind, obj, user):
    if kind == 'Professor':
        return obj.claimed_by_id == user.id
    if kind == 'Lab':
        return obj.professors.filter(claimed_by=user).exists()
    return False


def is_claimed(kind, obj):
    if kind == 'Professor':
        return bool(obj.claimed_by_id)
    if kind == 'Lab':
        return obj.professors.exclude(claimed_by=None).exists()
    return False


def read_value(obj, attr):
    value = getattr(obj, attr)
    return ', '.join(value) if isinstance(value, list) else (value or '')


def apply_change(suggestion, actor, reverse=False):
    kind = suggestion.entity_type
    obj = MODELS[kind].objects.filter(id=suggestion.entity_id).first()
    if not obj:
        return
    attr = FIELD_MAP[kind][suggestion.field_name]
    new = suggestion.old_value if reverse else suggestion.proposed_value
    old = read_value(obj, attr)
    setattr(obj, attr, [t.strip() for t in new.split(',') if t.strip()] if attr in ('topics', 'research_areas') else new)
    if hasattr(obj, 'source'):
        obj.source = 'Verified owner' if owner_of(kind, obj, actor) else 'Community edit'
    obj.save()
    EditHistory.objects.create(suggestion=suggestion, actor=actor, entity_type=kind, entity_id=obj.id,
                               field_name=suggestion.field_name, old_value=old, new_value=new,
                               action='rollback' if reverse else 'apply')


def check_trusted_editor(user):
    reviewed = EditSuggestion.objects.filter(author=user, status__in=['Approved', 'Rejected', 'Rolled back'])
    total = reviewed.count()
    approved = reviewed.filter(status='Approved').count()
    if total >= TRUSTED_MIN_EDITS and approved / total >= TRUSTED_MIN_RATE and not user.has_role('trusted_editor'):
        grant_role(user, 'trusted_editor')
        notify(user, 'You are now a trusted editor', f'{approved} of {total} edits approved.', 'Community edit')


def edit_payload(e, user):
    return {'id': e.id, 'entity': e.entity_label, 'field': e.field_name, 'oldValue': e.old_value or 'Not set',
            'newValue': e.proposed_value, 'sourceUrl': e.source_url, 'status': e.status,
            'contributor': e.author.display_name, 'date': e.created_at.strftime('%d %b %Y'),
            'reviewer': e.reviewer_label or None, 'note': e.note or None, 'mine': e.author_id == user.id,
            'canDecide': e.status == 'Pending' and can_decide(user, e)}


def can_decide(user, e):
    if user.has_role('admin'):
        return True
    obj = MODELS[e.entity_type].objects.filter(id=e.entity_id).first()
    return bool(obj and owner_of(e.entity_type, obj, user))


def edits_payload(user):
    return [edit_payload(e, user) for e in EditSuggestion.objects.select_related('author')[:200]]


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def suggest_edit(request):
    data = request.data
    kind, obj = find_entity(data.get('entity') or '')
    if not obj:
        return error('No professor, lab, or university with that exact name was found.')
    field = data.get('field')
    if field not in FIELD_MAP[kind]:
        return error(f'"{field}" cannot be edited on a {kind.lower()} profile.')
    value = (data.get('value') or '').strip()
    source = (data.get('sourceUrl') or '').strip()
    if not value or not source.startswith(('http://', 'https://')):
        return error('Enter a proposed value and a valid source URL.')
    if field == 'Recruiting status' and value not in VALID_RECRUITING:
        return error('Recruiting status must be one of: ' + ', '.join(sorted(VALID_RECRUITING)) + '.')
    user = request.user
    e = EditSuggestion.objects.create(author=user, entity_type=kind, entity_id=obj.id, entity_label=obj.name,
                                      field_name=field, old_value=read_value(obj, FIELD_MAP[kind][field]),
                                      proposed_value=value, source_url=source)
    # Trusted editors and verified owners skip the queue; admins too. Unclaimed-profile edits by others wait (FR-EDT-03/04).
    if owner_of(kind, obj, user) or user.has_role('admin') or (user.has_role('trusted_editor') and not is_claimed(kind, obj)):
        e.status = 'Approved'
        e.reviewer_label = 'Automatic (trusted role)'
        e.save()
        apply_change(e, user)
    return ok(edits_payload(user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def edit_decision(request, edit_id):
    e = EditSuggestion.objects.filter(id=edit_id).select_related('author').first()
    if not e or e.status != 'Pending':
        return error('This suggestion is not pending.', 404)
    if not can_decide(request.user, e):
        return forbidden('Only the profile owner or an administrator can decide this edit.')
    decision = request.data.get('status')
    if decision not in ('Approved', 'Rejected'):
        return error('Decision must be Approved or Rejected.')
    e.status = decision
    e.reviewer = request.user
    e.reviewer_label = 'Administrator' if request.user.has_role('admin') else 'Profile owner'
    e.note = request.data.get('note') or ''
    e.save()
    if decision == 'Approved':
        apply_change(e, request.user)
    audit(request.user, f'Edit {decision.lower()} · {e.entity_label} · {e.field_name}')
    notify(e.author, f'Edit suggestion {decision.lower()}', f'{e.entity_label} · {e.field_name}', 'Community edit')
    check_trusted_editor(e.author)
    return ok(edits_payload(request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def edit_rollback(request, edit_id):
    if not (request.user.has_role('admin') or request.user.has_role('trusted_editor')):
        return forbidden('Only administrators or trusted editors can roll back an edit.')
    e = EditSuggestion.objects.filter(id=edit_id, status='Approved').first()
    if not e:
        return error('Only approved edits can be rolled back.', 404)
    apply_change(e, request.user, reverse=True)
    e.status = 'Rolled back'
    e.save(update_fields=['status'])
    audit(request.user, f'Edit rolled back · {e.entity_label} · {e.field_name}')
    return ok(edits_payload(request.user))


# ---------- profile claims (FR-CLM-01 to 05) ----------

def claim_payload(c):
    return {'id': c.id, 'type': c.claim_type, 'target': c.target_label, 'institution': c.institution,
            'email': c.university_email, 'status': c.status, 'claimant': c.claimant.display_name,
            'date': c.created_at.strftime('%d %b %Y')}


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_claim(request):
    data = request.data
    claim_type = data.get('type') or 'Professor profile'
    target = (data.get('target') or '').strip()
    email = (data.get('universityEmail') or '').strip().lower()
    if not target or '@' not in email or not (data.get('institution') or '').strip():
        return error('Complete the target, institution and university email.')
    professor = lab = None
    if claim_type == 'Lab membership':
        lab = Lab.objects.filter(name__iexact=target).first()
        if not lab:
            return error('No lab with that exact name was found.')
    else:
        professor = ProfessorProfile.objects.filter(name__iexact=target).first()
        if not professor:
            return error('No professor profile with that exact name was found.')
        if professor.claimed_by_id:
            return error('This profile has already been claimed.')
    claim = ProfileClaim.objects.create(claimant=request.user, claim_type=claim_type, target_label=target,
                                        professor=professor, lab=lab, institution=data['institution'].strip(),
                                        university_email=email, token=new_token())
    send_mail('ResearchNest profile claim', f'Your claim verification code is: {claim.token}', None, [email], fail_silently=True)
    audit(request.user, f'Profile claim requested · {target}')
    result = claim_payload(claim)
    if settings.SHOW_VERIFICATION_CODES:
        result['demoToken'] = claim.token
    return ok(result)


def domain_matches(claim):
    domain = claim.university_email.split('@')[-1]
    uni = None
    if claim.professor and claim.professor.university:
        uni = claim.professor.university
    elif claim.lab and claim.lab.university:
        uni = claim.lab.university
    site = urlparse(uni.website).netloc.lower() if uni and uni.website else ''
    site = site[4:] if site.startswith('www.') else site
    return bool(site) and (domain == site or domain.endswith('.' + site))


def approve_claim(claim, by=None):
    claim.status = 'Approved'
    claim.reviewed_by = by
    claim.save()
    user = claim.claimant
    if claim.professor:
        claim.professor.claimed_by = user
        claim.professor.source = 'Verified owner'
        claim.professor.save()
        grant_role(user, 'professor', by=by)
    if claim.lab:
        LabMembership.objects.update_or_create(lab=claim.lab, user=user, defaults={'verified_at': timezone.now(), 'active': True})
        grant_role(user, 'lab_member', by=by)
    notify(user, 'Your profile claim was approved', claim.target_label, 'Community edit')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def verify_claim(request):
    claim = ProfileClaim.objects.filter(claimant=request.user, token=(request.data.get('token') or '').strip(),
                                        status='Verification email sent').first()
    if not claim:
        return error('This verification code is not valid.')
    if domain_matches(claim):
        approve_claim(claim)
        audit(request.user, f'Profile claim auto-approved (domain match) · {claim.target_label}')
    else:
        claim.status = 'Manual review'
        claim.save(update_fields=['status'])
        audit(request.user, f'Profile claim sent for manual review · {claim.target_label}')
    return ok(claim_payload(claim))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def claim_decision(request, claim_id):
    if not request.user.has_role('admin'):
        return forbidden('Only an administrator may review claims.')
    claim = ProfileClaim.objects.filter(id=claim_id).first()
    if not claim or claim.status not in ('Manual review', 'Verification email sent'):
        return error('This claim is not waiting for review.', 404)
    if request.data.get('status') == 'Approved':
        approve_claim(claim, by=request.user)
    else:
        claim.status = 'Rejected'
        claim.reviewed_by = request.user
        claim.save()
        notify(claim.claimant, 'Your profile claim was rejected', claim.target_label, 'Community edit')
    audit(request.user, f'Profile claim {claim.status.lower()} · {claim.target_label}')
    return ok(claim_payload(claim))
