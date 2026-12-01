from pipeline.models import Application

STALL_DAYS = 10


def visible_applications(user):
    if not user.is_authenticated:
        return Application.objects.none()
    if user.role == "recruiter":
        return Application.objects.all()
    return Application.objects.filter(assignments__interviewer=user)
