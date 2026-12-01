from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from pipeline import selectors, services
from pipeline.models import (
    AlertDismissal,
    Application,
    ApplicationEvent,
    InterviewAssignment,
    JobOpening,
)

DEMO_PASSWORD = "demo-password-123"
RECRUITER_EMAILS = [
    "recruiter1@demo.test",
    "recruiter2@demo.test",
]
INTERVIEWER_EMAILS = [
    "interviewer1@demo.test",
    "interviewer2@demo.test",
    "interviewer3@demo.test",
]


class Command(BaseCommand):
    help = "Seed realistic demo data for the hiring pipeline."

    def _get_or_create_user(self, email, role):
        user = User.objects.filter(username=email).first()
        if user is not None:
            return user
        return User.objects.create_user(
            username=email,
            email=email,
            password=DEMO_PASSWORD,
            role=role,
        )

    def _move(self, application, target, actor, when):
        res = services.transition(
            application_id=application.pk,
            action="move",
            actor=actor,
            expected_stage=application.stage,
            target=target,
            now=when,
        )
        if not res.ok:
            raise RuntimeError(f"Failed to move {application.candidate_name}: {res.message}")
        application.refresh_from_db()
        return application

    def _advance_to(self, application, target, actor, start_at, step_days=2):
        order = ["applied", "screening", "interview", "offer", "hired"]
        when = start_at
        while application.stage != target:
            next_stage = order[order.index(application.stage) + 1]
            self._move(application, next_stage, actor, when)
            when = when + timedelta(days=step_days)
        return application

    def _reject(self, application, actor, when):
        res = services.transition(
            application_id=application.pk,
            action="reject",
            actor=actor,
            expected_stage=application.stage,
            now=when,
        )
        if not res.ok:
            raise RuntimeError(f"Failed to reject {application.candidate_name}: {res.message}")
        application.refresh_from_db()
        return application

    def _reinstate(self, application, actor, when):
        res = services.transition(
            application_id=application.pk,
            action="reinstate",
            actor=actor,
            expected_stage=application.stage,
            now=when,
        )
        if not res.ok:
            raise RuntimeError(f"Failed to reinstate {application.candidate_name}: {res.message}")
        application.refresh_from_db()
        return application

    def _assign(self, application, interviewer, assigned_by, when, scheduled_at=None):
        res = services.assign_interviewer(
            application=application,
            interviewer=interviewer,
            assigned_by=assigned_by,
            scheduled_at=scheduled_at,
            now=when,
        )
        if not res.ok:
            raise RuntimeError(f"Failed to assign {interviewer.username}: {res.message}")

    def _feedback(self, application, author, body, recommendation, when):
        res = services.add_feedback(
            application=application,
            author=author,
            body=body,
            recommendation=recommendation,
            now=when,
        )
        if not res.ok:
            raise RuntimeError(f"Failed to add feedback: {res.message}")

    @transaction.atomic
    def handle(self, *args, **options):
        if JobOpening.objects.exists():
            self.stdout.write("already seeded")
            return

        now = timezone.now()
        tz = ZoneInfo(settings.TIME_ZONE)
        local_now = timezone.localtime(now, tz)

        recruiters = [
            self._get_or_create_user(email, User.Role.RECRUITER)
            for email in RECRUITER_EMAILS
        ]
        interviewers = [
            self._get_or_create_user(email, User.Role.INTERVIEWER)
            for email in INTERVIEWER_EMAILS
        ]
        rec1, rec2 = recruiters
        int1, int2, int3 = interviewers

        opening_backend = JobOpening.objects.create(
            title="Senior Backend Engineer",
            department="Engineering",
            description="Build reliable PostgreSQL and Django services.",
            status=JobOpening.Status.OPEN,
            created_by=rec1,
            created_at=now - timedelta(days=95),
            updated_at=now - timedelta(days=95),
        )
        opening_product = JobOpening.objects.create(
            title="Product Designer",
            department="Design",
            description="Shape candidate and recruiter workflows.",
            status=JobOpening.Status.OPEN,
            created_by=rec2,
            created_at=now - timedelta(days=80),
            updated_at=now - timedelta(days=80),
        )
        opening_data = JobOpening.objects.create(
            title="Data Analyst",
            department="Analytics",
            description="Own hiring funnel reporting and operational metrics.",
            status=JobOpening.Status.OPEN,
            created_by=rec1,
            created_at=now - timedelta(days=65),
            updated_at=now - timedelta(days=65),
        )
        # Create the soon-to-be-archived opening unarchived first so services can add history to it.
        opening_archived = JobOpening.objects.create(
            title="Legacy Operations Specialist",
            department="Operations",
            description="Backfill role from last quarter.",
            status=JobOpening.Status.CLOSED,
            created_by=rec1,
            created_at=now - timedelta(days=97),
            updated_at=now - timedelta(days=97),
        )

        # Compute ISO week and calendar month boundaries in settings.TIME_ZONE.
        week_start_date = local_now.date() - timedelta(days=local_now.date().weekday())
        week_start = datetime.combine(week_start_date, time.min, tzinfo=tz)
        sched_tue = week_start + timedelta(days=1, hours=14)
        sched_thu_1 = week_start + timedelta(days=3, hours=10)
        sched_thu_2 = week_start + timedelta(days=3, hours=15)
        sched_fri = week_start + timedelta(days=4, hours=11)

        month_start = datetime(local_now.year, local_now.month, 1, 0, 0, tzinfo=tz)
        since_month_start = now - month_start
        if since_month_start > timedelta(days=4):
            hire1_at = now - timedelta(days=3)
            hire2_at = now - timedelta(days=1)
        else:
            hire1_at = month_start + since_month_start / 3
            hire2_at = month_start + (since_month_start * 2) / 3
        last_month_hire_at = month_start - timedelta(days=2)

        # 1-2. Archived opening applications (created and progressed before archiving).
        app1 = services.create_application(
            opening=opening_archived,
            actor=rec1,
            data={
                "candidate_name": "Arthur Pendelton",
                "email": "arthur.pendelton@demo.test",
                "source": Application.Source.AGENCY,
            },
            now=now - timedelta(days=95),
        )
        self._advance_to(app1, "hired", rec1, now - timedelta(days=92), step_days=5)

        app2 = services.create_application(
            opening=opening_archived,
            actor=rec1,
            data={
                "candidate_name": "Beatrice Vance",
                "email": "beatrice.vance@demo.test",
                "source": Application.Source.CAREERS_PAGE,
            },
            now=now - timedelta(days=90),
        )
        self._move(app2, "screening", rec1, now - timedelta(days=86))
        self._reject(app2, rec1, now - timedelta(days=82))

        opening_archived.archived_at = now - timedelta(days=70)
        opening_archived.updated_at = now - timedelta(days=70)
        opening_archived.save(update_fields=["archived_at", "updated_at"])

        # 3. Hired last month (must not count toward hires_this_month).
        app3 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Clara Oswald",
                "email": "clara.oswald@demo.test",
                "source": Application.Source.LINKEDIN,
            },
            now=now - timedelta(days=82),
        )
        self._advance_to(app3, "offer", rec1, now - timedelta(days=78), step_days=5)
        self._move(app3, "hired", rec1, last_month_hire_at)

        # 4. Early rejection from applied.
        app4 = services.create_application(
            opening=opening_product,
            actor=rec2,
            data={
                "candidate_name": "Devon Brooks",
                "email": "devon.brooks@demo.test",
                "source": Application.Source.OTHER,
            },
            now=now - timedelta(days=75),
        )
        self._reject(app4, rec2, now - timedelta(days=73))

        # 5-6. Two active offer-stage applications from earlier weeks.
        app5 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Elena Rostova",
                "email": "elena.rostova@demo.test",
                "source": Application.Source.REFERRAL,
            },
            now=now - timedelta(days=68),
        )
        self._advance_to(app5, "offer", rec1, now - timedelta(days=64), step_days=4)

        app6 = services.create_application(
            opening=opening_product,
            actor=rec2,
            data={
                "candidate_name": "Felix Morales",
                "email": "felix.morales@demo.test",
                "source": Application.Source.CAREERS_PAGE,
            },
            now=now - timedelta(days=60),
        )
        self._advance_to(app6, "offer", rec2, now - timedelta(days=56), step_days=4)

        # 7. Hire this month #1.
        app7 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Grace Kim",
                "email": "grace.kim@demo.test",
                "source": Application.Source.REFERRAL,
            },
            now=now - timedelta(days=52),
        )
        self._advance_to(app7, "offer", rec1, now - timedelta(days=49), step_days=5)
        self._assign(app7, int1, rec1, now - timedelta(days=44))
        self._feedback(
            app7,
            int1,
            "Strong architecture and clear PostgreSQL debugging skills.",
            "Strong yes",
            now - timedelta(days=42),
        )
        self._move(app7, "hired", rec1, hire1_at)

        # 8. Active interview candidate from 7 weeks ago (with feedback).
        app8 = services.create_application(
            opening=opening_data,
            actor=rec1,
            data={
                "candidate_name": "Hector Alvarez",
                "email": "hector.alvarez@demo.test",
                "source": Application.Source.LINKEDIN,
            },
            now=now - timedelta(days=48),
        )
        self._advance_to(app8, "offer", rec1, now - timedelta(days=44), step_days=5)

        # 9. Hire this month #2.
        app9 = services.create_application(
            opening=opening_product,
            actor=rec2,
            data={
                "candidate_name": "Iris Chang",
                "email": "iris.chang@demo.test",
                "source": Application.Source.CAREERS_PAGE,
            },
            now=now - timedelta(days=45),
        )
        self._advance_to(app9, "offer", rec2, now - timedelta(days=42), step_days=4)
        self._assign(app9, int3, rec2, now - timedelta(days=38))
        self._feedback(
            app9,
            int3,
            "Thoughtful portfolio walkthrough and crisp product trade-offs.",
            "Yes",
            now - timedelta(days=36),
        )
        self._move(app9, "hired", rec2, hire2_at)

        # 10. Advanced after a dismissal and stalled again (alert is back).
        app10 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Julian Mercer",
                "email": "julian.mercer@demo.test",
                "source": Application.Source.LINKEDIN,
            },
            now=now - timedelta(days=42),
        )
        self._move(app10, "screening", rec1, now - timedelta(days=38))
        services.dismiss_alert(app10, rec1, now=now - timedelta(days=25))
        self._move(app10, "interview", rec1, now - timedelta(days=13, hours=4))
        self._assign(app10, int1, rec1, now - timedelta(days=13))
        self._feedback(
            app10,
            int1,
            "Good API design round; waiting on panel debrief.",
            "Yes",
            now - timedelta(days=12),
        )

        # 11. Active interview candidate with feedback.
        app11 = services.create_application(
            opening=opening_data,
            actor=rec1,
            data={
                "candidate_name": "Kira Patel",
                "email": "kira.patel@demo.test",
                "source": Application.Source.REFERRAL,
            },
            now=now - timedelta(days=38),
        )
        self._advance_to(app11, "interview", rec1, now - timedelta(days=35), step_days=4)
        self._assign(app11, int2, rec1, now - timedelta(days=30))
        self._feedback(
            app11,
            int2,
            "Clean SQL window-function exercise.",
            "Yes",
            now - timedelta(days=28),
        )

        # 12. Rejected from interview then reinstated to interview.
        app12 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Liam OConnor",
                "email": "liam.oconnor@demo.test",
                "source": Application.Source.AGENCY,
            },
            now=now - timedelta(days=34),
        )
        self._advance_to(app12, "interview", rec1, now - timedelta(days=31), step_days=3)
        self._assign(app12, int2, rec1, now - timedelta(days=27))
        self._feedback(
            app12,
            int2,
            "Mixed systems design notes; unclear on concurrency.",
            "Mixed",
            now - timedelta(days=24),
        )
        self._reject(app12, rec1, now - timedelta(days=20))
        self._reinstate(app12, rec1, now - timedelta(days=8))
        self._feedback(
            app12,
            int2,
            "Follow-up discussion clarified their concurrency experience.",
            "Yes",
            now - timedelta(days=6),
        )

        # 13. One application assigned to two interviewers (with interviews scheduled this week).
        app13 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Maya Lin",
                "email": "maya.lin@demo.test",
                "source": Application.Source.CAREERS_PAGE,
            },
            now=now - timedelta(days=30),
        )
        self._advance_to(app13, "interview", rec1, now - timedelta(days=27), step_days=3)
        self._assign(app13, int1, rec1, now - timedelta(days=5), scheduled_at=sched_thu_1)
        self._assign(app13, int2, rec1, now - timedelta(days=5), scheduled_at=sched_thu_2)
        self._feedback(
            app13,
            int1,
            "Initial take-home review was very thorough.",
            "Strong yes",
            now - timedelta(days=3),
        )

        # 14. Rejected awaiting a decision.
        app14 = services.create_application(
            opening=opening_product,
            actor=rec2,
            data={
                "candidate_name": "Noah Sterling",
                "email": "noah.sterling@demo.test",
                "source": Application.Source.LINKEDIN,
            },
            now=now - timedelta(days=26),
        )
        self._advance_to(app14, "interview", rec2, now - timedelta(days=23), step_days=3)
        self._assign(app14, int3, rec2, now - timedelta(days=19))
        self._feedback(
            app14,
            int3,
            "Visual polish was strong, user research depth was light.",
            "No",
            now - timedelta(days=17),
        )
        self._reject(app14, rec2, now - timedelta(days=6))

        # 15. Stalled and dismissed.
        app15 = services.create_application(
            opening=opening_data,
            actor=rec1,
            data={
                "candidate_name": "Olivia Grant",
                "email": "olivia.grant@demo.test",
                "source": Application.Source.CAREERS_PAGE,
            },
            now=now - timedelta(days=24),
        )
        self._move(app15, "screening", rec1, now - timedelta(days=22))
        self._move(app15, "interview", rec1, now - timedelta(days=15))
        self._assign(app15, int2, rec1, now - timedelta(days=14))
        self._feedback(
            app15,
            int2,
            "Waiting for candidate travel availability before next round.",
            "Yes",
            now - timedelta(days=13),
        )
        services.dismiss_alert(app15, rec1, now=now - timedelta(days=3))

        # 16. Interview scheduled this week (#2).
        app16 = services.create_application(
            opening=opening_product,
            actor=rec2,
            data={
                "candidate_name": "Priya Nair",
                "email": "priya.nair@demo.test",
                "source": Application.Source.REFERRAL,
            },
            now=now - timedelta(days=20),
        )
        self._advance_to(app16, "interview", rec2, now - timedelta(days=17), step_days=3)
        self._assign(app16, int2, rec2, now - timedelta(days=4), scheduled_at=sched_tue)

        # 17. Stalled 12 days in screening.
        app17 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Quinn Harper",
                "email": "quinn.harper@demo.test",
                "source": Application.Source.LINKEDIN,
            },
            now=now - timedelta(days=16),
        )
        self._move(app17, "screening", rec1, now - timedelta(days=12, hours=3))

        # 18. Interview scheduled this week (#3).
        app18 = services.create_application(
            opening=opening_data,
            actor=rec1,
            data={
                "candidate_name": "Rafael Silva",
                "email": "rafael.silva@demo.test",
                "source": Application.Source.OTHER,
            },
            now=now - timedelta(days=11),
        )
        self._advance_to(app18, "interview", rec1, now - timedelta(days=8), step_days=3)
        self._assign(app18, int3, rec1, now - timedelta(days=2), scheduled_at=sched_fri)

        # 19-22. Recent active applications in screening and applied.
        app19 = services.create_application(
            opening=opening_product,
            actor=rec2,
            data={
                "candidate_name": "Sofia Lindqvist",
                "email": "sofia.lindqvist@demo.test",
                "source": Application.Source.CAREERS_PAGE,
            },
            now=now - timedelta(days=7),
        )
        self._move(app19, "screening", rec2, now - timedelta(days=5))

        app20 = services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Tariq Hassan",
                "email": "tariq.hassan@demo.test",
                "source": Application.Source.REFERRAL,
            },
            now=now - timedelta(days=4),
        )
        self._move(app20, "screening", rec1, now - timedelta(days=2))

        services.create_application(
            opening=opening_data,
            actor=rec1,
            data={
                "candidate_name": "Uma Krishnan",
                "email": "uma.krishnan@demo.test",
                "source": Application.Source.LINKEDIN,
            },
            now=now - timedelta(days=2),
        )

        services.create_application(
            opening=opening_backend,
            actor=rec1,
            data={
                "candidate_name": "Victor Alvarez",
                "email": "victor.alvarez@demo.test",
                "source": Application.Source.CAREERS_PAGE,
            },
            now=now - timedelta(hours=4),
        )

        scenarios = [
            f"stalled 12 days in screening: {app17.candidate_name} (#{app17.pk})",
            f"stalled and dismissed: {app15.candidate_name} (#{app15.pk})",
            f"advanced after a dismissal and stalled again (alert is back): {app10.candidate_name} (#{app10.pk})",
            f"rejected from interview then reinstated to interview: {app12.candidate_name} (#{app12.pk})",
            f"rejected awaiting a decision: {app14.candidate_name} (#{app14.pk})",
            f"one application assigned to two interviewers: {app13.candidate_name} (#{app13.pk})",
            f"interviews scheduled this week: {app13.candidate_name} (#{app13.pk}), {app16.candidate_name} (#{app16.pk}), {app18.candidate_name} (#{app18.pk})",
            f"two hires this month: {app7.candidate_name} (#{app7.pk}), {app9.candidate_name} (#{app9.pk})",
            f"feedback on several timelines: #{app7.pk}, #{app9.pk}, #{app10.pk}, #{app11.pk}, #{app12.pk}, #{app13.pk}, #{app14.pk}, #{app15.pk}",
        ]
        self.stdout.write("Demo scenarios seeded:")
        for line in scenarios:
            self.stdout.write(f"  - {line}")

        numbers = selectors.dashboard_numbers(now=now)
        self.stdout.write("")
        self.stdout.write("Summary:")
        self.stdout.write(
            f"  Users: {User.objects.count()} "
            f"(recruiters: {len(RECRUITER_EMAILS)}, interviewers: {len(INTERVIEWER_EMAILS)})"
        )
        self.stdout.write(
            f"  Job openings: {JobOpening.objects.count()} "
            f"(open: {numbers['open_positions']}, archived: 1)"
        )
        self.stdout.write(
            f"  Applications: {Application.objects.count()} "
            f"(active: {numbers['active_applications']})"
        )
        self.stdout.write(f"  Assignments: {InterviewAssignment.objects.count()}")
        self.stdout.write(f"  Events: {ApplicationEvent.objects.count()}")
        self.stdout.write(f"  Alert dismissals: {AlertDismissal.objects.count()}")
        self.stdout.write(f"  Active stalled alerts: {selectors.stalled_applications(now=now).count()}")
        self.stdout.write(f"  Interviews this week: {numbers['interviews_this_week']}")
        self.stdout.write(f"  Hires this month: {numbers['hires_this_month']}")
