from datetime import datetime, timezone as dt_timezone

from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from accounts.models import User
from pipeline import services
from pipeline.models import JobOpening

# Access expectations derived from docs/architecture.md.
EXPECTED = {
    ("login", "anonymous"): 200,
    ("login", "interviewer"): 200,
    ("login", "recruiter"): 200,
    ("logout", "anonymous"): 302,
    ("logout", "interviewer"): 302,
    ("logout", "recruiter"): 302,
    ("healthz", "anonymous"): 200,
    ("healthz", "interviewer"): 200,
    ("healthz", "recruiter"): 200,
    ("dashboard", "anonymous"): 302,
    ("dashboard", "interviewer"): 302,
    ("dashboard", "recruiter"): 200,
    ("my_panel", "anonymous"): 302,
    ("my_panel", "interviewer"): 200,
    ("my_panel", "recruiter"): 403,
    ("opening_list", "anonymous"): 302,
    ("opening_list", "interviewer"): 403,
    ("opening_list", "recruiter"): 200,
    ("opening_create", "anonymous"): 302,
    ("opening_create", "interviewer"): 403,
    ("opening_create", "recruiter"): 200,
    ("opening_detail", "anonymous"): 302,
    ("opening_detail", "interviewer"): 403,
    ("opening_detail", "recruiter"): 200,
    ("opening_edit", "anonymous"): 302,
    ("opening_edit", "interviewer"): 403,
    ("opening_edit", "recruiter"): 200,
    ("opening_archive", "anonymous"): 302,
    ("opening_archive", "interviewer"): 403,
    ("opening_archive", "recruiter"): 302,
    ("opening_restore", "anonymous"): 302,
    ("opening_restore", "interviewer"): 403,
    ("opening_restore", "recruiter"): 302,
    ("application_create", "anonymous"): 302,
    ("application_create", "interviewer"): 403,
    ("application_create", "recruiter"): 200,
    ("application_list", "anonymous"): 302,
    ("application_list", "interviewer"): 403,
    ("application_list", "recruiter"): 200,
    ("application_detail", "anonymous"): 302,
    ("application_detail", "interviewer"): 200,
    ("application_detail", "other_interviewer"): 404,
    ("application_detail", "recruiter"): 200,
    ("application_edit", "anonymous"): 302,
    ("application_edit", "interviewer"): 403,
    ("application_edit", "recruiter"): 200,
    ("application_move", "anonymous"): 302,
    ("application_move", "interviewer"): 403,
    ("application_move", "recruiter"): 302,
    ("application_reject", "anonymous"): 302,
    ("application_reject", "interviewer"): 403,
    ("application_reject", "recruiter"): 302,
    ("application_reinstate", "anonymous"): 302,
    ("application_reinstate", "interviewer"): 403,
    ("application_reinstate", "recruiter"): 302,
    ("application_assign", "anonymous"): 302,
    ("application_assign", "interviewer"): 403,
    ("application_assign", "recruiter"): 302,
    ("application_feedback", "anonymous"): 302,
    ("application_feedback", "interviewer"): 302,
    ("application_feedback", "other_interviewer"): 404,
    ("application_feedback", "recruiter"): 403,
    ("bulk_action", "anonymous"): 302,
    ("bulk_action", "interviewer"): 403,
    ("bulk_action", "recruiter"): 302,
    ("export_csv", "anonymous"): 302,
    ("export_csv", "interviewer"): 403,
    ("export_csv", "recruiter"): 200,
    ("alerts", "anonymous"): 302,
    ("alerts", "interviewer"): 403,
    ("alerts", "recruiter"): 200,
    ("alert_dismiss", "anonymous"): 302,
    ("alert_dismiss", "interviewer"): 403,
    ("alert_dismiss", "recruiter"): 302,
}

GET_ROUTES = [
    "login",
    "healthz",
    "dashboard",
    "my_panel",
    "opening_list",
    "opening_create",
    "opening_detail",
    "opening_edit",
    "application_create",
    "application_list",
    "application_detail",
    "application_edit",
    "export_csv",
    "alerts",
]

POST_ROUTES = [
    "logout",
    "opening_archive",
    "opening_restore",
    "application_move",
    "application_reject",
    "application_reinstate",
    "application_assign",
    "application_feedback",
    "bulk_action",
    "alert_dismiss",
]


