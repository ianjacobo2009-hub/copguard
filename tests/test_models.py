import numpy as np
import pytest

from copguard.data import synthetic_trm
from copguard.models import (carry_analysis, fit_garch, garman_kohlhagen, run_analysis, simulate_paths,
                             stress_tests)


@pytest.fixture(scope="module")
def trm():
    return synthetic_trm(days=3000, seed=3)


def test_garch_recovers_parameters(trm):
    g = fit_garch(trm.log_returns)
    assert 0.03 < g.alpha < 0.15
    assert 0.80 < g.beta < 0.96
    assert g.persistence < 1


def test_simulation_is_centered(trm):
    g = fit_garch(trm.log_returns)
    term = simulate_paths(g, 4000.0, 30, 20000, seed=1)
    assert abs(np.median(term) / 4000 - 1) < 0.01


def test_var_and_cvar_ordering(trm):
    a = run_analysis(trm, 100000, 30, 0.95)
    assert a.risk.var > 0
    assert a.risk.cvar >= a.risk.var
    a99 = run_analysis(trm, 100000, 30, 0.99)
    assert a99.risk.var > a.risk.var


def test_scenarios_add_up_to_one(trm):
    a = run_analysis(trm, 100000, 30, 0.95)
    assert sum(p for _, _, p, _ in a.outlook.scenarios) == pytest.approx(1.0)
    lo, base, hi = (t for _, t, _, _ in a.outlook.scenarios)
    assert lo < base < hi


def test_hedge_reduces_var(trm):
    a = run_analysis(trm, 100000, 30, 0.95)
    assert a.hedge.var_hedged < a.hedge.var_unhedged


def test_payable_is_mirror(trm):
    r = run_analysis(trm, 100000, 30, 0.95, side="receivable")
    p = run_analysis(trm, 100000, 30, 0.95, side="payable")
    assert np.allclose(r.risk.pnl, -p.risk.pnl)


def test_forward_above_spot_when_colombian_rates_higher():
    c = carry_analysis(4000, 90, 9.0, 4.0, 1000)
    assert c.forward > 4000 and c.forward_points > 0


def test_put_call_parity():
    s, k, d, v, rd, rf = 4000, 4100, 90, 0.12, 9.0, 4.0
    c = garman_kohlhagen(s, k, d, v, rd, rf, call=True)
    p = garman_kohlhagen(s, k, d, v, rd, rf, call=False)
    t = d / 365
    assert c - p == pytest.approx(s * np.exp(-rf / 100 * t) - k * np.exp(-rd / 100 * t), rel=1e-9)


def test_stress_moves_are_against_position(trm):
    for row in stress_tests(trm.rates, 1000, 4000, "receivable"):
        assert row.move <= 0


# ---- 2.1.0 fixes
def test_scenarios_follow_the_signals_and_add_up(trm):
    from copguard.models import outlook, fit_garch, carry_analysis
    g = fit_garch(trm.log_returns)
    car = carry_analysis(trm.last, 30, 12.5, 4.13, 100000)
    o = outlook(trm.rates, g, car, 30)
    probs = [p for _, _, p, _ in o.scenarios]
    assert abs(sum(probs) - 1) < 1e-9
    # The old version split at the simulation's own 20th/80th percentiles, so it always showed 20/60/20.
    assert not all(abs(p - q) < 0.005 for p, q in zip(probs, (0.2, 0.6, 0.2)))


def test_scenarios_start_from_the_trm_the_person_entered(trm):
    a = run_analysis(trm, 100000, 30, 0.95, spot=trm.last * 1.2)
    base = a.outlook.scenarios[1][1]
    assert abs(base / (trm.last * 1.2) - 1) < 0.02


def test_hedged_var_counts_the_forward_points(trm):
    a = run_analysis(trm, 100000, 30, 0.95, "receivable", col_rate=12.5, us_rate=4.13)
    b = run_analysis(trm, 100000, 30, 0.95, "payable", col_rate=12.5, us_rate=4.13)
    # Same simulated paths; a receivable earns the forward points and a payable pays them.
    assert a.hedge.forward_pickup_cop > 0 > b.hedge.forward_pickup_cop
    unhedged_part = np.quantile(a.risk.pnl * (1 - a.hedge.ratio), 0.05)
    assert a.hedge.var_hedged < -unhedged_part


def test_formats_are_colombian():
    from copguard.fmt import cop, trm as f
    assert f(3405.82) == "3.405,82" and f(3426.4, 0) == "3.426"
    assert cop(-23738523.4) == "-$23.738.523"


def test_local_summary_in_both_languages(trm):
    from copguard.summary import local_summary
    a = run_analysis(trm, 100000, 30, 0.95)
    en, es = local_summary(a, "en"), local_summary(a, "es")
    assert "VaR" in en and "VaR" in es and en != es


def test_email_html_renders(trm):
    from copguard.report import email_html, markdown
    a = run_analysis(trm, 100000, 30, 0.95)
    h = email_html(a, "Line one\nLine two", "es", "nota")
    assert "<table" in h and "Line two" in h and "Escenarios" in h
    assert "## Summary" in markdown(a, "hello")


def test_old_default_rates_are_replaced(tmp_path, monkeypatch):
    import json
    import copguard.data as d
    monkeypatch.setattr(d, "SETTINGS_FILE", tmp_path / "settings.json")
    (tmp_path / "settings.json").write_text(json.dumps({"col_rate": 9.25, "us_rate": 3.75}))
    assert d.load_settings()["col_rate"] == d.DEFAULT_SETTINGS["col_rate"]
    (tmp_path / "settings.json").write_text(json.dumps({"col_rate": 10.0, "us_rate": 3.75}))
    assert d.load_settings()["col_rate"] == 10.0
