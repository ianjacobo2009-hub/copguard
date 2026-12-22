"""Send the daily COPGuard email to everyone who turned it on.

Runs from GitHub Actions on weekday mornings (see .github/workflows/daily-email.yml). Each person gets today's
official TRM and the risk numbers for the exposure they saved in the app. Needs these environment variables, kept as
repository secrets:
  COPGUARD_SUPABASE_URL         the project URL (shared with Market Pulse)
  SUPABASE_SECRET_KEY           secret (service role) key: reads all subscribers, bypassing row-level security
  SMTP_USER, SMTP_PASSWORD      the Gmail address and its app password (not the account password)
  ANTHROPIC_API_KEY             optional: Claude writes the briefing; without it the briefing is built from the numbers

`python -m copguard.daily_email --dry-run` builds the emails and prints who would get them, without sending.
"""
from __future__ import annotations

import argparse
import json
import os
import smtplib
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import date
from email.message import EmailMessage
from email.utils import formataddr

from .cloud import tls
from .data import load_settings, load_trm
from .fmt import trm
from .models import run_analysis
from .report import email_html, markdown
from .summary import ai_summary

SMTP_HOST, SMTP_PORT = os.environ.get("SMTP_HOST", "smtp.gmail.com"), int(os.environ.get("SMTP_PORT", "465"))
TABLE = "copguard_subscriptions"


def _rest(method: str, path: str, body=None):
    url = os.environ["COPGUARD_SUPABASE_URL"].rstrip("/") + path
    key = os.environ["SUPABASE_SECRET_KEY"]
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"apikey": key, "Authorization": f"Bearer {key}",
                                          "Content-Type": "application/json", "Prefer": "return=minimal"})
    with urllib.request.urlopen(req, timeout=30, context=tls()) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def subscribers(today: date) -> list[dict]:
    rows = _rest("GET", f"/rest/v1/{TABLE}?daily_email=eq.true"
                        "&select=user_id,email,lang,exposure_usd,side,horizon_days,confidence,last_sent") or []
    return [r for r in rows if r.get("email") and r.get("last_sent") != today.isoformat()]   # safe to re-run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    # Until the repository secrets are added, skip with a visible warning instead of failing every weekday.
    needed = ["COPGUARD_SUPABASE_URL", "SUPABASE_SECRET_KEY"] + ([] if args.dry_run else ["SMTP_USER", "SMTP_PASSWORD"])
    missing = [k for k in needed if not os.environ.get(k)]
    if missing:
        print(f"::warning::Daily email skipped: missing repository secret(s) {', '.join(missing)}")
        return 0
    today = date.today()
    subs = subscribers(today)
    print(f"{len(subs)} subscriber(s) to email")
    if not subs:
        return 0
    series = load_trm(refresh=True)
    rates = load_settings()
    built: dict[tuple, tuple] = {}
    for s in subs:
        k = (float(s["exposure_usd"]), s["side"], int(s["horizon_days"]), float(s["confidence"]), s["lang"])
        if k in built:
            continue
        usd, side, days, conf, lang = k
        a = run_analysis(series, usd, days, conf, side, col_rate=rates["col_rate"], us_rate=rates["us_rate"])
        text, src = ai_summary(a, lang)
        es = lang == "es"
        note = ("Para dejar de recibirlo, apágalo en COPGuard → Cuenta." if es
                else "To stop these emails, turn them off in COPGuard → Account.")
        chg = f" ({a.change_1d:+.2%})" if a.change_1d is not None else ""
        subject = (f"COPGuard · TRM {trm(a.spot)}{chg} · VaR {days} días" if es
                   else f"COPGuard · TRM {trm(a.spot)}{chg} · your {days}-day risk")
        built[k] = (subject, markdown(a, text), email_html(a, text, lang, note))
        print(f"[{lang} {side} {days}d] briefing from {src}")
    if args.dry_run:
        for s in subs:
            print("would send to", s["email"], s["lang"])
        return 0
    user, pw = os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]
    sent = 0
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl.create_default_context()) as smtp:
        smtp.login(user, pw)
        for s in subs:
            k = (float(s["exposure_usd"]), s["side"], int(s["horizon_days"]), float(s["confidence"]), s["lang"])
            subject, text, html = built[k]
            m = EmailMessage()
            m["Subject"], m["From"], m["To"] = subject, formataddr(("COPGuard", user)), s["email"]
            m.set_content(text)
            m.add_alternative(html, subtype="html")
            try:
                smtp.send_message(m)
            except smtplib.SMTPException as e:
                print("failed:", s["email"], e, file=sys.stderr)
                continue
            _rest("PATCH", f"/rest/v1/{TABLE}?user_id=eq.{urllib.parse.quote(s['user_id'])}",
                  {"last_sent": today.isoformat()})
            sent += 1
    print(f"sent {sent} of {len(subs)}")
    return 0 if sent == len(subs) else 1


if __name__ == "__main__":
    sys.exit(main())
