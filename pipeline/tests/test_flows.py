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
