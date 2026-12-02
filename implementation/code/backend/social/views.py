import datetime

from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

from accounts.models import StudentProfile, User
from config.apiutil import error, forbidden, ok
from config.records import POSITION_OFFSET, ago, fmt_date, words
from notifications.models import notify

from .models import DirectMessage, Follow, Post, PostLike, UserBlock


def author_role(user):
    owned = getattr(user, 'claimed_professor', None)
    if owned:
        return f'Verified professor · {owned.university.name if owned.university else "ResearchNest"}'
    membership = user.lab_memberships.filter(active=True).select_related('lab').first()
    if membership:
        return f'Verified lab member · {membership.lab.name}'
    return 'Student · ResearchNest member'


def post_payload(post, user, followed, liked):
    return {
        'id': post.id, 'author': post.author.display_name, 'authorId': post.author_id, 'role': author_role(post.author), 'type': post.post_type,
        'title': post.title, 'body': post.body, 'tags': post.tags, 'posted': ago(post.posted_at), 'status': post.status,
        'degree': post.degree, 'area': post.research_area, 'funding': post.funding, 'requirements': post.requirements,
        'deadline': fmt_date(post.deadline), 'howToApply': post.how_to_apply,
        'following': post.author.display_name in followed, 'likes': post.likes.count(), 'liked': post.id in liked,
        'recordId': POSITION_OFFSET + post.id if post.post_type == 'Position' else None, 'mine': post.author_id == user.id,
    }


def posts_payload(user):
    followed = set(Follow.objects.filter(follower=user).values_list('target_label', flat=True))
    liked = set(PostLike.objects.filter(user=user).values_list('post_id', flat=True))
    qs = Post.objects.filter(hidden=False).select_related('author').prefetch_related('likes')[:100]
    return [post_payload(p, user, followed, liked) for p in qs]


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def posts(request):
    if request.method == 'GET':
        return ok(posts_payload(request.user))
    user, data = request.user, request.data
    kind = data.get('type')
    if kind in ('Position', 'Lab news') and not (user.has_role('professor') or user.has_role('lab_member') or user.has_role('admin')):
        return forbidden('Only verified professors or verified lab members can publish positions and lab news.')
    if kind not in ('Position', 'Lab news', 'Seeking'):
        return error('Unknown post type.')
    title, body = (data.get('title') or '').strip(), (data.get('body') or '').strip()
    if not title or not body:
        return error('A post title and description are required.')
    required = ['degree', 'area', 'funding', 'requirements', 'deadline', 'howToApply']
    if kind == 'Position' and any(not str(data.get(k) or '').strip() for k in required):
        return error('Complete all required position fields before publishing.')  # FR-SOC-02
    deadline = None
    if data.get('deadline'):
        try:
            deadline = datetime.date.fromisoformat(str(data['deadline'])[:10])
        except ValueError:
            return error('The deadline is not a valid date.')
    lab = None
    owned = getattr(user, 'claimed_professor', None)
    if owned:
        lab = owned.labs.first()
    if not lab:
        m = user.lab_memberships.filter(active=True).first()
        lab = m.lab if m else None
    tags = [t for t in [data.get('degree') if kind == 'Position' else '', data.get('area'), data.get('funding') and 'Funding available'] if t]
    post = Post.objects.create(author=user, lab=lab, post_type=kind, title=title[:255], body=body, tags=tags,
                               research_area=data.get('area') or '', degree=data.get('degree') or '',
                               funding=data.get('funding') or '', requirements=data.get('requirements') or '',
                               deadline=deadline, how_to_apply=data.get('howToApply') or '')
    # Followers of the author or the lab are notified (FR-NOT-02).
    labels = [user.display_name] + ([lab.name] if lab else [])
    for f in Follow.objects.filter(target_label__in=labels).select_related('follower'):
        if f.follower_id != user.id:
            notify(f.follower, f'New post from {f.target_label}', title, 'Followed profile')
    # Students whose interests match a new position are notified (FR-NOT-01).
    if kind == 'Position':
        post_words = words(title + ' ' + body + ' ' + (data.get('area') or ''))
        for profile in StudentProfile.objects.exclude(user=user).select_related('user'):
            if any(words(i) & post_words for i in profile.interest_list()):
                notify(profile.user, 'A new position matches your interests', title, 'Matching position')
    return ok(posts_payload(user))


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def post_detail(request, post_id):
    post = Post.objects.filter(id=post_id, author=request.user).first()
    if not post:
        return error('Post not found.', 404)
    if request.data.get('status') in ('Open', 'Closed'):
        post.status = request.data['status']
        post.save(update_fields=['status'])
    return ok(posts_payload(request.user))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def like_post(request, post_id):
    post = Post.objects.filter(id=post_id).first()
    if not post:
        return error('Post not found.', 404)
    like = PostLike.objects.filter(post=post, user=request.user)
    if like.exists():
        like.delete()
    else:
        PostLike.objects.create(post=post, user=request.user)
    return ok(posts_payload(request.user))


