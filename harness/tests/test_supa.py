import json

import httpx
import pytest

from conifer_harness.supa import AdminClient, AuthClient, AuthError, Rest, RestError, Session
from conifer_harness.testusers import is_test_email
from conifer_harness.testusers import test_emails as make_test_emails

URL = "https://proj.supabase.co"
SESSION_BODY = {
    "access_token": "at",
    "refresh_token": "rt",
    "expires_in": 3600,
    "user": {"id": "uid-1", "email": "a@example.com"},
}


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_send_code_asks_supabase_for_an_email_code():
    seen = {}

    def handler(req):
        seen.update(path=req.url.path, body=json.loads(req.content), key=req.headers["apikey"])
        return httpx.Response(200, json={})

    AuthClient(URL, "sb_publishable_x", client(handler)).send_code(" A@Example.com ")
    assert seen == {
        "path": "/auth/v1/otp",
        "body": {"email": "a@example.com", "create_user": False},
        "key": "sb_publishable_x",
    }


def test_new_style_keys_are_not_sent_as_bearer_tokens_but_legacy_jwts_are():
    headers = {}

    def handler(req):
        headers.update(req.headers)
        return httpx.Response(200, json={})

    AuthClient(URL, "sb_publishable_x", client(handler)).send_code("a@example.com")
    assert "authorization" not in headers
    AuthClient(URL, "eyJlegacy", client(handler)).send_code("a@example.com")
    assert headers["authorization"] == "Bearer eyJlegacy"


@pytest.mark.parametrize("email", ["", "nope", "a@b"])
def test_send_code_rejects_bad_email_without_calling_supabase(email):
    def handler(req):
        raise AssertionError("should not be called")

    with pytest.raises(AuthError):
        AuthClient(URL, "k", client(handler)).send_code(email)


def test_rate_limited():
    with pytest.raises(AuthError, match="Too many"):
        AuthClient(URL, "k", client(lambda r: httpx.Response(429, json={"msg": "slow down"}))).send_code(
            "a@b.co"
        )


def test_verify_code_returns_a_session():
    def handler(req):
        assert req.url.path == "/auth/v1/verify"
        assert json.loads(req.content) == {"type": "email", "email": "a@example.com", "token": "123456"}
        return httpx.Response(200, json=SESSION_BODY)

    s = AuthClient(URL, "k", client(handler)).verify_code("a@example.com", " 123456 ")
    assert (s.access_token, s.user_id, s.email) == ("at", "uid-1", "a@example.com")
    assert not s.expiring()


@pytest.mark.parametrize("code", ["12345", "abcdef", "1234567"])
def test_verify_rejects_malformed_codes_locally(code):
    with pytest.raises(AuthError, match="6 digits"):
        AuthClient(URL, "k", client(lambda r: httpx.Response(200))).verify_code("a@b.co", code)


def test_wrong_or_expired_code():
    h = lambda r: httpx.Response(403, json={"msg": "Token has expired or is invalid"})  # noqa: E731
    with pytest.raises(AuthError, match="wrong or has expired"):
        AuthClient(URL, "k", client(h)).verify_code("a@b.co", "000000")


def test_refresh_and_sign_out():
    calls = []

    def handler(req):
        calls.append((req.url.path, req.url.params.get("grant_type"), req.headers.get("authorization")))
        return httpx.Response(200, json=SESSION_BODY) if "token" in req.url.path else httpx.Response(204)

    auth = AuthClient(URL, "k", client(handler))
    old = Session("old", "rt0", 0, "uid-1", "a@example.com")
    assert old.expiring()
    assert auth.refresh(old).access_token == "at"
    auth.sign_out(old)
    assert calls == [("/auth/v1/token", "refresh_token", None), ("/auth/v1/logout", None, "Bearer old")]


def test_rest_uses_the_users_token_and_reports_errors():
    def handler(req):
        assert req.headers["authorization"] == "Bearer at"
        if req.method == "GET":
            assert req.url.params["select"] == "*" and req.url.params["kind"] == "eq.model"
            return httpx.Response(200, json=[{"id": "p1"}])
        if req.method == "POST":
            assert req.headers["prefer"] == "return=representation"
            return httpx.Response(403, json={"message": "new row violates row-level security policy"})
        return httpx.Response(200, json=[])

    rest = Rest(URL, "k", Session("at", "rt", 9e9, "u", "e"), client(handler))
    assert rest.select("portfolios", {"kind": "eq.model"}) == [{"id": "p1"}]
    with pytest.raises(RestError) as err:
        rest.insert("portfolios", {"label": "x"})
    assert err.value.status == 403
    with pytest.raises(ValueError):
        rest.delete("portfolios", {})


def test_admin_creates_users_once_and_gets_codes():
    users = []

    def handler(req):
        if req.method == "GET":
            return httpx.Response(200, json={"users": users})
        if req.url.path.endswith("/admin/users"):
            body = json.loads(req.content)
            assert body["email_confirm"] is True
            users.append({"id": "new-id", "email": body["email"]})
            return httpx.Response(200, json=users[-1])
        if req.url.path.endswith("/generate_link"):
            assert json.loads(req.content)["type"] == "magiclink"
            return httpx.Response(200, json={"action_link": "…", "email_otp": "654321"})
        raise AssertionError(req.url)

    admin = AdminClient(URL, "sb_secret_x", client(handler))
    assert admin.ensure_user("Test-Adviser-1@example.com")["id"] == "new-id"
    assert admin.ensure_user("test-adviser-1@example.com")["id"] == "new-id"
    assert len(users) == 1
    assert admin.login_code("test-adviser-1@example.com") == "654321"


def test_test_addresses():
    assert make_test_emails(2, "example.com") == ["test-adviser-1@example.com", "test-adviser-2@example.com"]
    assert is_test_email("Test-Adviser-5@example.com", "example.com")
    assert not is_test_email("prithvi@example.com", "example.com")
    assert not is_test_email("test-adviser-1@example.com.evil.com", "example.com")


def test_invite_only_by_default():
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(422, json={"msg": "Signups not allowed for otp"})

    with pytest.raises(AuthError, match="hasn't been invited"):
        AuthClient(URL, "k", client(handler)).send_code("stranger@example.org")
    assert bodies[0]["create_user"] is False


def test_signup_can_be_allowed():
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={})

    AuthClient(URL, "k", client(handler), allow_signup=True).send_code("new@example.org")
    assert bodies[0]["create_user"] is True
