"""OpenAlex import service (FR-DAT-01 to FR-DAT-06).

Strategy: search recent works for each keyword (optionally limited to countries).
The last author of a paper is usually the supervising professor, so last authors
become professor profiles, linked to their institution and to the paper.
Existing records are updated in place, so a failed import never deletes data.
"""
import datetime
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from academics.models import Paper, ProfessorProfile, University

from .models import ImportJob

API = 'https://api.openalex.org'

COUNTRY_NAMES = {
    'KR': 'South Korea', 'JP': 'Japan', 'CN': 'China', 'US': 'United States', 'GB': 'United Kingdom',
    'DE': 'Germany', 'FR': 'France', 'SE': 'Sweden', 'NL': 'Netherlands', 'CH': 'Switzerland',
    'SG': 'Singapore', 'AU': 'Australia', 'CA': 'Canada', 'IT': 'Italy', 'ES': 'Spain', 'FI': 'Finland',
    'DK': 'Denmark', 'NO': 'Norway', 'BE': 'Belgium', 'AT': 'Austria', 'IN': 'India', 'BD': 'Bangladesh',
    'TW': 'Taiwan', 'HK': 'Hong Kong', 'IE': 'Ireland', 'NZ': 'New Zealand', 'PT': 'Portugal',
    'IL': 'Israel', 'SA': 'Saudi Arabia', 'AE': 'United Arab Emirates', 'MY': 'Malaysia', 'BR': 'Brazil',
}

DEFAULT_KEYWORDS = [
    'federated learning', 'intrusion detection', 'graph neural network', 'explainable artificial intelligence',
    'large language model', 'medical image segmentation', 'bioinformatics', 'solar power forecasting',
]
DEFAULT_COUNTRIES = ['KR', 'JP', 'SE', 'DE', 'SG', 'US']


def short_id(url):
    return (url or '').rstrip('/').split('/')[-1]


def abstract_from_index(index):
    if not index:
        return ''
    positions = []
    for word, places in index.items():
        for place in places:
            positions.append((place, word))
    return ' '.join(word for _, word in sorted(positions))[:3000]


def fetch(path, params):
    params = dict(params)
    if getattr(settings, 'OPENALEX_API_KEY', ''):
        params['api_key'] = settings.OPENALEX_API_KEY
    if getattr(settings, 'OPENALEX_MAILTO', ''):
        params['mailto'] = settings.OPENALEX_MAILTO
    url = f'{API}{path}?{urllib.parse.urlencode(params)}'
    last_error = None
    for attempt in range(3):  # retry on rate limits and temporary errors (FR-DAT-05)
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'ResearchNest/1.0 (student project)'})
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise
        except urllib.error.URLError as error:
            last_error = error
            time.sleep(2)
    raise last_error


def upsert_university(inst):
    oa_id = short_id(inst.get('id'))
    if not oa_id:
        return None
    code = (inst.get('country_code') or '').upper()
    uni, _ = University.objects.update_or_create(
        openalex_id=oa_id,
        defaults={
            'name': inst.get('display_name') or 'Unknown institution',
            'country': COUNTRY_NAMES.get(code, code),
            'institution_type': inst.get('type') or '',
        },
    )
    return uni


