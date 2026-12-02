"""End-to-end API tests for the main ResearchNest workflows.

OpenAlex is replaced by a small sample response in the same format, so the
tests run without internet access.
"""
from unittest import mock

from django.test import TestCase

from academics.models import Lab, ProfessorProfile, University
from accounts.models import User
from imports.openalex import run_import

SAMPLE_WORKS = {'results': [
    {
        'id': 'https://openalex.org/W1', 'display_name': 'Federated learning for edge devices', 'doi': 'https://doi.org/10.1/x',
        'publication_date': '2024-05-01', 'cited_by_count': 120, 'type': 'article',
        'authorships': [
            {'author_position': 'first', 'author': {'id': 'https://openalex.org/A9', 'display_name': 'Student One'}, 'institutions': []},
            {'author_position': 'last', 'author': {'id': 'https://openalex.org/A1', 'display_name': 'Jane Kim'},
             'institutions': [{'id': 'https://openalex.org/I1', 'display_name': 'Korea Advanced Institute of Science and Technology', 'country_code': 'KR', 'type': 'education'}]},
        ],
        'topics': [{'display_name': 'Privacy-Preserving Technologies'}],
        'primary_topic': {'field': {'display_name': 'Computer Science'}},
        'primary_location': {'landing_page_url': 'https://example.org/paper1'},
        'abstract_inverted_index': {'Federated': [0], 'learning': [1], 'works': [2]},
    },
]}
SAMPLE_AUTHORS = {'results': [{'id': 'https://openalex.org/A1', 'works_count': 85, 'cited_by_count': 4200}]}


def fake_fetch(path, params):
    return SAMPLE_WORKS if path == '/works' else SAMPLE_AUTHORS


