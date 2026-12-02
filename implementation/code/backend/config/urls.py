from django.contrib import admin
from django.urls import include, path, re_path

from academics import views as academics
from accounts import views as accounts
from applications import views as applications
from claims import views as claims
from community import views as community
from imports import views as imports
from notifications import views as notifications
from social import views as social

from .views import bootstrap, health, spa

api = [
    path('health', health),
    path('bootstrap', bootstrap),
    # accounts
    path('auth/register', accounts.register),
    path('auth/verify-email', accounts.verify_email),
    path('auth/login', accounts.login_view),
    path('auth/logout', accounts.logout_view),
    path('auth/me', accounts.me),
    path('auth/password-reset', accounts.password_reset),
    path('account', accounts.delete_account),
    path('student-profile', accounts.student_profile),
    path('settings/notifications', accounts.notification_settings),
    path('admin/users/<int:user_id>', accounts.change_roles),
    # academics
    path('records', academics.records),
    path('shortlist/<int:professor_id>', academics.shortlist_item),
    path('labs', academics.create_lab),
    # applications
    path('applications', applications.application_list),
    path('applications/<int:app_id>', applications.application_detail),
    path('applications/<int:app_id>/tasks', applications.add_task),
    path('tasks/<int:task_id>', applications.task_detail),
    # community
    path('labs/<int:lab_id>/questions', community.ask_question),
    path('labs/<int:lab_id>/questions/<int:question_id>/answers', community.answer_question),
    path('answers/<int:answer_id>/upvote', community.upvote),
    path('reports', community.report),
    path('admin/reports/<int:report_id>', community.report_decision),
    # claims and edits
    path('edits', claims.suggest_edit),
    path('edits/<int:edit_id>/decision', claims.edit_decision),
    path('edits/<int:edit_id>/rollback', claims.edit_rollback),
    path('claims', claims.create_claim),
    path('claims/verify-email', claims.verify_claim),
    path('admin/claims/<int:claim_id>', claims.claim_decision),
    # social
    path('posts', social.posts),
    path('posts/<int:post_id>', social.post_detail),
    path('posts/<int:post_id>/like', social.like_post),
    path('follows', social.follows),
    path('messages', social.messages),
    path('users/<int:user_id>/block', social.block_user),
    # notifications
    path('notifications', notifications.notification_list),
    path('notifications/read-all', notifications.mark_all_read),
    path('notifications/<int:notification_id>', notifications.mark_read),
    # imports
    path('admin/import-jobs', imports.import_jobs),
]

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/', include(api)),
    re_path(r'^(?!api/|django-admin/|static/).*$', spa),
]
