from django.urls import path

from pipeline import views

urlpatterns = [
    path("healthz/", views.healthz, name="healthz"),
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
    path("applications/<int:pk>/", views.application_detail, name="application_detail"),
    path(
        "applications/<int:pk>/edit/",
        views.application_edit,
        name="application_edit",
    ),
]
