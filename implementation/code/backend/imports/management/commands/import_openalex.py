from django.core.management.base import BaseCommand

from academics.models import ProfessorProfile
from imports.openalex import DEFAULT_COUNTRIES, DEFAULT_KEYWORDS, run_import


class Command(BaseCommand):
    help = 'Import professors, universities and papers from OpenAlex.'

    def add_arguments(self, parser):
        parser.add_argument('--keywords', default=','.join(DEFAULT_KEYWORDS))
        parser.add_argument('--countries', default=','.join(DEFAULT_COUNTRIES))
        parser.add_argument('--per-keyword', type=int, default=25)
        parser.add_argument('--if-empty', action='store_true', help='Only run when no professors exist yet')

    def handle(self, *args, **options):
        if options['if_empty'] and ProfessorProfile.objects.exists():
            self.stdout.write('Data already present, skipping import.')
            return
        job = run_import(options['keywords'].split(','), options['countries'].split(','), options['per_keyword'])
        self.stdout.write(f'{job.status}: {job.processed} works processed, {job.errors} errors. {job.summary}')
