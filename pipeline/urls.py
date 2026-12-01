from django.urls import path

from pipeline import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("healthz/", views.healthz, name="healthz"),
    path("export/pipeline.csv", views.export_csv, name="export_csv"),
    path("panel/", views.my_panel, name="my_panel"),
    path("openings/", views.opening_list, name="opening_list"),
    path("openings/new/", views.opening_create, name="opening_create"),
    path("openings/<int:pk>/", views.opening_detail, name="opening_detail"),
    path("openings/<int:pk>/edit/", views.opening_edit, name="opening_edit"),
    path("openings/<int:pk>/archive/", views.opening_archive, name="opening_archive"),
    path("openings/<int:pk>/restore/", views.opening_restore, name="opening_restore"),
    path(
        "openings/<int:pk>/applications/new/",
        views.application_create,
        name="application_create",
    ),
    path("applications/", views.application_list, name="application_list"),
    path("applications/bulk/", views.bulk_action, name="bulk_action"),
    path("applications/<int:pk>/", views.application_detail, name="application_detail"),
    path(
        "applications/<int:pk>/edit/",
        views.application_edit,
        name="application_edit",
    ),
    path(
        "applications/<int:pk>/move/",
        views.application_move,
        name="application_move",
    ),
    path(
        "applications/<int:pk>/reject/",
        views.application_reject,
        name="application_reject",
    ),
    path(
        "applications/<int:pk>/reinstate/",
        views.application_reinstate,
        name="application_reinstate",
    ),
    path(
        "applications/<int:pk>/assign/",
        views.application_assign,
        name="application_assign",
    ),
    path(
        "applications/<int:pk>/feedback/",
        views.application_feedback,
        name="application_feedback",
    ),
    path("alerts/", views.alerts, name="alerts"),
    path(
        "alerts/<int:application_id>/dismiss/",
        views.alert_dismiss,
        name="alert_dismiss",
    ),
]
