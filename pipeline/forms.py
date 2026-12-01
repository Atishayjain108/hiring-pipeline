from django import forms

from accounts.models import User
from pipeline.models import Application, JobOpening


class JobOpeningForm(forms.ModelForm):
    class Meta:
        model = JobOpening
        fields = ["title", "department", "description", "status"]


class ApplicationForm(forms.ModelForm):
    class Meta:
        model = Application
        fields = ["candidate_name", "email", "source", "notes"]

    def __init__(self, *args, opening=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.opening = opening

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        is_active = not self.instance.pk or (
            self.instance.stage != Application.Stage.REJECTED
        )
        # Check before saving so users get a form error; the DB unique index remains the safety net.
        if self.opening is not None and is_active:
            duplicate_qs = (
                Application.objects.filter(
                    job_opening=self.opening,
                    email__iexact=email,
                )
                .exclude(stage=Application.Stage.REJECTED)
            )
            if self.instance.pk:
                duplicate_qs = duplicate_qs.exclude(pk=self.instance.pk)
            if duplicate_qs.exists():
                raise forms.ValidationError(
                    "An active application with this email already exists for this opening."
                )
        return email


class AssignInterviewerForm(forms.Form):
    interviewer = forms.ModelChoiceField(
        queryset=User.objects.filter(role=User.Role.INTERVIEWER).order_by("username"),
    )
    scheduled_at = forms.DateTimeField(
        required=False,
        # Accept both HTML5 datetime-local ("T" separator) and plain space-separated strings.
        input_formats=[
            "%Y-%m-%dT%H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
        ],
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )


class FeedbackForm(forms.Form):
    body = forms.CharField(
        label="Feedback",
        widget=forms.Textarea(attrs={"rows": 4}),
    )
    recommendation = forms.CharField(
        max_length=50,
        required=False,
        help_text="Optional (e.g. Strong yes, Yes, No)",
    )
