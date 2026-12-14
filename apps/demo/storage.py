import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage

from apps.demo import sandbox


class SandboxStorage(FileSystemStorage):
    """The default file storage in demo mode: each sandbox keeps its files
    (a generated invoice PDF, say) in a directory of its own, removed with
    the sandbox, so two visitors' files never share a path."""

    @property
    def base_location(self):
        return os.path.join(settings.MEDIA_ROOT, "demo", sandbox.current() or "_home")

    @property
    def location(self):
        return os.path.abspath(self.base_location)
