"""Demo mode's gatekeeping, without a sandbox database: the sandbox layer
(clone, drop, connection switch) is stubbed, and what is checked is which
requests reach the application at all."""

from contextlib import contextmanager

import pytest
from django.core import signing
from django.http import HttpResponse
from django.test import RequestFactory

from apps.demo import middleware, sandbox

SANDBOX = "0123456789abcdef"


@pytest.fixture
def demo(settings, monkeypatch):
    settings.DEMO_FRAME_ANCESTORS = ["https://kosmos.example"]
    settings.DEMO_MAX_AGE_HOURS = 8
    served = []

    @contextmanager
    def activated(sandbox_id):
        served.append(sandbox_id)
        yield

    monkeypatch.setattr(sandbox, "exists", lambda sandbox_id: sandbox_id == SANDBOX)
    monkeypatch.setattr(sandbox, "touch", lambda sandbox_id: None)
    monkeypatch.setattr(sandbox, "activated", activated)
    monkeypatch.setattr(sandbox, "create", lambda address: SANDBOX)
    monkeypatch.setattr(sandbox, "drop", lambda sandbox_id: served.append("dropped"))
    monkeypatch.setattr(
        middleware,
        "_set_nav_layout",
        lambda sandbox_id, layout: served.append(("nav", sandbox_id, layout)),
    )
    handler = middleware.SandboxMiddleware(lambda request: HttpResponse("app"))
    return handler, served


def _request(path, method="get", cookie=True, **extra):
    request = getattr(RequestFactory(), method)(path, **extra)
    if cookie:
        request.COOKIES[middleware.COOKIE] = signing.dumps(
            SANDBOX, salt=middleware.COOKIE
        )
    return request


def test_a_visitor_without_a_sandbox_is_offered_one(demo):
    handler, served = demo
    response = handler(_request("/matters/", cookie=False))
    assert served == []
    assert b"Start the demo" in response.content


def test_a_forged_cookie_is_no_sandbox(demo):
    handler, served = demo
    request = _request("/matters/", cookie=False)
    request.COOKIES[middleware.COOKIE] = SANDBOX
    handler(request)
    assert served == []


def test_htmx_without_a_sandbox_is_sent_to_the_start(demo):
    handler, _ = demo
    response = handler(_request("/matters/", cookie=False, HTTP_HX_REQUEST="true"))
    assert response["HX-Redirect"] == middleware.START_PATH


def test_a_request_is_served_from_its_sandbox(demo):
    handler, served = demo
    response = handler(_request("/matters/"))
    assert served == [SANDBOX]
    assert response.content == b"app"


def test_start_makes_a_sandbox_and_sets_the_cookie(demo):
    handler, _ = demo
    response = handler(
        _request("/demo/start/?theme=prism&scheme=dark&sky=bogus", cookie=False)
    )
    cookie = response.cookies[middleware.COOKIE]
    assert signing.loads(cookie.value, salt=middleware.COOKIE) == SANDBOX
    assert cookie["httponly"]
    body = response.content.decode()
    assert '"theme": "prism"' in body and '"scheme": "dark"' in body
    assert "bogus" not in body
    # The app's theme script runs before the choice is written: its
    # first-visit migration would otherwise undo it.
    assert body.index("js/theme-boot.js") < body.index("demo-appearance').textContent")


def test_start_sets_the_navigation_layout_asked_for(demo):
    handler, served = demo
    handler(_request("/demo/start/?nav=horizontal"))
    assert served == [("nav", SANDBOX, "horizontal")]


def test_start_ignores_a_navigation_layout_it_does_not_know(demo):
    handler, served = demo
    handler(_request("/demo/start/?nav=diagonal"))
    handler(_request("/demo/start/"))
    assert served == []


def test_start_fresh_drops_the_old_sandbox(demo):
    handler, served = demo
    handler(_request("/demo/start/?fresh=1"))
    assert served == ["dropped"]


@pytest.mark.parametrize(
    "target", ["https://evil.example/", "//evil.example/", "/\\evil.example", ""]
)
def test_start_only_goes_on_to_a_path_of_its_own(demo, target):
    assert middleware._safe_next(target) == middleware.DEFAULT_NEXT
    assert middleware._safe_next("/tasks/") == "/tasks/"


@pytest.mark.parametrize(
    "path",
    [
        "/accounts/login/",
        "/settings/integrations/",
        "/settings/claude/",
        "/settings/features/",
        "/mcp/sse",
        "/api/inbound-email/",
        "/webhooks/stripe/",
        "/case/3/documents/",
    ],
)
def test_what_reaches_outside_is_refused(demo, path):
    handler, served = demo
    response = handler(_request(path))
    assert response.status_code == 403
    assert served == []


def test_uploads_are_refused(demo):
    from django.core.files.uploadedfile import SimpleUploadedFile

    handler, served = demo
    request = _request(
        "/matters/", method="post", data={"f": SimpleUploadedFile("a.txt", b"x")}
    )
    assert handler(request).status_code == 403
    assert served == []


def test_only_the_named_pages_may_frame_the_demo(demo):
    handler, _ = demo
    response = handler(_request("/matters/"))
    assert (
        response["Content-Security-Policy"]
        == "frame-ancestors 'self' https://kosmos.example"
    )
    assert "X-Frame-Options" not in response
    assert response["X-Robots-Tag"] == "noindex, nofollow"


def test_cache_keys_are_kept_apart_by_sandbox(monkeypatch):
    monkeypatch.setattr(sandbox._local, "sandbox", "aaaa", raising=False)
    one = sandbox.cache_key("k", "", 1)
    monkeypatch.setattr(sandbox._local, "sandbox", "bbbb", raising=False)
    assert one != sandbox.cache_key("k", "", 1)
