# ResearchNest backend

Django 5 + Django REST Framework + PostgreSQL, organised as a modular monolith:

| App | Responsibility |
|---|---|
| accounts | Users, email verification, roles, student profile, settings, audit log, admin user management |
| academics | Universities, professors, papers, labs, lab membership, shortlist, search records and match score |
| applications | Private application tracker and tasks |
| community | Lab Q&A, answer votes, content reports (3 distinct reports hide content) |
| claims | Profile claims, community edit suggestions, edit history and rollback, trusted-editor rule |
| social | Posts (positions, lab news, seeking), likes, follows, direct messages, blocking |
| notifications | In-app notifications and deadline reminders, respecting user preferences |
| imports | OpenAlex import service, import jobs |

## Run locally (Windows)

```
cd implementation\code\backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          (then put your PostgreSQL password in .env)
python manage.py migrate
python manage.py createsuperuser
python manage.py import_openalex
python manage.py runserver
```

`import_openalex` loads real professors, universities and papers from OpenAlex (free, takes about a minute).
Options: `--keywords "federated learning,bioinformatics" --countries KR,JP --per-keyword 25`.

Django admin: http://127.0.0.1:8000/django-admin/ · Health check: http://127.0.0.1:8000/api/health

## Tests

```
python manage.py test
```

`accounts/tests.py` runs the main workflows end to end (import, sign-up and verification, matching,
tracker privacy, five-student reply statistics, profile claims, lab Q&A, posts, messages, edits, reports).

## Email

No email server is configured. Emails are printed in the server log, and with `SHOW_VERIFICATION_CODES=True`
(default) the verification code is also shown on screen so the flow can be demonstrated.
