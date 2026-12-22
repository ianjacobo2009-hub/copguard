"""Number formats used everywhere in COPGuard. Peso amounts and the TRM use Colombian separators (1.234.567,89),
the way the TRM is published, so the same rate never appears in two styles."""
from __future__ import annotations


def cop(x: float) -> str:
    return ("-" if x < 0 else "") + f"${abs(x):,.0f}".replace(",", ".")


def trm(x: float, decimals: int = 2) -> str:
    return f"{x:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def usd(x: float) -> str:
    return f"US$ {x:,.0f}"
