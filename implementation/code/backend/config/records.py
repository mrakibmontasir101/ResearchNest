"""Builds the JSON shapes the React frontend expects (RecordItem, Application, ...).

Record ids are offset by type so one numeric id space covers every entity.
"""
import re

from django.db.models import Count, Prefetch, Q
from django.core.cache import cache
from django.utils import timezone

from academics.models import Lab, Paper, ProfessorProfile, University
from applications.models import ApplicationEntry
from social.models import Post

LAB_OFFSET, UNI_OFFSET, PAPER_OFFSET, POSITION_OFFSET = 100000, 200000, 300000, 400000
REPLIED = {'Replied', 'Interview', 'Accepted', 'Rejected'}
STOP = {'and', 'of', 'the', 'for', 'in', 'on', 'a', 'an', 'with', 'to', 'learning', 'based', 'using', 'systems', 'system'}


def fmt_date(value):
    if not value:
        return ''
    return value.strftime('%d %b %Y')


def iso(value):
    return value.isoformat() if value else ''


def ago(value):
    delta = timezone.now() - value
    if delta.days >= 2:
        return f'{delta.days} days ago'
    if delta.days == 1:
        return 'Yesterday'
    hours = delta.seconds // 3600
    if hours >= 1:
        return f'{hours} hour{"s" if hours > 1 else ""} ago'
    minutes = delta.seconds // 60
    return f'{minutes} min ago' if minutes else 'Just now'


def words(text):
    return {w for w in re.findall(r'[a-z0-9]+', (text or '').lower()) if len(w) > 2 and w not in STOP}


class Matcher:
    """Explainable keyword-overlap match between a student's interests and a record (FR-SEA-03/04)."""

    def __init__(self, user):
        profile = getattr(user, 'student_profile', None) if user and user.is_authenticated else None
        self.interests = profile.interest_list() if profile else []
        self.interest_words = [(i, words(i)) for i in self.interests]

    def score(self, topics, text=''):
        if not self.interests:
            return 50, 'Add research interests to your student profile to get a personal match score.'
        haystack = words(' '.join(topics) + ' ' + text)
        hits = [name for name, ws in self.interest_words if ws and ws & haystack]
        if not hits:
            return 20, 'No direct overlap with your listed interests. It may still be related.'
        score = min(99, 40 + round(60 * len(hits) / len(self.interests)))
        return score, 'Matches your interests: ' + ', '.join(hits[:3]) + '.'


def match_terms(items):
    return [str(t) for t in items if t]


def reply_stats():
    """Anonymous aggregate reply rate per professor, only with 5+ distinct students (FR-APP-05/06)."""
    stats = {}
    rows = ApplicationEntry.objects.values('professor_id', 'status', 'student_id')
    per = {}
    for row in rows:
        per.setdefault(row['professor_id'], {})[row['student_id']] = row['status']
    for pid, students in per.items():
        total = len(students)
        replied = sum(1 for s in students.values() if s in REPLIED)
        stats[pid] = (total, round(100 * replied / total) if total else 0)
    return stats


def professor_record(p, matcher, stats, lab_lookup):
    score, why = 50, ''  # personal score is added later in build_records()
    match_on = (match_terms(p.topics), p.description or '')
    total, rate = stats.get(p.id, (0, 0))
    lab = lab_lookup.get(p.id)
    papers = sorted(p.papers.all(), key=lambda x: (x.publication_date or timezone.now().date().replace(year=1900)), reverse=True)
    description = p.description or (
        f"Researcher in {p.field or 'their field'}. Recent work covers {', '.join(p.topics[:4]) or 'several topics'}. "
        f"OpenAlex lists {p.works_count} works and {p.cited_by_count:,} citations."
    )
    return {
        'id': p.id, 'type': 'Professor', 'name': p.name,
        'subtitle': f"{'Verified professor' if p.claimed_by_id else 'Researcher'} · {p.field or 'Research'}",
        'university': p.university.name if p.university else 'Institution not known',
        'country': p.university.country if p.university else 'Unknown',
        'topics': p.topics or [], 'match': score, 'why': why, '_match_on': match_on, 'status': p.recruiting_state, 'source': p.source,
        'updated': fmt_date(p.updated_at), 'sourceId': p.openalex_author_id or f'RN-{p.id}', 'description': description,
        'papers': p.works_count or len(papers), 'citations': p.cited_by_count,
        'lab': lab.name if lab else '', 'labId': LAB_OFFSET + lab.id if lab else None,
        'website': f'https://openalex.org/{p.openalex_author_id}' if p.openalex_author_id else '',
        'replyReports': total, 'replyRate': rate if total >= 5 else None,
        'publications': [{
            'id': PAPER_OFFSET + x.id, 'title': x.title, 'year': x.publication_date.year if x.publication_date else '',
            'citations': x.citation_count, 'url': x.landing_url, 'sourceId': x.openalex_work_id or '',
        } for x in papers[:8]],
    }


def lab_record(lab, matcher):
    score, why = 50, ''  # personal score is added later in build_records()
    match_on = (match_terms(lab.research_areas), lab.description or '')
    members = [m.user.display_name for m in lab.memberships.all() if m.active]
    profs = [p.name for p in lab.professors.all()]
    return {
        'id': LAB_OFFSET + lab.id, 'type': 'Lab', 'name': lab.name,
        'subtitle': 'Research group', 'university': lab.university.name if lab.university else 'Institution not known',
        'country': lab.university.country if lab.university else 'Unknown', 'topics': lab.research_areas or [],
        'match': score, 'why': why, '_match_on': match_on, 'status': lab.recruiting_state, 'source': lab.source,
        'updated': fmt_date(lab.updated_at), 'sourceId': f'L-{lab.id}', 'description': lab.description or 'No description yet.',
        'lab': lab.name, 'labId': LAB_OFFSET + lab.id, 'funding': lab.funding_note, 'website': lab.website,
        'associated': list(dict.fromkeys(profs + members)),
    }


