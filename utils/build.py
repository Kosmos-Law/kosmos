"""The build a server process is running, as a stamp that tells a page
it was loaded from an older one.

Navigation in the app is hx-boosted: a click swaps in the new page's body
and keeps the <head> the tab first loaded, its stylesheets and scripts
with it. After a deploy such a tab would go on with the old ones until a
hard refresh. So every response carries the stamp (BuildStampMiddleware)
and every page writes it into its <head> (base.html); js/build-check.js
compares the two on a boosted response and, when they differ, loads the
page in full instead of swapping it in.

The stamp is the newest modification time among the static files and the
templates, read once when the process starts. Every worker of one server
reads the same files and so the same stamp, which a start time would not
give; a deploy, which writes the files and restarts the server, changes
it.
"""

from pathlib import Path

from django.conf import settings

HEADER = "X-Kosmos-Build"

_SUFFIXES = {".css", ".js", ".html"}


def _stamp(roots):
    newest = 0
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.suffix in _SUFFIXES:
                try:
                    newest = max(newest, path.stat().st_mtime_ns)
                except OSError:
                    continue
    return format(newest, "x")


BUILD = _stamp(
    [Path(settings.BASE_DIR) / "static", Path(settings.BASE_DIR) / "templates"]
)


class BuildStampMiddleware:
    """Puts the running build's stamp on every response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response[HEADER] = BUILD
        return response
