"""An analysis as Markdown (copy, export, the command line) and as an HTML email (the daily email)."""
from __future__ import annotations

import html
from datetime import datetime

from .fmt import cop, trm, usd  # noqa: F401  (cop and trm are re-exported for older imports)
from .models import Analysis


def markdown(a: Analysis, summary: str = "") -> str:
    g, r, o = a.garch, a.risk, a.outlook
    side = "receivable / investment (long USD)" if a.side == "receivable" else "payable (short USD)"
    L = [
        f"# COPGuard risk report",
        f"{datetime.now():%Y-%m-%d %H:%M} · data: {a.data_source}, {a.n_obs:,} days to {a.data_last_date}",
        "",
        f"**Exposure:** USD {a.exposure_usd:,.0f} {side} · **horizon:** {a.days} days · "
        f"**confidence:** {a.confidence:.0%} · **TRM:** {trm(a.spot)}",
        f"**COP equivalent:** {cop(a.exposure_usd * a.spot)}",
        "",
        *(["## Summary", summary, ""] if summary else []),
        "## Value at Risk",
        f"- VaR {a.confidence:.0%}: **{cop(r.var)}** (USD {r.var / a.spot:,.0f})",
        f"- Expected shortfall (CVaR): {cop(r.cvar)}",
        f"- Parametric (normal) VaR: {cop(r.parametric_var)}",
        f"- Horizon volatility: {r.horizon_vol:.2%}",
        "",
        "## Volatility (GARCH(1,1))",
        f"- Current {g.current_vol_annual:.2%} a year · long-run {g.long_run_vol_annual:.2%} · "
        f"persistence {g.persistence:.3f} · half-life {g.half_life_days:.0f} days",
        f"- Regime: **{a.regime.name}** ({a.regime.score}/100). {a.regime.note}",
        "",
        "## Monte Carlo (10,000 paths, filtered historical simulation)",
        "| Percentile | TRM | Change |", "|---|---|---|",
        *[f"| P{p} | {trm(v)} | {v / a.spot - 1:+.2%} |" for p, v in r.percentiles.items()],
        f"P(TRM lower) {r.p_down:.1%} · P(TRM higher) {r.p_up:.1%}",
        "",
        "## Hedging",
        f"- Recommended hedge: **{a.hedge.ratio:.0%}**. {a.hedge.explanation}",
        f"- VaR unhedged {cop(a.hedge.var_unhedged)} → hedged {cop(a.hedge.var_hedged)}",
        f"- Forward {trm(a.carry.forward)} ({"+" if a.carry.forward_points >= 0 else "-"}{trm(abs(a.carry.forward_points))} COP, {a.carry.forward_premium:+.2f}% a year); "
        f"forward points {'earned' if a.hedge.forward_pickup_cop >= 0 else 'paid'} on the hedged amount: {cop(abs(a.hedge.forward_pickup_cop))}",
        f"- At-the-money option premium for the hedged amount: {cop(a.hedge.put_premium_cop)}",
        "",
        "## Historical stress tests (real TRM moves)",
        "| Scenario | From | To | Move against you | Loss | Implied TRM |", "|---|---|---|---|---|---|",
        *[f"| {s.name} | {s.start} | {s.end} | {s.move:+.1%} | {cop(s.loss_cop)} | {trm(s.implied_trm)} |" for s in a.stress],
        "",
        f"## Outlook: TRM {o.direction} (confidence {o.confidence:.0%})",
        *[f"- {s.name} ({s.score:+d}): {s.detail}" for s in o.signals],
        "",
        "| Scenario | TRM | Probability | Change |", "|---|---|---|---|",
        *[f"| {n} | {trm(t)} | {p:.0%} | {c:+.2%} |" for n, t, p, c in o.scenarios],
        "",
        "_Statistical estimates from historical data. Not financial advice._",
    ]
    return "\n".join(L)


# ------------------------------------------------------------------ daily email
INK, MUTED, LINE, PAPER, ACCENT, COPPER = "#16202b", "#66707a", "#e6e0d3", "#f5f1e8", "#1d3c5a", "#b8692e"
UP, DOWN = "#127a55", "#b3261e"


