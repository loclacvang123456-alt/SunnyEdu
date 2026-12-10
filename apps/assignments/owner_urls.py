from django.urls import path
from . import owner_views

urlpatterns = [
    path("assignments/", owner_views.assignments, name="owner_api_assignments"),
    path("assignments/<uuid:assignment_id>/", owner_views.assignment_detail, name="owner_api_assignment_detail"),
    path("assignments/<uuid:assignment_id>/publish/", owner_views.assignment_publish, name="owner_api_assignment_publish"),
    path("assignments/<uuid:assignment_id>/extend/", owner_views.assignment_extend, name="owner_api_assignment_extend"),
    path("assignments/<uuid:assignment_id>/cancel/", owner_views.assignment_cancel, name="owner_api_assignment_cancel"),
    path("assignments/<uuid:assignment_id>/recipients/", owner_views.assignment_recipients, name="owner_api_assignment_recipients"),
    path("assignments/<uuid:assignment_id>/release-answers/", owner_views.assignment_release_answers, name="owner_api_assignment_release_answers"),
    path("recipients/<uuid:recipient_id>/exempt/", owner_views.recipient_exempt, name="owner_api_recipient_exempt"),
    path("recipients/<uuid:recipient_id>/retake/", owner_views.recipient_retake, name="owner_api_recipient_retake"),
    path("versions/<uuid:version_id>/preview-test/", owner_views.version_preview_detail, name="owner_api_version_preview_detail"),
    path("versions/<uuid:version_id>/preview-test/submit/", owner_views.version_preview_submit, name="owner_api_version_preview_submit"),
    path("versions/<uuid:version_id>/preview-test/audio/<uuid:question_id>/", owner_views.version_preview_audio, name="owner_api_version_preview_audio"),
    path("versions/<uuid:version_id>/preview-test/responses/<uuid:question_id>/check/", owner_views.version_preview_check, name="owner_api_version_preview_check"),
    path("versions/<uuid:version_id>/preview-test/responses/<uuid:question_id>/speak/", owner_views.version_preview_speak, name="owner_api_version_preview_speak"),
    path("versions/<uuid:version_id>/preview-test/responses/<uuid:question_id>/", owner_views.version_preview_save, name="owner_api_version_preview_save"),
]