def import_work(work, keyword):
    """Store one work, its last author as a professor, and their institution. Returns 1 if stored."""
    authorships = work.get('authorships') or []
    if not authorships:
        return 0
    last = next((a for a in authorships if a.get('author_position') == 'last'), authorships[-1])
    author = last.get('author') or {}
    institutions = last.get('institutions') or []
    if not author.get('id') or not institutions:
        return 0

    university = upsert_university(institutions[0])
    topics = [t.get('display_name') for t in (work.get('topics') or [])[:3] if t.get('display_name')]
    primary = work.get('primary_topic') or {}
    field = ((primary.get('field') or {}).get('display_name')) or ''

    professor, created = ProfessorProfile.objects.get_or_create(
        openalex_author_id=short_id(author['id']),
        defaults={'name': author.get('display_name') or 'Unknown author', 'university': university, 'field': field},
    )
    if not created and professor.source == 'Imported':
        professor.university = professor.university or university
        professor.field = professor.field or field
    merged = list(dict.fromkeys((professor.topics or []) + [keyword.title()] + topics))[:8]
    professor.topics = merged
    professor.save()

    date = None
    if work.get('publication_date'):
        try:
            date = datetime.date.fromisoformat(work['publication_date'])
        except ValueError:
            date = None
    location = work.get('primary_location') or {}
    paper, _ = Paper.objects.update_or_create(
        openalex_work_id=short_id(work.get('id')),
        defaults={
            'title': work.get('display_name') or work.get('title') or 'Untitled work',
            'doi': work.get('doi') or '',
            'publication_date': date,
            'citation_count': work.get('cited_by_count') or 0,
            'landing_url': (location.get('landing_page_url') or work.get('doi') or work.get('id') or '')[:500],
            'abstract': abstract_from_index(work.get('abstract_inverted_index')),
            'topics': topics,
            'work_type': work.get('type') or '',
            'university': university,
        },
    )
    paper.professors.add(professor)
    return 1


def refresh_author_stats(professor_ids):
    """Fetch works/citation counts for imported authors, 50 ids per request."""
    ids = list(professor_ids)
    for start in range(0, len(ids), 50):
        chunk = ids[start:start + 50]
        data = fetch('/authors', {
            'filter': 'openalex:' + '|'.join(chunk), 'per_page': 50,
            'select': 'id,works_count,cited_by_count',
        })
        for row in data.get('results', []):
            ProfessorProfile.objects.filter(openalex_author_id=short_id(row.get('id')), source='Imported').update(
                works_count=row.get('works_count') or 0, cited_by_count=row.get('cited_by_count') or 0)


def run_import(keywords=None, countries=None, per_keyword=25, user=None):
    keywords = [k.strip() for k in (keywords or DEFAULT_KEYWORDS) if k.strip()]
    countries = [c.strip().upper() for c in (countries or DEFAULT_COUNTRIES) if c.strip()]
    job = ImportJob.objects.create(
        started_by=user if user and user.is_authenticated else None,
        scope=f"Works + last authors · {', '.join(keywords)} · {', '.join(countries) or 'all countries'}",
        status='Running',
    )
    processed, errors, author_ids = 0, 0, set()
    year = timezone.now().year - 4
    for keyword in keywords:
        filters = [f'publication_year:>{year}', 'type:article']
        if countries:
            filters.append('authorships.institutions.country_code:' + '|'.join(c.lower() for c in countries))
        try:
            data = fetch('/works', {
                'search': keyword, 'filter': ','.join(filters), 'sort': 'cited_by_count:desc',
                'per_page': per_keyword,
                'select': 'id,display_name,doi,publication_date,cited_by_count,type,authorships,topics,primary_topic,primary_location,abstract_inverted_index',
            })
            for work in data.get('results', []):
                try:
                    with transaction.atomic():
                        if import_work(work, keyword):
                            processed += 1
                            last = [a for a in work['authorships'] if a.get('author_position') == 'last'] or work['authorships'][-1:]
                            author_ids.add(short_id(last[0]['author']['id']))
                except Exception:
                    errors += 1
        except Exception as error:  # keep last known good data; record a safe summary only
            errors += 1
            job.summary += f'"{keyword}" failed ({type(error).__name__}). '
    try:
        refresh_author_stats(author_ids)
    except Exception as error:
        job.summary += f'Author statistics refresh failed ({type(error).__name__}). '
    job.processed = processed
    job.errors = errors
    job.status = 'Completed' if errors == 0 else ('Partial' if processed else 'Failed')
    job.summary = (job.summary or 'Scoped records refreshed successfully.').strip()
    job.finished_at = timezone.now()
    job.save()
    from config.records import clear_records_cache
    clear_records_cache()
    return job
