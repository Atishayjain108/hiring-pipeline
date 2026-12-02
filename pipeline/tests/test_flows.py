from datetime import datetime, timedelta, timezone as dt_timezone

from django.db import DatabaseError, connection, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from pipeline import services
from pipeline.models import Application, ApplicationEvent, InterviewAssignment, JobOpening


class PipelineFlowTests(TestCase):
    def setUp(self):
        self.t0 = datetime(2026, 1, 10, 9, 0, tzinfo=dt_timezone.utc)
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
            created_at=self.t0,
            updated_at=self.t0,
        )
        self.application = services.create_application(
            opening=self.opening,
            actor=self.recruiter,
            data={
                "candidate_name": "Ada Lovelace",
                "email": "ada@example.com",
                "source": Application.Source.REFERRAL,
                "notes": "Strong Python background.",
            },
            now=self.t0,
        )

    def test_move_reject_and_reinstate_restore_exact_previous_stage(self):
        t1 = self.t0 + timedelta(hours=1)
        move_res = services.transition(
            application_id=self.application.pk,
            action="move",
            actor=self.recruiter,
            expected_stage="applied",
            target="screening",
            now=t1,
        )
        self.assertTrue(move_res.ok)
        self.assertEqual(move_res.from_stage, "applied")
        self.assertEqual(move_res.to_stage, "screening")

        self.application.refresh_from_db()
        self.assertEqual(self.application.stage, "screening")
        self.assertIsNone(self.application.rejected_from_stage)
        self.assertEqual(self.application.stage_entered_at, t1)
        self.assertEqual(self.application.events.count(), 2)

        t2 = self.t0 + timedelta(hours=2)
        reject_res = services.transition(
            application_id=self.application.pk,
            action="reject",
            actor=self.recruiter,
            expected_stage="screening",
            now=t2,
        )
        self.assertTrue(reject_res.ok)
        self.application.refresh_from_db()
        self.assertEqual(self.application.stage, "rejected")
        self.assertEqual(self.application.rejected_from_stage, "screening")
        self.assertEqual(self.application.stage_entered_at, t2)
        self.assertEqual(self.application.events.count(), 3)

        t3 = self.t0 + timedelta(hours=3)
        reinstate_res = services.transition(
            application_id=self.application.pk,
            action="reinstate",
            actor=self.recruiter,
            expected_stage="rejected",
            now=t3,
        )
        self.assertTrue(reinstate_res.ok)
        self.assertEqual(reinstate_res.to_stage, "screening")

        self.application.refresh_from_db()
        self.assertEqual(self.application.stage, "screening")
        self.assertIsNone(self.application.rejected_from_stage)
        self.assertEqual(self.application.stage_entered_at, t3)
        self.assertEqual(self.application.events.count(), 4)

        latest_event = self.application.events.order_by("created_at", "id").last()
        self.assertEqual(latest_event.event_type, ApplicationEvent.EventType.REINSTATED)
        self.assertEqual(latest_event.from_stage, "rejected")
        self.assertEqual(latest_event.to_stage, "screening")
        self.assertEqual(latest_event.actor, self.recruiter)

    def test_skip_is_refused_and_leaves_application_and_events_unchanged(self):
        t1 = self.t0 + timedelta(hours=1)
        services.transition(
            application_id=self.application.pk,
            action="move",
            actor=self.recruiter,
            expected_stage="applied",
            target="screening",
            now=t1,
        )
        events_before = self.application.events.count()

        t2 = self.t0 + timedelta(hours=2)
        refusal = services.transition(
            application_id=self.application.pk,
            action="move",
            actor=self.recruiter,
            expected_stage="screening",
            target="offer",
            now=t2,
        )
        self.assertFalse(refusal.ok)
        self.assertEqual(refusal.code, "skip_not_allowed")
        self.assertIn("interview", refusal.message)

        self.application.refresh_from_db()
        self.assertEqual(self.application.stage, "screening")
        self.assertEqual(self.application.stage_entered_at, t1)
        self.assertEqual(self.application.events.count(), events_before)

    def test_stale_expected_stage_is_refused_with_zero_events(self):
        services.transition(
            application_id=self.application.pk,
            action="move",
            actor=self.recruiter,
            expected_stage="applied",
            target="screening",
            now=self.t0 + timedelta(hours=1),
        )
        events_before = self.application.events.count()

        refusal = services.transition(
            application_id=self.application.pk,
            action="move",
            actor=self.recruiter,
            expected_stage="applied",
            target="interview",
            now=self.t0 + timedelta(hours=2),
        )
        self.assertFalse(refusal.ok)
        self.assertEqual(refusal.code, "stale")
        self.assertIn("screening", refusal.message)
        self.assertIn("applied", refusal.message)

        self.application.refresh_from_db()
        self.assertEqual(self.application.stage, "screening")
        self.assertEqual(self.application.events.count(), events_before)

    def test_reinstate_refused_if_duplicate_active_application_exists(self):
        services.transition(
            application_id=self.application.pk,
            action="reject",
            actor=self.recruiter,
            expected_stage="applied",
            now=self.t0 + timedelta(hours=1),
        )
        services.create_application(
            opening=self.opening,
            actor=self.recruiter,
            data={"candidate_name": "Ada Lovelace", "email": "ada@example.com"},
            now=self.t0 + timedelta(hours=2),
        )
        events_before = self.application.events.count()

        refusal = services.transition(
            application_id=self.application.pk,
            action="reinstate",
            actor=self.recruiter,
            expected_stage="rejected",
            now=self.t0 + timedelta(hours=3),
        )
        self.assertFalse(refusal.ok)
        self.assertEqual(refusal.code, "duplicate_active_application")
        self.application.refresh_from_db()
        self.assertEqual(self.application.stage, "rejected")
        self.assertEqual(self.application.events.count(), events_before)

    def test_recruiter_cannot_be_assigned_as_interviewer(self):
        events_before = self.application.events.count()
        refusal = services.assign_interviewer(
            application=self.application,
            interviewer=self.recruiter,
            assigned_by=self.recruiter,
            now=self.t0 + timedelta(hours=1),
        )
        self.assertFalse(refusal.ok)
        self.assertEqual(refusal.code, "not_interviewer")
        self.assertEqual(InterviewAssignment.objects.count(), 0)
        self.assertEqual(self.application.events.count(), events_before)

    def test_assign_interviewer_and_prevent_duplicate_assignment(self):
        scheduled = self.t0 + timedelta(days=2)
        res = services.assign_interviewer(
            application=self.application,
            interviewer=self.interviewer,
            assigned_by=self.recruiter,
            scheduled_at=scheduled,
            now=self.t0 + timedelta(hours=1),
        )
        self.assertTrue(res.ok)
        self.assertEqual(InterviewAssignment.objects.count(), 1)
        self.assertEqual(
            self.application.events.filter(
                event_type=ApplicationEvent.EventType.ASSIGNED
            ).count(),
            1,
        )

        dup = services.assign_interviewer(
            application=self.application,
            interviewer=self.interviewer,
            assigned_by=self.recruiter,
            now=self.t0 + timedelta(hours=2),
        )
        self.assertFalse(dup.ok)
        self.assertEqual(dup.code, "already_assigned")
        self.assertEqual(InterviewAssignment.objects.count(), 1)

    def test_application_events_are_append_only_in_database(self):
        event = self.application.events.first()
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE pipeline_applicationevent SET body = %s WHERE id = %s",
                        ["tampered", event.pk],
                    )

        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "DELETE FROM pipeline_applicationevent WHERE id = %s",
                        [event.pk],
                    )

    def test_views_enforce_roles_assignments_and_render_timeline_and_panel(self):
        scheduled = self.t0 + timedelta(days=1)
        services.assign_interviewer(
            application=self.application,
            interviewer=self.interviewer,
            assigned_by=self.recruiter,
            scheduled_at=scheduled,
            now=self.t0 + timedelta(hours=1),
        )

        # Recruiter cannot access interviewer panel; interviewer cannot move applications.
        self.client.force_login(self.recruiter)
        self.assertEqual(self.client.get(reverse("my_panel")).status_code, 403)

        move_resp = self.client.post(
            reverse("application_move", args=[self.application.pk]),
            {"target_stage": "screening", "expected_stage": "applied"},
        )
        self.assertEqual(move_resp.status_code, 302)
        self.application.refresh_from_db()
        self.assertEqual(self.application.stage, "screening")

        # Stale move via HTTP redirects with a message rather than crashing.
        stale_resp = self.client.post(
            reverse("application_move", args=[self.application.pk]),
            {"target_stage": "interview", "expected_stage": "applied"},
            follow=True,
        )
        self.assertEqual(stale_resp.status_code, 200)
        self.assertContains(stale_resp, "out of date")

        # Unassigned interviewer gets 404 on detail and feedback.
        self.client.force_login(self.other_interviewer)
        self.assertEqual(
            self.client.get(reverse("application_detail", args=[self.application.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("application_feedback", args=[self.application.pk]),
                {"body": "Should not work"},
            ).status_code,
            404,
        )

        # Assigned interviewer sees panel, application detail, and can add feedback.
        self.client.force_login(self.interviewer)
        panel_resp = self.client.get(reverse("my_panel"))
        self.assertEqual(panel_resp.status_code, 200)
        self.assertContains(panel_resp, "Ada Lovelace")
        self.assertContains(panel_resp, "Backend Engineer")
        self.assertContains(panel_resp, "Screening")

        self.assertEqual(
            self.client.post(
                reverse("application_move", args=[self.application.pk]),
                {"target_stage": "interview", "expected_stage": "screening"},
            ).status_code,
            403,
        )

        feedback_resp = self.client.post(
            reverse("application_feedback", args=[self.application.pk]),
            {"body": "Clear thinker and solid fundamentals.", "recommendation": "Yes"},
            follow=True,
        )
        self.assertEqual(feedback_resp.status_code, 200)
        self.assertContains(feedback_resp, "Clear thinker and solid fundamentals.")
        self.assertContains(feedback_resp, "Yes")


from django.test.utils import CaptureQueriesContext
from pipeline import selectors
from pipeline.models import AlertDismissal


class M4SearchAlertBulkTests(TestCase):
    def setUp(self):
        self.t0 = datetime(2026, 2, 1, 9, 0, tzinfo=dt_timezone.utc)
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
        self.opening_eng = JobOpening.objects.create(
            title="Backend Engineer",
            department="Engineering",
            created_by=self.recruiter,
            created_at=self.t0,
            updated_at=self.t0,
        )
        self.opening_design = JobOpening.objects.create(
            title="Product Designer",
            department="Design",
            created_by=self.recruiter,
            created_at=self.t0,
            updated_at=self.t0,
        )
        self.opening_archived = JobOpening.objects.create(
            title="Legacy Role",
            department="Operations",
            archived_at=self.t0,
            created_by=self.recruiter,
            created_at=self.t0,
            updated_at=self.t0,
        )

    def _make_app(self, opening, name, email, source="other", offset_hours=0):
        return services.create_application(
            opening=opening,
            actor=self.recruiter,
            data={"candidate_name": name, "email": email, "source": source},
            now=self.t0 + timedelta(hours=offset_hours),
        )

    def _advance_to(self, app, target_stage, start_hour=1):
        order = ["applied", "screening", "interview", "offer", "hired"]
        current = app.stage
        hour = start_hour
        while current != target_stage:
            next_stage = order[order.index(current) + 1]
            res = services.transition(
                application_id=app.pk,
                action="move",
                actor=self.recruiter,
                expected_stage=current,
                target=next_stage,
                now=self.t0 + timedelta(hours=hour),
            )
            self.assertTrue(res.ok)
            current = next_stage
            hour += 1
        app.refresh_from_db()
        return app

    def test_search_filters_stage_sort_pagination_visibility_and_query_count(self):
        app_applied = self._make_app(
            self.opening_eng, "Alice Smith", "alice@example.com", source="referral", offset_hours=1
        )
        app_screening = self._make_app(
            self.opening_eng, "Bob Jones", "bob@test.org", source="linkedin", offset_hours=2
        )
        self._advance_to(app_screening, "screening", start_hour=10)

        app_interview = self._make_app(
            self.opening_design, "Carol Lee", "carol@example.com", source="agency", offset_hours=3
        )
        self._advance_to(app_interview, "interview", start_hour=20)

        app_offer = self._make_app(
            self.opening_design, "Dan Brown", "dan@example.com", source="careers_page", offset_hours=4
        )
        self._advance_to(app_offer, "offer", start_hour=30)

        app_hired = self._make_app(
            self.opening_eng, "Eve Adams", "eve@example.com", source="other", offset_hours=5
        )
        self._advance_to(app_hired, "hired", start_hour=40)

        app_rejected = self._make_app(
            self.opening_eng, "Frank Zane", "frank@example.com", source="referral", offset_hours=6
        )
        services.transition(
            application_id=app_rejected.pk,
            action="reject",
            actor=self.recruiter,
            expected_stage="applied",
            now=self.t0 + timedelta(hours=50),
        )
        app_rejected.refresh_from_db()

        app_archived = self._make_app(
            self.opening_archived, "Grace Hopper", "grace@example.com", source="referral", offset_hours=7
        )

        # Default excludes archived openings.
        page, total = selectors.search_applications(self.recruiter, {})
        self.assertEqual(total, 6)
        self.assertNotIn(app_archived, list(page))

        # include_archived=1 includes archived openings.
        page, total = selectors.search_applications(self.recruiter, {"include_archived": "1"})
        self.assertEqual(total, 7)
        self.assertIn(app_archived, list(page))

        # q searches candidate_name or email case-insensitively.
        page, total = selectors.search_applications(self.recruiter, {"q": "ALICE"})
        self.assertEqual(total, 1)
        self.assertEqual(list(page), [app_applied])

        page, total = selectors.search_applications(self.recruiter, {"q": "BOB@TEST"})
        self.assertEqual(total, 1)
        self.assertEqual(list(page), [app_screening])

        # opening, stage, and source filters.
        page, total = selectors.search_applications(
            self.recruiter, {"opening": str(self.opening_design.pk)}
        )
        self.assertEqual(total, 2)
        self.assertEqual({a.pk for a in page}, {app_interview.pk, app_offer.pk})

        page, total = selectors.search_applications(self.recruiter, {"stage": "offer"})
        self.assertEqual(total, 1)
        self.assertEqual(list(page), [app_offer])

        page, total = selectors.search_applications(self.recruiter, {"source": "referral"})
        self.assertEqual(total, 2)
        self.assertEqual({a.pk for a in page}, {app_applied.pk, app_rejected.pk})

        # Stage sort follows pipeline order: applied, screening, interview, offer, hired, rejected.
        page, total = selectors.search_applications(
            self.recruiter, {"sort": "stage", "direction": "asc"}
        )
        self.assertEqual(total, 6)
        self.assertEqual(
            [a.stage for a in page],
            ["applied", "screening", "interview", "offer", "hired", "rejected"],
        )

        # Unknown sort falls back to newest applied first.
        page, _ = selectors.search_applications(
            self.recruiter, {"sort": "nonexistent", "direction": "asc"}
        )
        self.assertEqual(list(page)[0].pk, app_rejected.pk)

        # Interviewer sees only assigned applications.
        services.assign_interviewer(
            application=app_interview,
            interviewer=self.interviewer,
            assigned_by=self.recruiter,
            now=self.t0 + timedelta(hours=60),
        )
        page, total = selectors.search_applications(self.interviewer, {})
        self.assertEqual(total, 1)
        self.assertEqual(list(page), [app_interview])

        # Add enough extra rows to span two default pages (25 per page) and verify no overlap and < 10 queries.
        for i in range(21):
            self._make_app(
                self.opening_eng,
                f"Candidate {i:02d}",
                f"cand{i:02d}@example.com",
                offset_hours=100 + i,
            )

        page1, total = selectors.search_applications(self.recruiter, {"page": "1"})
        page2, total2 = selectors.search_applications(self.recruiter, {"page": "2"})
        self.assertEqual(total, 27)
        self.assertEqual(total2, 27)
        self.assertEqual(len(page1), 25)
        self.assertEqual(len(page2), 2)
        ids_page1 = {a.pk for a in page1}
        ids_page2 = {a.pk for a in page2}
        self.assertTrue(ids_page1.isdisjoint(ids_page2))

        self.client.force_login(self.recruiter)
        with CaptureQueriesContext(connection) as ctx:
            resp = self.client.get(reverse("application_list"), {"page": "1", "sort": "stage"})
        self.assertEqual(resp.status_code, 200)
        self.assertLess(len(ctx), 10)
        self.assertContains(resp, "page=2")
        self.assertContains(resp, "sort=stage")
        self.assertContains(resp, f'name="expected_stage_{app_applied.pk}"')

    def test_stalled_alerts_boundaries_dismissal_and_reappearance_on_next_stage(self):
        active_app = self._make_app(self.opening_eng, "Stalled One", "stalled@example.com")
        hired_app = self._make_app(self.opening_eng, "Hired One", "hired@example.com")
        self._advance_to(hired_app, "hired", start_hour=1)
        rejected_app = self._make_app(self.opening_eng, "Rejected One", "rejected@example.com")
        services.transition(
            application_id=rejected_app.pk,
            action="reject",
            actor=self.recruiter,
            expected_stage="applied",
            now=self.t0 + timedelta(hours=1),
        )
        archived_app = self._make_app(
            self.opening_archived, "Archived One", "archived@example.com"
        )

        # Exactly 10 days is NOT stalled.
        at_ten_days = self.t0 + timedelta(days=10)
        self.assertEqual(list(selectors.stalled_applications(now=at_ten_days)), [])

        # 10 days plus one second IS stalled (and hired/rejected/archived never appear).
        stalled_at = self.t0 + timedelta(days=10, seconds=1)
        self.assertEqual(
            list(selectors.stalled_applications(now=stalled_at)),
            [active_app],
        )

        # Even 30 days later, hired/rejected/archived still never appear.
        far_future = self.t0 + timedelta(days=30)
        self.assertEqual(
            list(selectors.stalled_applications(now=far_future)),
            [active_app],
        )

        # Dismissing removes the alert without writing to the timeline and is idempotent.
        events_before = active_app.events.count()
        services.dismiss_alert(active_app, self.recruiter, now=stalled_at)
        services.dismiss_alert(active_app, self.recruiter, now=stalled_at + timedelta(minutes=5))
        self.assertEqual(AlertDismissal.objects.filter(application=active_app).count(), 1)
        self.assertEqual(active_app.events.count(), events_before)
        self.assertEqual(list(selectors.stalled_applications(now=stalled_at)), [])

        # After moving to the next stage, 10 days is not stalled, and 10 days + 1 second returns.
        t_move = stalled_at + timedelta(hours=1)
        move_res = services.transition(
            application_id=active_app.pk,
            action="move",
            actor=self.recruiter,
            expected_stage="applied",
            target="screening",
            now=t_move,
        )
        self.assertTrue(move_res.ok)
        active_app.refresh_from_db()

        self.assertEqual(
            list(selectors.stalled_applications(now=t_move + timedelta(days=10))),
            [],
        )
        self.assertEqual(
            list(selectors.stalled_applications(now=t_move + timedelta(days=10, seconds=1))),
            [active_app],
        )

        # Verify alerts views and badge permissions.
        self.client.force_login(self.interviewer)
        self.assertEqual(self.client.get(reverse("alerts")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("alert_dismiss", args=[active_app.pk])).status_code,
            403,
        )

        self.client.force_login(self.recruiter)
        alerts_resp = self.client.get(reverse("alerts"))
        self.assertEqual(alerts_resp.status_code, 200)
        self.assertContains(alerts_resp, "Stalled One")
        dismiss_resp = self.client.post(
            reverse("alert_dismiss", args=[active_app.pk]),
            follow=True,
        )
        self.assertEqual(dismiss_resp.status_code, 200)
        self.assertNotContains(dismiss_resp, "Stalled One</a>")

    def test_bulk_apply_mixed_outcomes_and_role_enforcement(self):
        eligible = self._make_app(self.opening_eng, "Eligible Candidate", "eligible@example.com")
        hired = self._make_app(self.opening_eng, "Hired Candidate", "hired@example.com")
        self._advance_to(hired, "hired", start_hour=1)

        rejected = self._make_app(self.opening_eng, "Rejected Candidate", "rejected@example.com")
        services.transition(
            application_id=rejected.pk,
            action="reject",
            actor=self.recruiter,
            expected_stage="applied",
            now=self.t0 + timedelta(hours=1),
        )
        rejected.refresh_from_db()

        stale = self._make_app(self.opening_eng, "Stale Candidate", "stale@example.com")
        self._advance_to(stale, "screening", start_hour=1)

        unknown_id = 999999
        hired_events = hired.events.count()
        rejected_events = rejected.events.count()
        stale_events = stale.events.count()

        t_bulk = self.t0 + timedelta(days=1)
        results = services.bulk_apply(
            items=[
                (eligible.pk, "applied"),
                (hired.pk, "hired"),
                (rejected.pk, "rejected"),
                (stale.pk, "applied"),
                (unknown_id, "applied"),
                (eligible.pk, "applied"),  # Duplicate id should be dropped.
            ],
            action="move",
            actor=self.recruiter,
            now=t_bulk,
        )

        self.assertEqual(len(results), 5)
        self.assertTrue(results[0].ok)
        self.assertEqual(results[0].from_stage, "applied")
        self.assertEqual(results[0].to_stage, "screening")

        self.assertFalse(results[1].ok)
        self.assertEqual(results[1].code, "terminal_stage")

        self.assertFalse(results[2].ok)
        self.assertEqual(results[2].code, "application_rejected")

        self.assertFalse(results[3].ok)
        self.assertEqual(results[3].code, "stale")

        self.assertFalse(results[4].ok)
        self.assertEqual(results[4].code, "not_found")

        # Only the eligible item changed in the database.
        eligible.refresh_from_db()
        hired.refresh_from_db()
        rejected.refresh_from_db()
        stale.refresh_from_db()
        self.assertEqual(eligible.stage, "screening")
        self.assertEqual(eligible.stage_entered_at, t_bulk)
        self.assertEqual(hired.stage, "hired")
        self.assertEqual(hired.events.count(), hired_events)
        self.assertEqual(rejected.stage, "rejected")
        self.assertEqual(rejected.events.count(), rejected_events)
        self.assertEqual(stale.stage, "screening")
        self.assertEqual(stale.events.count(), stale_events)

        # Interviewer posting to bulk_action gets 403.
        self.client.force_login(self.interviewer)
        resp_forbidden = self.client.post(
            reverse("bulk_action"),
            {
                "action": "reject",
                "application_ids": [str(eligible.pk)],
                f"expected_stage_{eligible.pk}": "screening",
            },
        )
        self.assertEqual(resp_forbidden.status_code, 403)

        # Recruiter posting to bulk_action renders bulk_result.html with counts and rows.
        self.client.force_login(self.recruiter)
        resp = self.client.post(
            reverse("bulk_action"),
            {
                "action": "reject",
                "application_ids": [str(eligible.pk), str(rejected.pk)],
                f"expected_stage_{eligible.pk}": "screening",
                f"expected_stage_{rejected.pk}": "rejected",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Eligible Candidate")
        self.assertContains(resp, "Rejected Candidate")
        self.assertContains(resp, "Succeeded:</strong> 1")
        self.assertContains(resp, "Refused:</strong> 1")


class M5DashboardTests(TestCase):
    def test_dashboard_numbers_and_weekly_counts_with_fixed_data(self):
        # Fixed reference time: Wednesday 2026-04-15 12:00 UTC (ISO week starts Mon 2026-04-13).
        now = datetime(2026, 4, 15, 12, 0, tzinfo=dt_timezone.utc)
        recruiter = User.objects.create_user(
            username="recruiter@example.com",
            email="recruiter@example.com",
            password="password123",
            role=User.Role.RECRUITER,
        )
        interviewer1 = User.objects.create_user(
            username="int1@example.com",
            email="int1@example.com",
            password="password123",
            role=User.Role.INTERVIEWER,
        )
        interviewer2 = User.objects.create_user(
            username="int2@example.com",
            email="int2@example.com",
            password="password123",
            role=User.Role.INTERVIEWER,
        )

        open_eng = JobOpening.objects.create(
            title="Backend Engineer",
            department="Engineering",
            status=JobOpening.Status.OPEN,
            created_by=recruiter,
            created_at=now - timedelta(days=90),
            updated_at=now - timedelta(days=90),
        )
        open_design = JobOpening.objects.create(
            title="Product Designer",
            department="Design",
            status=JobOpening.Status.OPEN,
            created_by=recruiter,
            created_at=now - timedelta(days=90),
            updated_at=now - timedelta(days=90),
        )
        closed_ops = JobOpening.objects.create(
            title="Operations Lead",
            department="Operations",
            status=JobOpening.Status.CLOSED,
            created_by=recruiter,
            created_at=now - timedelta(days=90),
            updated_at=now - timedelta(days=90),
        )
        archived_role = JobOpening.objects.create(
            title="Legacy Role",
            department="Legacy",
            status=JobOpening.Status.OPEN,
            created_by=recruiter,
            created_at=now - timedelta(days=90),
            updated_at=now - timedelta(days=90),
        )

        # App 1: active in interview with TWO assignments scheduled this week (must count once).
        app1 = services.create_application(
            opening=open_eng,
            actor=recruiter,
            data={"candidate_name": "Alice", "email": "alice@example.com"},
            now=datetime(2026, 4, 14, 10, 0, tzinfo=dt_timezone.utc),  # Week of 2026-04-13
        )
        services.transition(
            app1.pk, "move", recruiter, "applied", "screening",
            now=datetime(2026, 4, 14, 11, 0, tzinfo=dt_timezone.utc),
        )
        services.transition(
            app1.pk, "move", recruiter, "screening", "interview",
            now=datetime(2026, 4, 14, 12, 0, tzinfo=dt_timezone.utc),
        )
        app1.refresh_from_db()
        services.assign_interviewer(
            app1,
            interviewer1,
            recruiter,
            scheduled_at=datetime(2026, 4, 13, 0, 0, tzinfo=dt_timezone.utc),  # Monday 00:00 (inside)
            now=datetime(2026, 4, 14, 13, 0, tzinfo=dt_timezone.utc),
        )
        services.assign_interviewer(
            app1,
            interviewer2,
            recruiter,
            scheduled_at=datetime(2026, 4, 19, 23, 59, tzinfo=dt_timezone.utc),  # Sunday 23:59 (inside)
            now=datetime(2026, 4, 14, 14, 0, tzinfo=dt_timezone.utc),
        )

        # App 2: active in applied on closed (non-archived) opening, scheduled NEXT Monday 00:00 (outside).
        app2 = services.create_application(
            opening=closed_ops,
            actor=recruiter,
            data={"candidate_name": "Bob", "email": "bob@example.com"},
            now=datetime(2026, 4, 7, 9, 0, tzinfo=dt_timezone.utc),  # Week of 2026-04-06
        )
        services.assign_interviewer(
            app2,
            interviewer1,
            recruiter,
            scheduled_at=datetime(2026, 4, 20, 0, 0, tzinfo=dt_timezone.utc),  # Next Monday 00:00 (outside)
            now=datetime(2026, 4, 8, 9, 0, tzinfo=dt_timezone.utc),
        )

        # App 3: hired THIS month (2026-04-05).
        app3 = services.create_application(
            opening=open_eng,
            actor=recruiter,
            data={"candidate_name": "Carol", "email": "carol@example.com"},
            now=datetime(2026, 3, 25, 9, 0, tzinfo=dt_timezone.utc),  # Week of 2026-03-23
        )
        for idx, (from_s, to_s) in enumerate(
            [("applied", "screening"), ("screening", "interview"), ("interview", "offer")],
            start=1,
        ):
            services.transition(
                app3.pk, "move", recruiter, from_s, to_s,
                now=datetime(2026, 3, 25 + idx, 9, 0, tzinfo=dt_timezone.utc),
            )
        services.transition(
            app3.pk, "move", recruiter, "offer", "hired",
            now=datetime(2026, 4, 5, 10, 0, tzinfo=dt_timezone.utc),
        )

        # App 4: hired LAST month (2026-03-28), even if updated_at were touched later.
        app4 = services.create_application(
            opening=open_eng,
            actor=recruiter,
            data={"candidate_name": "Dan", "email": "dan@example.com"},
            now=datetime(2026, 3, 10, 9, 0, tzinfo=dt_timezone.utc),  # Week of 2026-03-09
        )
        for idx, (from_s, to_s) in enumerate(
            [
                ("applied", "screening"),
                ("screening", "interview"),
                ("interview", "offer"),
                ("offer", "hired"),
            ],
            start=1,
        ):
            services.transition(
                app4.pk, "move", recruiter, from_s, to_s,
                now=datetime(2026, 3, 20 + idx, 9, 0, tzinfo=dt_timezone.utc),
            )
        Application.objects.filter(pk=app4.pk).update(updated_at=now)

        # App 5: rejected (with interview scheduled this week — must not count in interviews_this_week).
        app5 = services.create_application(
            opening=open_eng,
            actor=recruiter,
            data={"candidate_name": "Eve", "email": "eve@example.com"},
            now=datetime(2026, 4, 15, 8, 0, tzinfo=dt_timezone.utc),  # Week of 2026-04-13
        )
        services.assign_interviewer(
            app5,
            interviewer1,
            recruiter,
            scheduled_at=datetime(2026, 4, 16, 10, 0, tzinfo=dt_timezone.utc),
            now=datetime(2026, 4, 15, 8, 30, tzinfo=dt_timezone.utc),
        )
        services.transition(
            app5.pk, "reject", recruiter, "applied",
            now=datetime(2026, 4, 15, 9, 0, tzinfo=dt_timezone.utc),
        )

        # App 6: on archived opening (must not count in active_applications or interviews_this_week).
        app6 = services.create_application(
            opening=archived_role,
            actor=recruiter,
            data={"candidate_name": "Frank", "email": "frank@example.com"},
            now=datetime(2026, 1, 20, 9, 0, tzinfo=dt_timezone.utc),  # Week of 2026-01-19
        )
        services.assign_interviewer(
            app6,
            interviewer1,
            recruiter,
            scheduled_at=datetime(2026, 4, 16, 11, 0, tzinfo=dt_timezone.utc),
            now=now - timedelta(days=40),
        )
        archived_role.archived_at = now - timedelta(days=30)
        archived_role.updated_at = now - timedelta(days=30)
        archived_role.save(update_fields=["archived_at", "updated_at"])

        numbers = selectors.dashboard_numbers(now=now)
        self.assertEqual(numbers["open_positions"], 2)
        self.assertEqual(numbers["active_applications"], 2)
        self.assertEqual(numbers["interviews_this_week"], 1)
        self.assertEqual(numbers["hires_this_month"], 1)
        self.assertEqual(
            numbers["by_opening"],
            [
                {"id": open_eng.pk, "title": "Backend Engineer", "count": 1},
                {"id": closed_ops.pk, "title": "Operations Lead", "count": 1},
                {"id": open_design.pk, "title": "Product Designer", "count": 0},
            ],
        )
        self.assertEqual(
            numbers["by_stage"],
            {
                "applied": 1,
                "screening": 0,
                "interview": 1,
                "offer": 0,
                "hired": 2,
                "rejected": 1,
            },
        )

        weekly = selectors.weekly_counts(now=now)
        self.assertEqual(len(weekly), 13)
        self.assertEqual(weekly[0][0].isoformat(), "2026-01-19")
        self.assertEqual(weekly[-1][0].isoformat(), "2026-04-13")
        weekly_map = {week_start.isoformat(): count for week_start, count in weekly}
        self.assertEqual(weekly_map["2026-01-19"], 1)
        self.assertEqual(weekly_map["2026-01-26"], 0)  # Zero-count week included.
        self.assertEqual(weekly_map["2026-03-09"], 1)
        self.assertEqual(weekly_map["2026-03-23"], 1)
        self.assertEqual(weekly_map["2026-04-06"], 1)
        self.assertEqual(weekly_map["2026-04-13"], 2)


class U2ReapplicantHistoryTests(TestCase):
    def test_prior_applications_visible_to_recruiter_and_hidden_from_interviewer(self):
        t0 = datetime(2026, 5, 1, 9, 0, tzinfo=dt_timezone.utc)
        recruiter = User.objects.create_user(
            username="recruiter_u2@example.com",
            email="recruiter_u2@example.com",
            password="password123",
            role=User.Role.RECRUITER,
        )
        interviewer = User.objects.create_user(
            username="interviewer_u2@example.com",
            email="interviewer_u2@example.com",
            password="password123",
            role=User.Role.INTERVIEWER,
        )
        opening_prior_old = JobOpening.objects.create(
            title="Platform Engineer",
            department="Engineering",
            created_by=recruiter,
            created_at=t0,
            updated_at=t0,
        )
        opening_prior_recent = JobOpening.objects.create(
            title="Site Reliability Engineer",
            department="Infrastructure",
            created_by=recruiter,
            created_at=t0,
            updated_at=t0,
        )
        opening_current = JobOpening.objects.create(
            title="Staff Backend Engineer",
            department="Engineering",
            created_by=recruiter,
            created_at=t0,
            updated_at=t0,
        )

        prior_old = services.create_application(
            opening=opening_prior_old,
            actor=recruiter,
            data={"candidate_name": "Grace Hopper", "email": "GRACE@Example.com"},
            now=t0,
        )
        services.transition(
            prior_old.pk, "reject", recruiter, "applied", now=t0 + timedelta(days=1)
        )
        prior_recent = services.create_application(
            opening=opening_prior_recent,
            actor=recruiter,
            data={"candidate_name": "Grace Hopper", "email": "grace@example.com"},
            now=t0 + timedelta(days=5),
        )
        current_app = services.create_application(
            opening=opening_current,
            actor=recruiter,
            data={"candidate_name": "Grace Hopper", "email": "grace@example.com"},
            now=t0 + timedelta(days=10),
        )
        services.create_application(
            opening=opening_current,
            actor=recruiter,
            data={"candidate_name": "Other Person", "email": "other@example.com"},
            now=t0 + timedelta(days=11),
        )
        services.assign_interviewer(
            application=current_app,
            interviewer=interviewer,
            assigned_by=recruiter,
            now=t0 + timedelta(days=10, hours=1),
        )

        prior = list(selectors.prior_applications(current_app))
        self.assertEqual(prior, [prior_recent, prior_old])

        self.client.force_login(recruiter)
        recruiter_resp = self.client.get(reverse("application_detail", args=[current_app.pk]))
        self.assertEqual(recruiter_resp.status_code, 200)
        self.assertContains(recruiter_resp, "Reapplicant History")
        self.assertContains(recruiter_resp, "Platform Engineer")
        self.assertContains(recruiter_resp, "Site Reliability Engineer")
        self.assertContains(recruiter_resp, reverse("application_detail", args=[prior_old.pk]))
        self.assertContains(recruiter_resp, reverse("application_detail", args=[prior_recent.pk]))

        self.client.force_login(interviewer)
        interviewer_resp = self.client.get(reverse("application_detail", args=[current_app.pk]))
        self.assertEqual(interviewer_resp.status_code, 200)
        self.assertNotContains(interviewer_resp, "Reapplicant History")
        self.assertNotContains(interviewer_resp, "Platform Engineer")
        self.assertNotContains(interviewer_resp, "Site Reliability Engineer")
        self.assertNotContains(interviewer_resp, reverse("application_detail", args=[prior_old.pk]))
