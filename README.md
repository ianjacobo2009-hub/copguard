<p align="center">
  <img src="assets/icon.png" width="96" alt="COPGuard icon">
</p>

<h1 align="center">COPGuard</h1>

<p align="center">
  <b>COP/USD exchange-rate risk, measured properly.</b><br>
  A desktop app that tells a Colombian company or investor how much the peso–dollar rate could cost them, and how to hedge it.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white">
  <img alt="Qt" src="https://img.shields.io/badge/Desktop-PySide6%20%2F%20Qt-41CD52?logo=qt&logoColor=white">
  <img alt="Platforms" src="https://img.shields.io/badge/macOS%20%7C%20Windows%20%7C%20Linux-lightgrey">
  <img alt="Claude" src="https://img.shields.io/badge/AI%20briefing-Claude-D97757?logo=anthropic&logoColor=white">
  <img alt="Languages" src="https://img.shields.io/badge/ES%20%7C%20EN-bilingual-blue">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-blue">
  <img alt="Tests" src="https://img.shields.io/badge/tests-16%20passing-brightgreen">
</p>

<p align="center"><img src="docs/home.png" width="760" alt="COPGuard home screen"></p>
<p align="center"><img src="docs/dashboard.png" width="760" alt="COPGuard dashboard"></p>

## Why

If you get paid in dollars and spend in pesos (an exporter, a freelancer with US clients, an investor), a 10% move in the TRM is a 10% hit to your income. Most tools give a gut feeling about where the dollar is going. COPGuard puts a number on the risk instead, using 20 years of the official exchange rate:

- **How much could I lose?** Value at Risk and expected shortfall, in pesos.
- **How likely is a big move?** 10,000 simulated paths for the TRM.
- **What would a crisis do to me?** The real moves from 2008, 2015, 2020, 2022 and 2023, replayed on today's position.
- **What should I do about it?** A hedge ratio, the forward price, and what an option would cost.

## Features

| | |
|---|---|
| **Official data** | The full TRM history from the Superintendencia Financiera (datos.gov.co), about 4,900 business days since 2006. No API key. Cached, so it also works offline. |
| **GARCH(1,1)** | Volatility model fitted by maximum likelihood on the real series each time you run it. It reports persistence, half-life, and current vs long-run volatility. |
| **Monte Carlo** | 10,000 paths with filtered historical simulation: shocks are resampled from the model's own residuals, so the fat tails of the real peso carry into the forecast. |
| **VaR and CVaR** | At 90/95/99%, over 1 to 90 days, with a parametric VaR alongside for comparison. |
| **Hedging** | Forward rate from covered interest parity, an at-the-money option price (Garman-Kohlhagen), and VaR before and after hedging. |
| **Stress tests** | The worst real move against *your* side of the trade inside each crisis window. |
| **Outlook** | Five transparent signals (momentum, mean reversion, carry, volatility regime, 1-year valuation). Confidence is capped at 70%, and the scenario probabilities add up to 100%. |
| **Briefing** | A plain-language summary of the analysis. With a Claude API key (Settings, kept in the system keychain) it is written by Claude Opus 5.6; without one it is built from the numbers. |
| **Daily email** | Sign in with Google (the same Blue Peak account as Market Pulse) and get the day's TRM and the risk on your exposure every weekday at about 7:00 a.m. Bogotá time. |
| **Spanish and English** | The whole screen, the briefing and the email. |
| **Reports** | Copy or export a Markdown report. Works for receivables *and* payables. |

## Install

**Download:** grab the latest build for Mac or Windows from [Releases](../../releases).

> On macOS the app isn't notarized yet. The first time, right-click it and choose **Open**.

**From source:**

```bash
git clone https://github.com/ianjacobo2009-hub/copguard.git
cd copguard
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m copguard                       # desktop app
python -m copguard --cli --usd 250000 --days 90 --confidence 0.99   # report in the terminal
```

Interest rates (Banco de la República and the Fed) are used for the forward and the carry. The defaults were checked on 22 December 2026 (BanRep 12.50%, Fed 4.00–4.25%, midpoint 4.13%); update them under **Settings** when the central banks move.