class WorkflowTests(TestCase):
    def setUp(self):
        with mock.patch('imports.openalex.fetch', fake_fetch):
            self.job = run_import(['federated learning'], ['KR'])
        self.prof = ProfessorProfile.objects.get(openalex_author_id='A1')

    def signup(self, email, name='Test User', password='Strong-pass-123'):
        r = self.client.post('/api/auth/register', {'email': email, 'password': password, 'name': name}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        r = self.client.post('/api/auth/verify-email', {'token': r.json()['demoToken']}, content_type='application/json')
        self.assertEqual(r.status_code, 200)
        return User.objects.get(email=email)

    def post(self, url, data=None):
        return self.client.post(url, data or {}, content_type='application/json')

    def patch(self, url, data):
        return self.client.patch(url, data, content_type='application/json')

    def test_import_creates_professor_university_and_paper(self):
        self.assertEqual(self.job.status, 'Completed')
        self.assertEqual(self.prof.university.country, 'South Korea')
        self.assertEqual(self.prof.works_count, 85)
        self.assertEqual(self.prof.papers.first().abstract, 'Federated learning works')

    def test_login_requires_verified_email(self):
        self.client.post('/api/auth/register', {'email': 'a@x.com', 'password': 'Strong-pass-123'}, content_type='application/json')
        r = self.post('/api/auth/login', {'email': 'a@x.com', 'password': 'Strong-pass-123'})
        self.assertEqual(r.status_code, 403)

    def test_search_match_and_tracker_privacy(self):
        self.signup('s1@x.com')
        self.patch('/api/student-profile', {'interests': 'Federated learning, Robotics'})
        boot = self.client.get('/api/bootstrap').json()
        prof = next(r for r in boot['records'] if r['type'] == 'Professor')
        self.assertGreater(prof['match'], 50)
        self.assertIn('Federated learning', prof['why'])
        r = self.post('/api/applications', {'professorId': self.prof.id})
        app_id = r.json()[0]['id']
        self.patch(f'/api/applications/{app_id}', {'status': 'Replied', 'notes': 'secret'})
        self.post(f'/api/applications/{app_id}/tasks', {'title': 'Send CV', 'due': '2026-12-02'})
        self.client.post('/api/auth/logout')
        self.signup('s2@x.com')
        self.assertEqual(self.patch(f'/api/applications/{app_id}', {'notes': 'hack'}).status_code, 404)
        self.assertEqual(self.client.get('/api/bootstrap').json()['applications'], [])

    def test_reply_stats_need_five_students(self):
        for i in range(5):
            self.signup(f'r{i}@x.com')
            a = self.post('/api/applications', {'professorId': self.prof.id}).json()[0]
            self.patch(f"/api/applications/{a['id']}", {'status': 'Replied' if i < 4 else 'Emailed'})
            rec = next(r for r in self.client.get('/api/bootstrap').json()['records'] if r['id'] == self.prof.id)
            self.client.post('/api/auth/logout')
        self.assertEqual(rec['replyReports'], 5)
        self.assertEqual(rec['replyRate'], 80)

    def test_claim_lab_qa_and_position_post(self):
        prof_user = self.signup('jane@kaist.ac.kr', 'Jane Kim')
        University.objects.filter(id=self.prof.university_id).update(website='https://www.kaist.ac.kr')
        c = self.post('/api/claims', {'type': 'Professor profile', 'target': 'Jane Kim', 'institution': 'KAIST', 'universityEmail': 'jane@kaist.ac.kr'}).json()
        r = self.post('/api/claims/verify-email', {'token': c['demoToken']})
        self.assertEqual(r.json()['status'], 'Approved')  # email domain matches the university website
        self.assertTrue(prof_user.has_role('professor'))
        self.assertEqual(self.post('/api/labs', {'name': 'Edge AI Lab', 'areas': 'Federated learning'}).status_code, 200)
        lab_rid = 100000 + Lab.objects.get(name='Edge AI Lab').id
        r = self.post('/api/posts', {'type': 'Position', 'title': 'PhD in federated learning', 'body': 'Funded PhD',
                                     'degree': 'PhD', 'area': 'Federated learning', 'funding': 'Full', 'requirements': 'ML',
                                     'deadline': '2027-01-15', 'howToApply': 'Email CV'})
        self.assertEqual(r.status_code, 200, r.content)
        self.client.post('/api/auth/logout')

        student = self.signup('stud@x.com', 'Mina Park')
        self.patch('/api/student-profile', {'interests': 'Federated learning'})
        self.post('/api/follows', {'target': 'Jane Kim'})
        q = self.post(f'/api/labs/{lab_rid}/questions', {'body': 'Do you take international students?'}).json()[0]
        self.assertEqual(self.post(f"/api/labs/{lab_rid}/questions/{q['id']}/answers", {'body': 'me'}).status_code, 403)
        r = self.post('/api/posts', {'type': 'Position', 'title': 'x', 'body': 'y'})
        self.assertEqual(r.status_code, 403)
        self.client.post('/api/auth/logout')

        self.post('/api/auth/login', {'email': 'jane@kaist.ac.kr', 'password': 'Strong-pass-123'})
        r = self.post(f"/api/labs/{lab_rid}/questions/{q['id']}/answers", {'body': 'Yes, we do.'})
        self.assertEqual(r.status_code, 200)
        r = self.post('/api/messages', {'recipientEmail': 'stud@x.com', 'body': 'Welcome!'})
        self.assertEqual(len(r.json()[0]['messages']), 1)
        kinds = {n.kind for n in student.notifications.all()}
        self.assertIn('Lab Q&A', kinds)
        self.assertIn('Message', kinds)

    def test_edit_suggestion_and_admin_approval(self):
        admin = User.objects.create_superuser('admin', 'admin@x.com', 'Strong-pass-123', email_verified=True)
        self.signup('ed@x.com')
        r = self.post('/api/edits', {'entity': 'Jane Kim', 'field': 'Recruiting status', 'value': 'Recruiting', 'sourceUrl': 'https://example.org'})
        edit = r.json()[0]
        self.assertEqual(edit['status'], 'Pending')
        self.assertEqual(self.post(f"/api/edits/{edit['id']}/decision", {'status': 'Approved'}).status_code, 403)
        self.client.post('/api/auth/logout')
        self.post('/api/auth/login', {'email': 'admin@x.com', 'password': 'Strong-pass-123'})
        self.post(f"/api/edits/{edit['id']}/decision", {'status': 'Approved'})
        self.prof.refresh_from_db()
        self.assertEqual(self.prof.recruiting_state, 'Recruiting')
        self.assertEqual(self.prof.source, 'Community edit')
        boot = self.client.get('/api/bootstrap').json()
        self.assertIsNotNone(boot['admin'])

    def test_three_reports_hide_a_post(self):
        self.signup('p@x.com')
        post = self.post('/api/posts', {'type': 'Seeking', 'title': 'Looking for a lab', 'body': 'Hi'}).json()[0]
        for i in range(3):
            self.client.post('/api/auth/logout')
            self.signup(f'rep{i}@x.com')
            self.post('/api/reports', {'targetType': 'post', 'targetId': post['id'], 'target': 'Post', 'reason': 'Spam'})
        self.assertEqual(self.client.get('/api/posts').json(), [])