def email_html(a: Analysis, summary: str, lang: str = "en", note: str = "") -> str:
    """A plain, table-based email that renders in Gmail, Outlook and Apple Mail (no external CSS or scripts)."""
    es, e = lang == "es", html.escape
    o, r, h = a.outlook, a.risk, a.hedge
    paras = "".join(f"<p style='margin:0 0 12px'>{e(x)}</p>" for x in summary.split("\n") if x.strip())
    chg = ""
    if a.change_1d is not None:
        col = DOWN if a.change_1d > 0 else UP          # a rising TRM is a weaker peso
        chg = f"<span style='color:{col};font-size:15px'>{a.change_1d:+.2%}</span>"
    reg = {"CALM": ("Calma", "Calm"), "NORMAL": ("Normal", "Normal"), "ELEVATED": ("Elevada", "Elevated"),
           "CRISIS": ("Crisis", "Crisis")}[a.regime.name][0 if es else 1]
    dire = {"UP": ("Al alza", "Up"), "DOWN": ("A la baja", "Down"), "NEUTRAL": ("Neutral", "Neutral")}[o.direction][0 if es else 1]
    side = (("recibe" if a.side == "receivable" else "debe") if es else
            ("receivable" if a.side == "receivable" else "payable"))
    t = (dict(title="COPGuard", trm="TRM vigente", risk="Su riesgo", var="VaR", cvar="Pérdida esperada en la cola",
              hedge="Cobertura sugerida", after="VaR con cobertura", regime="Volatilidad", outlook="Perspectiva de la TRM",
              scen="Escenarios", exp=f"{usd(a.exposure_usd)} ({side}) · {a.days} días · {a.confidence:.0%}",
              foot="TRM oficial de la Superintendencia Financiera (datos.gov.co). Estimaciones estadísticas, no "
                   "asesoría financiera.") if es else
         dict(title="COPGuard", trm="TRM in force", risk="Your risk", var="VaR", cvar="Expected shortfall",
              hedge="Suggested hedge", after="VaR with the hedge", regime="Volatility", outlook="TRM outlook",
              scen="Scenarios", exp=f"{usd(a.exposure_usd)} {side} · {a.days} days · {a.confidence:.0%}",
              foot="Official TRM from the Superintendencia Financiera (datos.gov.co). Statistical estimates, "
                   "not financial advice."))
    row = lambda k, v: (f"<tr><td style='padding:7px 0;border-bottom:1px solid {LINE};color:{MUTED}'>{k}</td>"
                        f"<td align='right' style='padding:7px 0;border-bottom:1px solid {LINE};"
                        f"font-family:Menlo,monospace'>{v}</td></tr>")
    scen = "".join(row(e(n), f"{trm(x, 0)} · {p:.0%}") for n, x, p, _ in o.scenarios)
    return f"""<!doctype html><html><body style="margin:0;background:{PAPER};font-family:-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:{INK}">
<table width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER}"><tr><td align="center" style="padding:24px 12px">
<table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid {LINE};border-radius:12px">
<tr><td style="padding:28px 32px 6px"><div style="font-family:Georgia,'Times New Roman',serif;font-size:30px">{t['title']}</div>
<div style="color:{MUTED};font-size:13px;margin-top:4px">{e(a.data_last_date)}</div></td></tr>
<tr><td style="padding:14px 32px"><div style="font-size:12px;letter-spacing:1px;color:{COPPER};text-transform:uppercase">{t['trm']}</div>
<div style="font-size:34px;font-family:Menlo,monospace;color:{ACCENT}">{trm(a.spot)} {chg}</div></td></tr>
<tr><td style="padding:6px 32px;font-size:15px;line-height:1.55">{paras}</td></tr>
<tr><td style="padding:8px 32px"><div style="font-weight:600;margin-bottom:2px">{t['risk']}</div>
<div style="color:{MUTED};font-size:13px;margin-bottom:6px">{e(t['exp'])}</div>
<table width="100%" cellpadding="0" cellspacing="0" style="font-size:14px">
{row(t['var'], cop(r.var))}{row(t['cvar'], cop(r.cvar))}{row(t['hedge'], f"{h.ratio:.0%}")}{row(t['after'], cop(h.var_hedged))}
{row(t['regime'], f"{reg} · {a.garch.current_vol_annual:.1%}")}{row(t['outlook'], f"{dire} · {o.confidence:.0%}")}</table></td></tr>
<tr><td style="padding:14px 32px"><div style="font-weight:600;margin-bottom:6px">{t['scen']} ({a.days} {'días' if es else 'days'})</div>
<table width="100%" cellpadding="0" cellspacing="0" style="font-size:14px">{scen}</table></td></tr>
<tr><td style="padding:16px 32px 28px;color:{MUTED};font-size:12px">{t['foot']}<br>{e(note)}</td></tr>
</table></td></tr></table></body></html>"""
