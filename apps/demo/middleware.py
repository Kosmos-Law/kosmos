"""Demo mode's two middlewares.

SandboxMiddleware is first after SecurityMiddleware, so it runs before
anything reads the database: it finds the visitor's sandbox from a signed
cookie, starts one at /demo/start/, refuses what the demo does not offer,
and serves everything else from the sandbox (apps/demo/sandbox.py).

DemoUserMiddleware follows AuthenticationMiddleware and signs the visitor
in as the seeded user: there is no sign-in page in the demo.
"""

import json

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.core import signing
from django.http import HttpResponse
from django.template.loader import render_to_string

from apps.demo import DEMO_USER_EMAIL, sandbox

COOKIE = "kosmos_demo"
START_PATH = "/demo/start/"
DEFAULT_NEXT = "/matters/"

# What the start page may put in the browser's Appearance settings
# (static/js/theme-boot.js): the page that embeds the demo picks the theme.
APPEARANCE = {
    "theme": ("genmaicha", "cosmic", "prism"),
    "scheme": ("adapt", "light", "dark"),
    "sky": ("off", "still", "on"),
    "aurora": ("on", "off"),
}

# The navigation layout the start page may ask for (?nav=): the demo
# user's own setting, kept in the sandbox (Settings > Appearance).
NAV_LAYOUTS = ("vertical", "horizontal")

# Served without a sandbox: they read no visitor's data.
OPEN_PREFIXES = ("/static/", "/health/live/")

# Refused. Each of these either reaches out of the server on the visitor's
# say-so (a key, a server address, an OAuth client), is the sign-in
# machinery the demo has no use for, takes requests from other machines
# (the token APIs, the webhooks), or belongs to a module the seed leaves
# switched off (the case builder, Accounting) along with the switches.
BLOCKED_PREFIXES = (
    "/accounts/",
    "/admin/",
    "/mcp/",
    "/.well-known/",
    "/api/",
    "/webhooks/",
    "/case/",
    "/accounting/",
    "/settings/accounting/",
    "/settings/features/",
    "/settings/claude/",
    "/settings/integrations/",
    "/settings/google/",
    "/settings/quickbooks/",
    "/settings/notifications/",
    "/settings/security/",
)

NOT_IN_DEMO = "This is not available in the demo."
NO_UPLOADS = "The demo does not take uploaded files."


def _address(request):
    return request.headers.get("X-Real-IP") or request.META.get("REMOTE_ADDR", "")


def _set_nav_layout(sandbox_id, layout):
    """Give the sandbox's demo user the sidebar or the top bar."""
    with sandbox.activated(sandbox_id):
        get_user_model().objects.filter(email=DEMO_USER_EMAIL).update(nav_layout=layout)


def _safe_next(value):
    if value and value.startswith("/") and not value.startswith(("//", "/\\")):
        return value
    return DEFAULT_NEXT


def _page(request, status=200, **context):
    context.setdefault("start_path", START_PATH)
    return HttpResponse(render_to_string("demo/start.html", context), status=status)


def _refuse(request, message):
    if request.headers.get("HX-Request") == "true":
        response = HttpResponse(status=403)
        response["HX-Toast"] = json.dumps({"type": "error", "message": message})
        return response
    return _page(request, status=403, message=message, back=True)


class SandboxMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self._respond(request)
        # The demo is made to be framed, by the pages named in
        # DEMO_FRAME_ANCESTORS and no others.
        ancestors = " ".join(["'self'", *settings.DEMO_FRAME_ANCESTORS])
        response["Content-Security-Policy"] = f"frame-ancestors {ancestors}"
        if "X-Frame-Options" in response:
            del response["X-Frame-Options"]
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response

    def _sandbox(self, request):
        try:
            sandbox_id = signing.loads(
                request.COOKIES.get(COOKIE, ""),
                salt=COOKIE,
                max_age=settings.DEMO_MAX_AGE_HOURS * 3600,
            )
        except signing.BadSignature:
            return None
        return sandbox_id if sandbox.exists(sandbox_id) else None

    def _respond(self, request):
        path = request.path
        if path == "/robots.txt":
            return HttpResponse(
                "User-agent: *\nDisallow: /\n", content_type="text/plain"
            )
        if path.startswith(OPEN_PREFIXES):
            return self.get_response(request)
        sandbox_id = self._sandbox(request)
        if path == START_PATH:
            return self._start(request, sandbox_id)
        if sandbox_id is None:
            # No sandbox, or one that has been reaped: offer a fresh one.
            if request.headers.get("HX-Request") == "true":
                response = HttpResponse(status=200)
                response["HX-Redirect"] = START_PATH
                return response
            return _page(request, expired=COOKIE in request.COOKIES)
        if path.startswith(BLOCKED_PREFIXES):
            return _refuse(request, NOT_IN_DEMO)
        if request.method == "POST" and request.FILES:
            return _refuse(request, NO_UPLOADS)
        sandbox.touch(sandbox_id)
        with sandbox.activated(sandbox_id):
            return self.get_response(request)

    def _start(self, request, sandbox_id):
        """Give the visitor a sandbox (a new one with ?fresh=1), set the
        theme and the navigation layout the embedding page asked for, and
        send them in."""
        if sandbox_id and request.GET.get("fresh"):
            sandbox.drop(sandbox_id)
            sandbox_id = None
        if sandbox_id is None:
            try:
                sandbox_id = sandbox.create(_address(request))
            except sandbox.Busy:
                return _page(request, status=503, busy=True)
        if request.GET.get("nav") in NAV_LAYOUTS:
            _set_nav_layout(sandbox_id, request.GET["nav"])
        appearance = {
            key: request.GET[key]
            for key, allowed in APPEARANCE.items()
            if request.GET.get(key) in allowed
        }
        response = _page(
            request,
            entering=True,
            appearance=appearance,
            next=_safe_next(request.GET.get("next")),
        )
        response.set_cookie(
            COOKIE,
            signing.dumps(sandbox_id, salt=COOKIE),
            max_age=settings.DEMO_MAX_AGE_HOURS * 3600,
            httponly=True,
            secure=settings.SESSION_COOKIE_SECURE,
            samesite=settings.SESSION_COOKIE_SAMESITE,
        )
        return response


class DemoUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if sandbox.current() and not request.user.is_authenticated:
            user = (
                get_user_model()
                .objects.filter(email=DEMO_USER_EMAIL, is_active=True)
                .first()
            )
            if user is not None:
                login(request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
        return self.get_response(request)
