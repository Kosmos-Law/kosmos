import threading
from contextlib import contextmanager

_thread_locals = threading.local()


def get_current_user():
    """Get the current user from thread-local storage."""
    user = getattr(_thread_locals, "user", None)
    if user and hasattr(user, "is_authenticated") and user.is_authenticated:
        return user
    return None


def set_current_user(user):
    """Set the current user in thread-local storage (for management commands)."""
    _thread_locals.user = user


@contextmanager
def acting_as(user):
    """Name the acting user for the length of a save, where no signed-in
    request does: a call over the MCP server, whose request is anonymous.
    The audit fields (AuditMixin) and anything else that reads the
    current user, such as Task.save() working out who handed a task over,
    then see that user. The user named before is put back after."""
    before = getattr(_thread_locals, "user", None)
    _thread_locals.user = user
    try:
        yield
    finally:
        _thread_locals.user = before


class CurrentUserMiddleware:
    """
    Middleware that stores the current request user in thread-local storage.

    This allows models to automatically set created_by/updated_by fields
    without requiring explicit user passing through all view/form layers.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_locals.user = getattr(request, "user", None)
        try:
            response = self.get_response(request)
        finally:
            _thread_locals.user = None
        return response