## How the numbers are made

1. **Returns.** Daily log changes of the TRM. Each official rate is assigned to the days it was actually in force, so weekend rates don't erase Mondays.
2. **Volatility.** GARCH(1,1), `σ²ₜ₊₁ = ω + α·εₜ² + β·σ²ₜ`, fitted on the last ~10 years. The forecast mean-reverts to `ω / (1 − α − β)`.
3. **Simulation.** Each path draws standardized residuals from history and updates the variance day by day, for 10,000 paths.
4. **Risk.** P&L = exposure × (TRM at the horizon − TRM today), with the sign flipped for a payable. VaR is the loss at the chosen percentile; CVaR is the average loss beyond it.
5. **Hedge.** Forward `F = S · (1 + i_COP·t) / (1 + i_USD·t)`. The hedge ratio scales with your confidence level and the volatility regime.
6. **Stress.** Peak-to-trough (or trough-to-peak) of the real TRM inside each crisis window, applied to today's exposure.

Run the tests with `pip install pytest && python -m pytest -q`. They check that GARCH recovers known parameters, VaR is below CVaR, scenarios add up to 100% and move with the signals, hedging lowers VaR (forward points included), payables mirror receivables, option put-call parity holds, and the report, email and briefing build in both languages.

## Version 2.1

- **New design:** IBM Plex and Instrument Serif type, warm paper with COPGuard's navy and copper, a photo home screen with the exposure form, and one scrolling dashboard instead of tabs. New icon.
- **Fixes:**
  - The scenario probabilities were always 20 / 60 / 20, because they were cut at the simulation's own percentiles. They now use fixed bands around today's TRM, so they move with the signals.
  - When you typed your own TRM, the scenarios were still built from the official one. They now start from the TRM you entered.
  - The VaR with a forward hedge ignored the forward points the hedge earns or pays.
  - The volatility regime was ranked against 20 years of history while the model it sits next to uses 10. Both use 10 now.
  - The same TRM appeared as 3,421.17 in one place and 3.421,17 in another. Peso amounts and the TRM now always use Colombian separators.
  - The default rates (9.25% and 3.75%) were out of date. They are now 12.50% and 4.13%, and untouched old defaults are replaced automatically.
  - Opening the app downloaded the full 20-year history every time. It now downloads only the last few weeks and merges them into the cache.
- **Accounts and daily email** (Supabase + Google sign-in), and the **Claude briefing**. See [docs/PRIVACY.md](docs/PRIVACY.md).

## From prototype to software

COPGuard started as a web prototype. This version is a full rewrite as a desktop app, and it fixes problems the prototype had:

- The forecast used an old exchange rate (3,778) while the live TRM was 3,288. Every number now comes from the same live rate.
- Scenario probabilities added up to 108%. They now come from the simulation and sum to 100%.
- Volatility, stress-test probabilities and the risk split were fixed numbers. They are now computed from the data on every run.

## Project layout

```
copguard/
  data.py         official TRM download, cleaning, cache, settings
  models.py       GARCH, simulation, VaR/CVaR, regime, carry, hedging, stress tests, outlook
  summary.py      the briefing (Claude, or built from the numbers)
  report.py       Markdown report and the HTML email
  cloud.py        Google sign-in and email settings (Supabase)
  daily_email.py  the weekday email job (GitHub Actions)
  app.py          the desktop interface (PySide6)
supabase/         database table and security rules
tools/make_icon.py draws the app icon
tests/            model tests
copguard.spec     PyInstaller build (Mac .app / Windows .exe)
```

## Disclaimer

COPGuard gives statistical estimates from historical data. It is not financial advice, and nobody can predict exchange rates reliably.

Fonts: IBM Plex Sans and Mono, Instrument Serif (SIL Open Font License, in `assets/fonts`). Home photo: Bogotá from Usaquén by Alejandro Turola, CC0, via Wikimedia Commons.

---

Built by **Ian** · [Blue Peak AI & Finance Solutions](https://github.com/ianjacobo2009-hub)
