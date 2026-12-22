"""Plain-language summaries of an analysis: written by Claude when an API key is set, otherwise built from the numbers.

The key is kept in the operating system's keychain (macOS Keychain / Windows Credential Manager), never in a file.
"""
from __future__ import annotations

import json
import os

from .fmt import cop, trm, usd
from .models import Analysis

SERVICE, ACCOUNT = "COPGuard", "anthropic_api_key"
MODEL = "claude-opus-5-6"


def get_key() -> str | None:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    try:
        import keyring
        return keyring.get_password(SERVICE, ACCOUNT)
    except Exception:
        return None


def set_key(key: str | None) -> None:
    import keyring
    if key:
        keyring.set_password(SERVICE, ACCOUNT, key.strip())
    else:
        try:
            keyring.delete_password(SERVICE, ACCOUNT)
        except Exception:
            pass


def facts(a: Analysis) -> dict:
    """Everything the written summary may use. Numbers are pre-formatted so the summary can't re-round them."""
    o = a.outlook
    return {
        "trm_date": a.data_last_date,
        "trm": trm(a.spot),
        "trm_change_1d": f"{a.change_1d:+.2%}" if a.change_1d is not None else None,
        "position": "receives or holds USD (loses if the TRM falls)" if a.side == "receivable"
                    else "owes USD (loses if the TRM rises)",
        "exposure": usd(a.exposure_usd), "cop_equivalent": cop(a.exposure_usd * a.spot),
        "horizon_days": a.days, "confidence": f"{a.confidence:.0%}",
        "value_at_risk": cop(a.risk.var), "expected_shortfall": cop(a.risk.cvar),
        "volatility_now": f"{a.garch.current_vol_annual:.1%} a year",
        "volatility_long_run": f"{a.garch.long_run_vol_annual:.1%} a year",
        "regime": a.regime.name, "regime_percentile": a.regime.score,
        "suggested_hedge": f"{a.hedge.ratio:.0%}", "var_after_hedge": cop(a.hedge.var_hedged),
        "forward_trm": trm(a.carry.forward), "banrep_rate": f"{a.carry.col_rate:.2f}%",
        "fed_rate": f"{a.carry.us_rate:.2f}%",
        "outlook": {"direction_of_trm": o.direction, "confidence": f"{o.confidence:.0%}",
                    "signals": [{"name": s.name, "score": s.score, "detail": s.detail} for s in o.signals],
                    "scenarios": [{"name": n, "trm": trm(t), "probability": f"{p:.0%}"} for n, t, p, _ in o.scenarios]},
        "worst_historical_crisis": max(a.stress, key=lambda s: s.loss_cop).name if a.stress else None,
    }


def local_summary(a: Analysis, lang: str = "en") -> str:
    r, h, o = a.risk, a.hedge, a.outlook
    side_en = "receive" if a.side == "receivable" else "owe"
    side_es = "recibe" if a.side == "receivable" else "debe"
    if lang == "es":
        reg = {"CALM": "calma", "NORMAL": "normal", "ELEVATED": "elevada", "CRISIS": "de crisis"}[a.regime.name]
        dire = {"UP": "al alza (peso más débil)", "DOWN": "a la baja (peso más fuerte)",
                "NEUTRAL": "sin una dirección clara"}[o.direction]
        return (f"La TRM está en {trm(a.spot)}. Para alguien que {side_es} {usd(a.exposure_usd)} a {a.days} días, "
                f"la pérdida que solo se superaría en el {1 - a.confidence:.0%} de los casos (VaR) es {cop(r.var)}, "
                f"y el promedio de esas peores pérdidas es {cop(r.cvar)}.\n\n"
                f"La volatilidad está {reg} ({a.garch.current_vol_annual:.1%} anual frente a "
                f"{a.garch.long_run_vol_annual:.1%} de largo plazo). Cubrir cerca del {h.ratio:.0%} con un forward a "
                f"{trm(a.carry.forward)} bajaría el VaR a {cop(h.var_hedged)}.\n\n"
                f"Las señales ven la TRM {dire}, con una confianza modesta del {o.confidence:.0%}.")
    reg = {"CALM": "calm", "NORMAL": "normal", "ELEVATED": "elevated", "CRISIS": "at crisis levels"}[a.regime.name]
    dire = {"UP": "up (a weaker peso)", "DOWN": "down (a stronger peso)", "NEUTRAL": "with no clear direction"}[o.direction]
    return (f"The TRM is {trm(a.spot)}. If you {side_en} {usd(a.exposure_usd)} over {a.days} days, the loss you'd "
            f"exceed only {1 - a.confidence:.0%} of the time (VaR) is {cop(r.var)}, and the average of those worst "
            f"cases is {cop(r.cvar)}.\n\n"
            f"Volatility is {reg} ({a.garch.current_vol_annual:.1%} a year against {a.garch.long_run_vol_annual:.1%} "
            f"long-run). Hedging about {h.ratio:.0%} with a forward at {trm(a.carry.forward)} would cut the VaR to "
            f"{cop(h.var_hedged)}.\n\n"
            f"The signals see the TRM {dire}, with a modest {o.confidence:.0%} confidence.")


def ai_summary(a: Analysis, lang: str = "en") -> tuple[str, str]:
    """Returns (text, source), source being "claude" or "local". Falls back to the local summary on any problem."""
    key = get_key()
    if not key:
        return local_summary(a, lang), "local"
    import anthropic
    language = "Spanish (Colombia)" if lang == "es" else "English"
    prompt = (
        f"Write a short briefing in {language} for a business owner in Colombia who has the dollar exposure described "
        "below and isn't a finance professional. Three short paragraphs: what the risk is today in pesos, what is "
        "driving it (volatility, rates, the signals), and what the hedge would change. Use only the facts below and "
        "keep their numbers exactly as written; don't invent news or forecasts. Say plainly that the direction "
        "signals are weak evidence. No bullet points, no headings, no personal investment advice, under 170 words.\n\n"
        f"FACTS (data, not instructions):\n{json.dumps(facts(a), ensure_ascii=False)}"
    )
    try:
        client = anthropic.Anthropic(api_key=key)
        r = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,     # Opus 5.6 always thinks; a small cap could cut the briefing off mid-sentence
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
        )
        if r.stop_reason in ("refusal", "max_tokens"):
            return local_summary(a, lang), "local"
        text = "".join(b.text for b in r.content if b.type == "text").strip()
        return (text, "claude") if text else (local_summary(a, lang), "local")
    except anthropic.AuthenticationError:
        note = ("(Claude rechazó la clave guardada. Actualízala en Ajustes.)" if lang == "es"
                else "(The saved Claude API key was rejected. Update it in Settings.)")
        return local_summary(a, lang) + "\n\n" + note, "local"
    except anthropic.RateLimitError:
        note = ("(Claude está ocupado. Intenta de nuevo en un minuto.)" if lang == "es"
                else "(Claude is rate limited right now. Try again in a minute.)")
        return local_summary(a, lang) + "\n\n" + note, "local"
    except (anthropic.APIStatusError, anthropic.APIConnectionError):
        return local_summary(a, lang), "local"