@api_view(['POST', 'DELETE'])
@permission_classes([IsAuthenticated])
def follows(request):
    label = (request.data.get('target') or '').strip()
    if not label:
        return error('Choose who to follow.')
    if request.method == 'POST':
        Follow.objects.get_or_create(follower=request.user, target_label=label,
                                     defaults={'target_type': request.data.get('targetType') or 'Profile'})
    else:
        Follow.objects.filter(follower=request.user, target_label=label).delete()
    return ok(list(Follow.objects.filter(follower=request.user).values_list('target_label', flat=True)))


def blocked_between(a, b):
    return UserBlock.objects.filter(Q(blocker=a, blocked=b) | Q(blocker=b, blocked=a)).exists()


def conversations_payload(user):
    msgs = DirectMessage.objects.filter(Q(sender=user) | Q(recipient=user)).select_related('sender', 'recipient')
    threads = {}
    for m in msgs:
        other = m.recipient if m.sender_id == user.id else m.sender
        t = threads.setdefault(other.id, {'id': other.id, 'name': other.display_name, 'detail': author_role(other),
                                          'initial': ''.join(p[0] for p in other.display_name.split()[:2]).upper(),
                                          'blocked': False, 'messages': [], 'last': m.sent_at})
        t['messages'].append({'id': m.id, 'body': m.body, 'mine': m.sender_id == user.id, 'time': ago(m.sent_at)})
        t['last'] = m.sent_at
    my_blocks = set(UserBlock.objects.filter(blocker=user).values_list('blocked_id', flat=True))
    result = sorted(threads.values(), key=lambda t: t['last'], reverse=True)
    for t in result:
        t['blocked'] = t['id'] in my_blocks
        t.pop('last')
    DirectMessage.objects.filter(recipient=user, read_at=None).update(read_at=datetime.datetime.now(datetime.timezone.utc))
    return result


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def messages(request):
    if request.method == 'GET':
        return ok(conversations_payload(request.user))
    data = request.data
    recipient = None
    if data.get('recipientId'):
        recipient = User.objects.filter(id=data['recipientId'], is_active=True).first()
    elif data.get('recipientEmail'):
        recipient = User.objects.filter(email__iexact=data['recipientEmail'].strip(), is_active=True).first()
    if not recipient or recipient.id == request.user.id:
        return error('Recipient not found.', 404)
    body = (data.get('body') or '').strip()
    if not body:
        return error('Write a message first.')
    if blocked_between(request.user, recipient):
        return forbidden('Messaging is blocked between these accounts.')
    # A professor may turn off messages from people they do not follow (FR-SOC-11).
    if recipient.has_role('professor') and not recipient.get_settings().get('allowNonFollowers', True):
        if not Follow.objects.filter(follower=recipient, target_label=request.user.display_name).exists():
            return forbidden('This professor only accepts messages from people they follow.')
    DirectMessage.objects.create(sender=request.user, recipient=recipient, body=body)
    notify(recipient, f'New message from {request.user.display_name}', body[:120], 'Message')
    return ok(conversations_payload(request.user))


@api_view(['POST', 'DELETE'])
@permission_classes([IsAuthenticated])
def block_user(request, user_id):
    other = User.objects.filter(id=user_id).first()
    if not other:
        return error('User not found.', 404)
    if request.method == 'POST':
        UserBlock.objects.get_or_create(blocker=request.user, blocked=other)
    else:
        UserBlock.objects.filter(blocker=request.user, blocked=other).delete()
    return ok(conversations_payload(request.user))
