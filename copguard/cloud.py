"""Account and daily-email settings, stored in Supabase.

Sign-in uses Google through Supabase Auth with PKCE, the flow meant for apps that can't keep a secret: the app opens
the browser, Google sends the person back to a small one-shot server on 127.0.0.1, and the app trades the one-time
code (plus the verifier only it knows) for a session. The refresh token is kept in the system keychain.

COPGuard shares one Blue Peak sign-in with Market Pulse (the same Supabase project and Google client); each app keeps
its own settings table. The Supabase URL and publishable key are public by design; what a signed-in person can read or
change is limited by row-level security in supabase/migrations.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

SUPABASE_URL = os.environ.get("COPGUARD_SUPABASE_URL", "https://rhgblqkrfbrgiojcfgta.supabase.co")
# Publishable key: safe to ship in the app. Row-level security decides what it can touch.
SUPABASE_KEY = os.environ.get("COPGUARD_SUPABASE_KEY", "sb_publishable_NUeWYKcyu4Zqpe15p4wp0w_G5PyrUJQ")
PORT = 53682            # the redirect URL allowed in Supabase Auth (shared with Market Pulse; sign-in takes seconds)
REDIRECT = f"http://127.0.0.1:{PORT}/callback"
KEYRING_SERVICE, KEYRING_ACCOUNT = "COPGuard", "supabase_refresh_token"


def tls() -> ssl.SSLContext:
    """HTTPS with Mozilla's certificate list from certifi. python.org builds of Python on macOS and frozen apps don't
    always find the system certificates, and plain urllib then fails every request."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


class CloudError(RuntimeError):
    pass


def configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _request(method: str, path: str, body=None, token: str | None = None, headers: dict | None = None, timeout=20):
    h = {"apikey": SUPABASE_KEY, "Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    h.update(headers or {})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(SUPABASE_URL.rstrip("/") + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=tls()) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise CloudError(f"Supabase {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise CloudError(f"Can't reach Supabase: {e.reason}") from None


# ------------------------------------------------------------------ session storage
def _save_refresh(token: str | None) -> None:
    try:
        import keyring
        if token:
            keyring.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, token)
        else:
            keyring.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
    except Exception:
        pass


def _load_refresh() -> str | None:
    try:
        import keyring
        return keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
    except Exception:
        return None


class Session:
    def __init__(self, data: dict):
        self.access_token = data["access_token"]
        self.refresh_token = data["refresh_token"]
        self.expires_at = time.time() + int(data.get("expires_in", 3600)) - 60
        u = data.get("user") or {}
        meta = u.get("user_metadata") or {}
        self.user_id = u.get("id", "")
        self.email = u.get("email", "")
        self.name = meta.get("full_name") or meta.get("name") or self.email
        self.avatar = meta.get("avatar_url") or meta.get("picture") or ""

    def token(self) -> str:
        if time.time() >= self.expires_at:
            fresh = _request("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": self.refresh_token})
            self.__init__(fresh)
            _save_refresh(self.refresh_token)
        return self.access_token


def restore() -> Session | None:
    """Sign back in silently with the saved refresh token, if there is one."""
    if not configured():
        return None
    rt = _load_refresh()
    if not rt:
        return None
    try:
        s = Session(_request("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": rt}))
    except CloudError:
        _save_refresh(None)
        return None
    _save_refresh(s.refresh_token)
    return s


# ------------------------------------------------------------------ Google sign-in (PKCE + loopback)
def _pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


PAGE = """<!doctype html><meta charset=utf-8><title>COPGuard</title>
<body style="font-family:-apple-system,Segoe UI,Helvetica,sans-serif;background:#f5f1e8;color:#16202b;
display:grid;place-items:center;height:100vh;margin:0"><div style="text-align:center">
<div style="font-family:Georgia,serif;font-size:34px;color:#1d3c5a">COPGuard</div><p>{msg}</p></div>"""


def sign_in_with_google(timeout: int = 180) -> Session:
    """Blocking: opens the browser and waits up to `timeout` seconds for the person to finish signing in."""
    if not configured():
        raise CloudError("Accounts aren't set up in this build yet.")
    verifier, challenge = _pkce()
    result: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not self.path.startswith("/callback"):
                self.send_response(404); self.end_headers(); return
            result["code"] = (q.get("code") or [""])[0]
            result["error"] = (q.get("error_description") or q.get("error") or [""])[0]
            ok = bool(result["code"])
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            msg = "You're signed in. You can close this tab and go back to the app." if ok else \
                f"Sign-in didn't finish: {result['error'] or 'no code returned'}."
            self.wfile.write(PAGE.format(msg=msg).encode())

        def log_message(self, *_):
            pass

    try:
        server = HTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        raise CloudError(f"Port {PORT} is busy. Finish or close any other COPGuard or Market Pulse sign-in and try "
                         "again.") from None
    server.timeout = 1
    url = (f"{SUPABASE_URL.rstrip('/')}/auth/v1/authorize?" + urllib.parse.urlencode({
        "provider": "google", "redirect_to": REDIRECT, "code_challenge": challenge, "code_challenge_method": "s256"}))
    webbrowser.open(url)
    deadline = time.time() + timeout
    try:
        while "code" not in result and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    if not result.get("code"):
        raise CloudError(result.get("error") or "Sign-in timed out.")
    s = Session(_request("POST", "/auth/v1/token?grant_type=pkce",
                         {"auth_code": result["code"], "code_verifier": verifier}))
    _save_refresh(s.refresh_token)
    return s


def sign_out(s: Session | None) -> None:
    if s:
        try:
            _request("POST", "/auth/v1/logout", token=s.access_token)
        except CloudError:
            pass
    _save_refresh(None)


# ------------------------------------------------------------------ daily email preference
FIELDS = "daily_email,lang,exposure_usd,side,horizon_days,confidence"
DEFAULT_SUB = {"daily_email": False, "lang": "en", "exposure_usd": 100000, "side": "receivable", "horizon_days": 30,
               "confidence": 0.95}


def get_subscription(s: Session) -> dict:
    rows = _request("GET", f"/rest/v1/copguard_subscriptions?user_id=eq.{s.user_id}&select={FIELDS}", token=s.token())
    return {**DEFAULT_SUB, **rows[0]} if rows else dict(DEFAULT_SUB)


def set_subscription(s: Session, daily_email: bool, lang: str, exposure_usd: float, side: str, horizon_days: int,
                     confidence: float) -> None:
    """Saves the email choice and the exposure the daily email is computed for. The database fills in the email
    from the signed-in account, so nobody can subscribe someone else's address."""
    _request("POST", "/rest/v1/copguard_subscriptions?on_conflict=user_id",
             {"user_id": s.user_id, "daily_email": bool(daily_email), "lang": lang if lang in ("en", "es") else "en",
              "exposure_usd": float(exposure_usd), "side": side if side in ("receivable", "payable") else "receivable",
              "horizon_days": int(horizon_days) if int(horizon_days) in (1, 10, 30, 90) else 30,
              "confidence": float(confidence) if float(confidence) in (0.90, 0.95, 0.99) else 0.95},
             token=s.token(), headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