def university_record(u, matcher, topic_map, prof_names, lab_names):
    topics = topic_map.get(u.id, [])
    score, why = 50, ''  # personal score is added later in build_records()
    match_on = (match_terms(topics), u.name or '')
    return {
        'id': UNI_OFFSET + u.id, 'type': 'University', 'name': u.name,
        'subtitle': (u.institution_type or 'institution').capitalize(), 'university': u.name, 'country': u.country or 'Unknown',
        'topics': topics, 'match': score, 'why': why, '_match_on': match_on, 'status': 'Unknown', 'source': u.source,
        'updated': fmt_date(u.updated_at), 'sourceId': u.openalex_id or f'U-{u.id}',
        'description': f'{u.name} is a research institution in {u.country or "an unknown country"}. '
                       f'ResearchNest currently lists {len(prof_names.get(u.id, []))} researchers from this institution.',
        'website': u.website, 'associated': lab_names.get(u.id, []) + prof_names.get(u.id, [])[:12],
    }


def paper_record(x, matcher):
    score, why = 50, ''  # personal score is added later in build_records()
    match_on = (match_terms(x.topics), x.title or '')
    year = x.publication_date.year if x.publication_date else ''
    return {
        'id': PAPER_OFFSET + x.id, 'type': 'Paper', 'name': x.title,
        'subtitle': f"{(x.work_type or 'Work').capitalize()} · {year}",
        'university': x.university.name if x.university else 'Institution not known',
        'country': x.university.country if x.university else 'Unknown', 'topics': x.topics or [],
        'match': score, 'why': why, '_match_on': match_on, 'status': 'Unknown', 'source': 'Imported',
        'updated': fmt_date(x.imported_at), 'sourceId': x.openalex_work_id or f'W-{x.id}',
        'description': x.abstract or 'The source did not supply an abstract for this work.',
        'papers': 1, 'citations': x.citation_count, 'website': x.landing_url,
        'associated': [p.name for p in x.professors.all()],
    }


def position_record(post, matcher):
    score, why = 50, ''  # personal score is added later in build_records()
    match_on = (match_terms([post.research_area] + post.tags), post.title + ' ' + post.body or '')
    uni = None
    owned = getattr(post.author, 'claimed_professor', None)
    if post.lab and post.lab.university:
        uni = post.lab.university
    elif owned and owned.university:
        uni = owned.university
    return {
        'id': POSITION_OFFSET + post.id, 'type': 'Position', 'name': post.title,
        'subtitle': f"{post.degree or 'Graduate'} position · {post.funding or 'Funding not stated'}",
        'university': uni.name if uni else post.author.display_name, 'country': uni.country if uni else 'Unknown',
        'topics': [t for t in [post.research_area] if t] or post.tags[:3], 'match': score, 'why': why, '_match_on': match_on,
        'status': 'Recruiting' if post.status == 'Open' else 'Not recruiting', 'source': 'Verified owner',
        'updated': fmt_date(post.posted_at), 'sourceId': f'P-{post.id}', 'description': post.body,
        'degree': post.degree, 'funding': post.funding, 'deadline': fmt_date(post.deadline),
        'requirements': post.requirements, 'howToApply': post.how_to_apply, 'postDate': fmt_date(post.posted_at),
        'associated': [post.author.display_name],
    }


RECORDS_CACHE_KEY = 'records_base_v1'
RECORDS_CACHE_SECONDS = 300


def build_base_records():
    """All discoverable records without personal match scores. Expensive, so it is cached."""
    matcher = None
    stats = reply_stats()
    labs = list(Lab.objects.select_related('university').prefetch_related('professors', 'memberships__user'))
    lab_lookup = {}
    for lab in labs:
        for p in lab.professors.all():
            lab_lookup.setdefault(p.id, lab)
    profs = list(ProfessorProfile.objects.select_related('university').prefetch_related('papers'))
    records = [professor_record(p, matcher, stats, lab_lookup) for p in profs]
    records += [lab_record(lab, matcher) for lab in labs]

    topic_map, prof_names, lab_names = {}, {}, {}
    for p in profs:
        if p.university_id:
            prof_names.setdefault(p.university_id, []).append(p.name)
            bucket = topic_map.setdefault(p.university_id, [])
            for t in p.topics:
                if t not in bucket and len(bucket) < 6:
                    bucket.append(t)
    for lab in labs:
        if lab.university_id:
            lab_names.setdefault(lab.university_id, []).append(lab.name)
    records += [university_record(u, matcher, topic_map, prof_names, lab_names) for u in University.objects.all()]
    records += [paper_record(x, matcher) for x in Paper.objects.select_related('university').prefetch_related('professors')]
    posts = Post.objects.filter(post_type='Position', hidden=False).select_related('author', 'lab__university', 'author__claimed_professor__university')
    records += [position_record(p, matcher) for p in posts]
    return records


def clear_records_cache(*args, **kwargs):
    cache.delete(RECORDS_CACHE_KEY)


def build_records(user):
    """Cached base records plus this user's personal match score and explanation."""
    base = cache.get(RECORDS_CACHE_KEY)
    if base is None:
        base = build_base_records()
        cache.set(RECORDS_CACHE_KEY, base, RECORDS_CACHE_SECONDS)
    matcher = Matcher(user)
    result = []
    for record in base:
        item = {k: v for k, v in record.items() if k != '_match_on'}
        topics, text = record['_match_on']
        item['match'], item['why'] = matcher.score(topics, text)
        result.append(item)
    return result
