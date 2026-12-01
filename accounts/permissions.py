from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden


def require_role(role):
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.user.role != role:
                return HttpResponseForbidden("You do not have permission to do this.")
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