def _collect_url_names(patterns):
    names = []
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            # Exclude Django's built-in admin site from app route coverage checks.
            if pattern.namespace == "admin":
                continue
            names.extend(_collect_url_names(pattern.url_patterns))
        elif isinstance(pattern, URLPattern) and pattern.name:
            names.append(pattern.name)
    return names


class AccessMatrixTests(TestCase):
    def setUp(self):
        t0 = datetime(2026, 3, 1, 9, 0, tzinfo=dt_timezone.utc)
        self.recruiter = User.objects.create_user(
            username="recruiter@example.com",
            email="recruiter@example.com",
            password="password123",
            role=User.Role.RECRUITER,
        )
        self.interviewer = User.objects.create_user(
            username="interviewer@example.com",
            email="interviewer@example.com",
            password="password123",
            role=User.Role.INTERVIEWER,
        )
        self.other_interviewer = User.objects.create_user(
            username="other@example.com",
            email="other@example.com",
            password="password123",
            role=User.Role.INTERVIEWER,
        )
        self.opening = JobOpening.objects.create(
            title="Backend Engineer",
            department="Engineering",
            created_by=self.recruiter,
            created_at=t0,
            updated_at=t0,
        )
        self.application = services.create_application(
            opening=self.opening,
            actor=self.recruiter,
            data={"candidate_name": "Ada Lovelace", "email": "ada@example.com"},
            now=t0,
        )
        services.assign_interviewer(
            application=self.application,
            interviewer=self.interviewer,
            assigned_by=self.recruiter,
            now=t0,
        )

    def _url_for(self, url_name):
        if url_name in (
            "opening_detail",
            "opening_edit",
            "opening_archive",
            "opening_restore",
            "application_create",
        ):
            return reverse(url_name, args=[self.opening.pk])
        if url_name in (
            "application_detail",
            "application_edit",
            "application_move",
            "application_reject",
            "application_reinstate",
            "application_assign",
            "application_feedback",
            "alert_dismiss",
        ):
            return reverse(url_name, args=[self.application.pk])
        return reverse(url_name)

    def _login_as(self, role):
        self.client.logout()
        if role == "recruiter":
            self.client.force_login(self.recruiter)
        elif role == "interviewer":
            self.client.force_login(self.interviewer)
        elif role == "other_interviewer":
            self.client.force_login(self.other_interviewer)

    def test_all_project_url_names_are_covered_in_expected(self):
        project_names = set(_collect_url_names(get_resolver().url_patterns))
        expected_names = {name for name, _ in EXPECTED}
        missing_from_expected = project_names - expected_names
        self.assertEqual(
            missing_from_expected,
            set(),
            f"URL names missing from EXPECTED: {sorted(missing_from_expected)}",
        )
        for name in project_names:
            for role in ("anonymous", "interviewer", "recruiter"):
                self.assertIn((name, role), EXPECTED)
        self.assertEqual(set(GET_ROUTES) | set(POST_ROUTES), project_names)

    def test_get_routes_access_matrix(self):
        roles = ("anonymous", "interviewer", "other_interviewer", "recruiter")
        for url_name in GET_ROUTES:
            url = self._url_for(url_name)
            for role in roles:
                if (url_name, role) not in EXPECTED:
                    continue
                expected_status = EXPECTED[(url_name, role)]
                with self.subTest(url_name=url_name, role=role):
                    self._login_as(role)
                    resp = self.client.get(url)
                    self.assertEqual(resp.status_code, expected_status)
                    if expected_status == 302 and role == "anonymous":
                        self.assertTrue(resp["Location"].startswith(reverse("login")))
                    if url_name == "dashboard" and role == "interviewer":
                        self.assertEqual(resp["Location"], reverse("my_panel"))

    def test_post_routes_denied_cases(self):
        for url_name in POST_ROUTES:
            if url_name == "logout":
                continue
            url = self._url_for(url_name)
            for role in ("anonymous", "interviewer", "other_interviewer", "recruiter"):
                expected_status = EXPECTED.get((url_name, role))
                if expected_status not in (302, 403, 404):
                    continue
                # Only test denied cases for POST routes: anonymous 302 to login, or 403/404 denials.
                if expected_status == 302 and role != "anonymous":
                    continue
                with self.subTest(url_name=url_name, role=role):
                    self._login_as(role)
                    resp = self.client.post(url, {})
                    self.assertEqual(resp.status_code, expected_status)
                    if expected_status == 302 and role == "anonymous":
                        self.assertTrue(resp["Location"].startswith(reverse("login")))
