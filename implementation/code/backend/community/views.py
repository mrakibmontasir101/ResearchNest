from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from academics.models import Lab
from accounts.models import audit
from config.apiutil import error, forbidden, ok
from config.records import LAB_OFFSET
from notifications.models import notify

from .models import Answer, AnswerVote, ContentReport, Question

HIDE_THRESHOLD = 3  # distinct reporters before content is hidden (FR-MOD-04)


def can_answer(user, lab):
    if user.has_role('admin'):
        return True
    if lab.memberships.filter(user=user, active=True).exists():
        return True
    owned = getattr(user, 'claimed_professor', None)
    return bool(owned and lab.professors.filter(id=owned.id).exists())


def questions_payload(user):
    voted = set(AnswerVote.objects.filter(user=user).values_list('answer_id', flat=True)) if user.is_authenticated else set()
    result = []
    qs = Question.objects.filter(status='Visible').select_related('author').prefetch_related('answers__author', 'answers__votes')
    for q in qs:
        result.append({
            'id': q.id, 'labId': LAB_OFFSET + q.lab_id, 'author': q.author.display_name, 'body': q.body,
            'answers': [{'id': a.id, 'author': a.author.display_name, 'verified': a.verified, 'body': a.body,
                         'votes': a.votes.count(), 'voted': a.id in voted}
                        for a in q.answers.all() if a.status == 'Visible'],
        })
    return result


def answerable_labs(user):
    return [LAB_OFFSET + lab.id for lab in Lab.objects.all() if can_answer(user, lab)]


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def ask_question(request, lab_id):
    lab = Lab.objects.filter(id=int(lab_id) - LAB_OFFSET).first()
    body = (request.data.get('body') or '').strip()
    if not lab:
        return error('This lab was not found.', 404)
    if not body:
        return error('Write a question first.')
    Question.objects.create(lab=lab, author=request.user, body=body)
    return ok(questions_payload(request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def answer_question(request, lab_id, question_id):
    question = Question.objects.filter(id=question_id, lab_id=int(lab_id) - LAB_OFFSET).select_related('lab', 'author').first()
    if not question:
        return error('Question not found.', 404)
    if not can_answer(request.user, question.lab):
        return forbidden('Only verified current lab members can answer this lab’s questions.')
    body = (request.data.get('body') or '').strip()
    if not body:
        return error('Write an answer first.')
    Answer.objects.create(question=question, author=request.user, body=body, verified=True)
    if question.author_id != request.user.id:
        notify(question.author, 'Your lab question received an answer', f'{question.lab.name} · {body[:120]}', 'Lab Q&A')
    return ok(questions_payload(request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def upvote(request, answer_id):
    answer = Answer.objects.filter(id=answer_id).first()
    if not answer:
        return error('Answer not found.', 404)
    _, created = AnswerVote.objects.get_or_create(answer=answer, user=request.user)
    if not created:
        return error('You have already upvoted this answer.', 409)
    return ok(questions_payload(request.user))


def set_hidden(target_type, target_id, hidden):
    from config.records import clear_records_cache
    from social.models import Post
    clear_records_cache()
    if target_type == 'post':
        Post.objects.filter(id=target_id).update(hidden=hidden)
    elif target_type == 'answer':
        Answer.objects.filter(id=target_id).update(status='Hidden' if hidden else 'Visible')
    elif target_type == 'question':
        Question.objects.filter(id=target_id).update(status='Hidden' if hidden else 'Visible')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def report(request):
    data = request.data
    target_type = (data.get('targetType') or 'other').lower()
    target_id = data.get('targetId')
    label = (data.get('target') or target_type).strip()[:255]
    if ContentReport.objects.filter(reporter=request.user, target_type=target_type, target_id=target_id, target_label=label).exists():
        return error('You have already reported this content.', 409)
    ContentReport.objects.create(reporter=request.user, target_type=target_type, target_id=target_id, target_label=label,
                                 reason=(data.get('reason') or 'Other')[:100], details=data.get('details') or '')
    if target_id:
        reporters = ContentReport.objects.filter(target_type=target_type, target_id=target_id).values('reporter').distinct().count()
        if reporters >= HIDE_THRESHOLD:
            set_hidden(target_type, target_id, True)
            ContentReport.objects.filter(target_type=target_type, target_id=target_id).update(status='Hidden pending review')
            audit(None, f'Content hidden after {HIDE_THRESHOLD} distinct reports · {label}')
    return ok({'detail': 'Report submitted for administrator review.'})


def reports_payload():
    groups = {}
    for r in ContentReport.objects.all():
        key = (r.target_type, r.target_id, r.target_label)
        g = groups.setdefault(key, {'id': r.id, 'target': r.target_label, 'reason': r.reason, 'reporters': set(), 'state': r.status})
        g['reporters'].add(r.reporter_id)
    return [{**g, 'reporters': len(g['reporters'])} for g in groups.values()]


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def report_decision(request, report_id):
    if not request.user.has_role('admin'):
        return forbidden('Only an administrator may review reports.')
    r = ContentReport.objects.filter(id=report_id).first()
    if not r:
        return error('Report not found.', 404)
    action = request.data.get('action')
    group = ContentReport.objects.filter(target_type=r.target_type, target_id=r.target_id, target_label=r.target_label)
    if action == 'restore':
        set_hidden(r.target_type, r.target_id, False)
        group.update(status='Restored after review')
    elif action == 'hide':
        set_hidden(r.target_type, r.target_id, True)
        group.update(status='Removed')
    else:
        group.update(status='Resolved')
    audit(request.user, f'Report {action or "resolved"} · {r.target_label}')
    return ok(reports_payload())
