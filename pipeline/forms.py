from django import forms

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
