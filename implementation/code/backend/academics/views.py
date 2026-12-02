from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated

from config.apiutil import error, ok
from config.records import build_records

from .models import ProfessorProfile, SavedProfessor


@api_view(['GET'])
@permission_classes([AllowAny])
def records(request):
    """All discoverable records with optional server-side filters (FR-SEA-01/02/05)."""
    items = build_records(request.user)
    q = (request.GET.get('q') or '').strip().lower()
    kind = request.GET.get('type')
    if kind and kind != 'All':
        items = [r for r in items if r['type'] == kind]
    if q:
        items = [r for r in items if q in ' '.join([r['name'], r['subtitle'], r['university'], ' '.join(r['topics']), r['description']]).lower()]
    items.sort(key=lambda r: -r['match'])
    return ok(items)


@api_view(['POST', 'DELETE'])
@permission_classes([IsAuthenticated])
def shortlist_item(request, professor_id):
    professor = ProfessorProfile.objects.filter(id=professor_id).first()
    if not professor:
        return error('Professor not found.', 404)
    if request.method == 'POST':
        SavedProfessor.objects.get_or_create(user=request.user, professor=professor)
    else:
        SavedProfessor.objects.filter(user=request.user, professor=professor).delete()
    return ok(list(SavedProfessor.objects.filter(user=request.user).values_list('professor_id', flat=True)))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_lab(request):
    """A verified professor creates the page for their own lab (FR-LAB-01, FR-DAT-07)."""
    from django.utils import timezone

    from accounts.models import audit
    from config.apiutil import forbidden

    from .models import RECRUITING_CHOICES, Lab, LabMembership

    owned = getattr(request.user, 'claimed_professor', None)
    if not owned and not request.user.has_role('admin'):
        return forbidden('Only a verified professor can create a lab page.')
    name = (request.data.get('name') or '').strip()
    if not name:
        return error('The lab needs a name.')
    if Lab.objects.filter(name__iexact=name).exists():
        return error('A lab with this name already exists.')
    recruiting = request.data.get('recruiting') or 'Unknown'
    if recruiting not in {c for c, _ in RECRUITING_CHOICES}:
        recruiting = 'Unknown'
    lab = Lab.objects.create(
        name=name[:255], description=request.data.get('description') or '',
        research_areas=[t.strip() for t in (request.data.get('areas') or '').split(',') if t.strip()],
        recruiting_state=recruiting, funding_note=request.data.get('funding') or '',
        website=request.data.get('website') or '', university=owned.university if owned else None,
        source='Verified owner', last_verified_at=timezone.now())
    if owned:
        lab.professors.add(owned)
    LabMembership.objects.get_or_create(lab=lab, user=request.user, defaults={'membership_role': 'Principal investigator', 'verified_at': timezone.now()})
    audit(request.user, f'Lab created · {lab.name}')
    return ok({'id': lab.id})
