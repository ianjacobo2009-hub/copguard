"""COPGuard desktop app (PySide6 / Qt)."""
from __future__ import annotations

import os
import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtCharts import QAreaSeries, QChart, QChartView, QDateTimeAxis, QLineSeries, QValueAxis
from PySide6.QtCore import QDateTime, QMargins, QObject, QPointF, QRectF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from . import __version__, cloud
from .data import load_settings, load_trm, save_settings
from .fmt import cop, trm, usd
from .models import Analysis, run_analysis
from .report import markdown
from .summary import ai_summary, get_key, local_summary, set_key

ASSETS = (Path(getattr(sys, "_MEIPASS", "")) / "assets") if getattr(sys, "frozen", False) \
    else Path(__file__).resolve().parent.parent / "assets"

# Palette (matches the icon): warm paper shared with Market Pulse, COPGuard's deep navy, and a copper highlight.
# Green means a stronger peso (TRM down), red a weaker one; losses in pesos are always red.
PAPER, CARD, LINE, INK, MUTED = "#f5f1e8", "#fffdf9", "#e6e0d3", "#16202b", "#66707a"
ACCENT, ACCENT_DARK, COPPER, COPPER_LIGHT = "#1d3c5a", "#0f2236", "#b8692e", "#e0a066"
UP, DOWN, AMBER = "#127a55", "#b3261e", "#b7791f"
UP_ON_DARK, DOWN_ON_DARK, CREAM, SOFT_ON_DARK = "#8fe0b5", "#f4a097", "#f4ecd8", "#a9b9c9"
MAX_WIDTH = 1180
SANS, MONO, SERIF = "IBM Plex Sans", "IBM Plex Mono", "Instrument Serif"


def qss(scale: float = 1.0) -> str:
    z = lambda px: f"{round(px * scale)}px"
    return f"""
* {{ font-family: '{SANS}', 'Segoe UI', Arial, sans-serif; color: {INK}; font-size: {z(14)}; }}
QMainWindow, QWidget#root, QScrollArea, QWidget#scroll {{ background: {PAPER}; border: none; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; }}
QFrame#side {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; }}
QLabel#muted {{ color: {MUTED}; font-size: {z(12)}; }}
QLabel#eyebrow {{ color: {COPPER}; font-family: '{MONO}'; font-size: {z(11)}; letter-spacing: 1.5px; }}
QLabel#display {{ font-family: '{SERIF}'; font-size: {z(40)}; }}
QLabel#h2 {{ font-size: {z(15)}; font-weight: 600; }}
QLabel#num {{ font-family: '{MONO}'; font-size: {z(22)}; }}
QLabel#body {{ font-size: {z(15)}; }}
QPushButton {{ background: transparent; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 12px; }}
QPushButton:hover {{ border-color: {INK}; }}
QPushButton:checked {{ background: {ACCENT}; color: {CREAM}; border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: {CREAM}; border: none; font-weight: 600; padding: 12px 22px;
                       font-size: {z(15)}; border-radius: 6px; }}
QPushButton#primary:hover {{ background: {ACCENT_DARK}; }}
QPushButton#primary:disabled {{ background: {MUTED}; }}
QFrame#risk {{ border: none; border-radius: 12px;
               background: qlineargradient(x1:0, y1:0, x2:0.4, y2:1, stop:0 {ACCENT}, stop:1 {ACCENT_DARK}); }}
QFrame#risk QLabel {{ color: {CREAM}; background: transparent; }}
QDoubleSpinBox, QLineEdit, QComboBox {{ border: 1px solid {LINE}; border-radius: 6px; padding: 7px; background: white;
                                        font-family: '{MONO}'; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QMenuBar {{ background: {PAPER}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {CARD}; color: {INK}; border: 1px solid {LINE}; padding: 6px; }}
"""


T = {
    "en": {"title": "Your dollar risk,\nin pesos.", "sub": "Twenty years of the official TRM, a volatility model and "
           "10,000 simulated paths turned into one number: how much the exchange rate could cost you, and how much a "
           "hedge would save.", "go": "Measure my risk", "working": "Simulating 10,000 paths…",
           "loading": "Loading the official TRM…", "amount": "USD amount", "position": "Position",
           "receive": "I receive or hold USD", "owe": "I owe USD", "horizon": "Horizon", "confidence": "Confidence",
           "spot": "TRM (COP per USD), official by default", "run": "Run analysis", "exposure": "YOUR EXPOSURE",
           "refresh": "Refresh", "present": "Present", "settings": "Settings", "account": "Sign in",
           "risk": "VALUE AT RISK", "risk_sub": "{conf} confidence, {days} days · {usd}",
           "cvar": "Expected shortfall", "equiv": "COP equivalent", "summary": "BRIEFING", "copy": "Copy report",
           "export": "Export…", "by_claude": "Written by Claude from today's analysis.",
           "by_local": "Built from the numbers. Add a Claude key in Settings for a written briefing.",
           "regime": "Regime", "hedge": "Suggested hedge", "forward": "Forward TRM", "outlook_k": "Outlook",
           "outlook": "OUTLOOK", "scenarios": "Scenarios over {days} days", "signals": "Signals",
           "mc": "MONTE CARLO", "mc_title": "Where the TRM could be in {days} days · 10,000 paths",
           "vol": "VOLATILITY", "vol_title": "Official TRM, last 12 months, with the GARCH 95% band",
           "hedging": "HEDGING & CARRY", "stress": "STRESS TESTS",
           "stress_note": "The worst real TRM move against you inside each crisis, applied to today's exposure.",
           "pct": "Percentile", "change": "Change", "pnl": "Your P&L", "today": "Today", "paths": "paths",
           "day": "Day", "low95": "95% low", "high95": "95% high", "scenario": "Scenario", "from": "From", "to": "To",
           "move": "Move against you", "loss": "Loss", "implied": "Implied TRM", "item": "Item", "value": "Value",
           "in_force": "in force", "vs_prev": "vs the previous day", "rates_asof": "Rates as of",
           "credit": "Photo: Bogotá from Usaquén, Alejandro Turola (CC0)",
           "disclaimer": "Official TRM from the Superintendencia Financiera (datos.gov.co). Statistical estimates, "
                         "not financial advice.", "up": "TRM up · peso weaker", "down": "TRM down · peso stronger",
           "neutral": "No clear direction", "conf_word": "confidence"},
    "es": {"title": "Su riesgo en dólares,\nen pesos.", "sub": "Veinte años de TRM oficial, un modelo de volatilidad y "
           "10.000 trayectorias simuladas convertidos en un número: cuánto le podría costar la tasa de cambio y cuánto "
           "le ahorraría una cobertura.", "go": "Medir mi riesgo", "working": "Simulando 10.000 trayectorias…", "loading": "Cargando la TRM oficial…", "amount": "Monto en USD", "position": "Posición",
           "receive": "Recibo o tengo USD", "owe": "Debo USD", "horizon": "Horizonte", "confidence": "Confianza",
           "spot": "TRM (COP por USD), oficial por defecto", "run": "Calcular", "exposure": "SU EXPOSICIÓN",
           "refresh": "Actualizar", "present": "Presentar", "settings": "Ajustes", "account": "Iniciar sesión",
           "risk": "VALOR EN RIESGO", "risk_sub": "{conf} de confianza, {days} días · {usd}",
           "cvar": "Pérdida esperada en la cola", "equiv": "Equivalente en COP", "summary": "RESUMEN",
           "copy": "Copiar informe", "export": "Exportar…", "by_claude": "Escrito por Claude con el análisis de hoy.",
           "by_local": "Hecho con los números. Agregue una clave de Claude en Ajustes para un resumen escrito.",
           "regime": "Régimen", "hedge": "Cobertura sugerida", "forward": "TRM forward", "outlook_k": "Perspectiva",
           "outlook": "PERSPECTIVA", "scenarios": "Escenarios a {days} días", "signals": "Señales",
           "mc": "MONTE CARLO", "mc_title": "Dónde podría estar la TRM en {days} días · 10.000 trayectorias",
           "vol": "VOLATILIDAD", "vol_title": "TRM oficial, últimos 12 meses, con la banda GARCH del 95%",
           "hedging": "COBERTURA Y CARRY", "stress": "PRUEBAS DE ESTRÉS",
           "stress_note": "El peor movimiento real de la TRM en su contra dentro de cada crisis, aplicado a su exposición.",
           "pct": "Percentil", "change": "Cambio", "pnl": "Su P&G", "today": "Hoy", "paths": "trayectorias",
           "day": "Día", "low95": "95% bajo", "high95": "95% alto", "scenario": "Escenario", "from": "Desde",
           "to": "Hasta", "move": "Movimiento en contra", "loss": "Pérdida", "implied": "TRM implícita",
           "item": "Concepto", "value": "Valor", "in_force": "vigente", "vs_prev": "frente al día anterior",
           "rates_asof": "Tasas al", "credit": "Foto: Bogotá desde Usaquén, Alejandro Turola (CC0)",
           "disclaimer": "TRM oficial de la Superintendencia Financiera (datos.gov.co). Estimaciones estadísticas, "
                         "no asesoría financiera.", "up": "TRM al alza · peso más débil",
           "down": "TRM a la baja · peso más fuerte", "neutral": "Sin dirección clara", "conf_word": "confianza"},
}
ES = {"CALM": "CALMA", "NORMAL": "NORMAL", "ELEVATED": "ELEVADO", "CRISIS": "CRISIS",
      "Momentum": "Impulso", "Mean reversion": "Reversión a la media", "Carry": "Carry",
      "Volatility regime": "Régimen de volatilidad", "1-year valuation": "Valoración a 1 año",
      "Peso strengthens (TRM low)": "El peso se fortalece (TRM baja)", "Base case": "Caso base",
      "Peso weakens (TRM high)": "El peso se debilita (TRM alta)",
      "Lehman / global financial crisis": "Lehman / crisis financiera global", "Oil price collapse": "Caída del petróleo",
      "COVID-19 crash": "Caída por COVID-19", "Fed tightening 2022": "Alzas de la Fed 2022",
      "Peso rally 2023": "Revaluación del peso 2023", "Worst single day on record": "Peor día registrado",
      "Volatility is in the top 10% of its history. Hedge more and shorten the horizon.":
          "La volatilidad está en el 10% más alto de su historia. Cubra más y acorte el horizonte.",
      "Volatility is above normal. Consider hedging a larger share of the exposure.":
          "La volatilidad está por encima de lo normal. Considere cubrir una parte mayor de la exposición.",
      "Volatility is unusually low. Calm periods tend to end suddenly, so keep core hedges.":
          "La volatilidad está inusualmente baja. La calma suele terminar de golpe: mantenga las coberturas base.",
      "Volatility is within its normal historical range. Standard hedging applies.":
          "La volatilidad está en su rango histórico normal. Aplica la cobertura estándar."}
MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
             "noviembre", "diciembre"]
DAYS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
REGIME_COLOR = {"CALM": UP, "NORMAL": ACCENT, "ELEVATED": AMBER, "CRISIS": DOWN}


def long_date(d: date, lang: str) -> str:
    # Built by hand: "%-d" isn't supported on Windows, and Spanish names shouldn't depend on the OS locale.
    if lang == "es":
        return f"{DAYS_ES[d.weekday()].capitalize()} {d.day} de {MONTHS_ES[d.month - 1]} de {d.year}"
    return f"{d:%A}, {d:%B} {d.day}, {d.year}"


def load_fonts() -> None:
    for f in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))


class Worker(QObject):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *a, **kw):
        super().__init__(); self.fn, self.a, self.kw = fn, a, kw

    def run(self):
        try:
            self.done.emit(self.fn(*self.a, **self.kw))
        except Exception as e:  # shown in the UI instead of crashing
            self.failed.emit(str(e))


# ------------------------------------------------------------------ painted widgets
class Hero(QWidget):
    """Home screen: full-width photo with a dark navy gradient and the headline on top."""
    def __init__(self, image: Path):
        super().__init__(); self.pm = QPixmap(str(image)) if image.exists() else QPixmap()
        self.setMinimumHeight(540)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()); path = QPainterPath(); path.addRoundedRect(r, 12, 12); p.setClipPath(path)
        p.fillRect(r, QColor(ACCENT_DARK))
        if not self.pm.isNull():
            s = self.pm.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(int((self.width() - s.width()) / 2), int((self.height() - s.height()) / 2), s)
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0, QColor(10, 24, 38, 235)); g.setColorAt(0.55, QColor(10, 24, 38, 185))
        g.setColorAt(1, QColor(10, 24, 38, 110))
        p.fillRect(r, g)


class Meter(QWidget):
    """Thin calm-to-crisis line with a marker at the volatility percentile."""
    def __init__(self, value):
        super().__init__(); self.value = value; self.setFixedHeight(22)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(2, 9, self.width() - 4, 4)
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0, QColor(UP_ON_DARK)); g.setColorAt(0.6, QColor("#7f93a8")); g.setColorAt(1, QColor(DOWN_ON_DARK))
        path = QPainterPath(); path.addRoundedRect(r, 2, 2); p.fillPath(path, g)
        x = r.left() + r.width() * self.value / 100
        p.setPen(Qt.NoPen); p.setBrush(QColor(COPPER_LIGHT)); p.drawEllipse(QPointF(x, 11), 7, 7)
        p.setBrush(QColor(ACCENT_DARK)); p.drawEllipse(QPointF(x, 11), 2.5, 2.5)


class Bar(QWidget):
    """A probability bar for the scenario tiles."""
    def __init__(self, share, color):
        super().__init__(); self.share, self.color = share, color; self.setFixedHeight(6)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        r = QRectF(0, 0, self.width(), self.height())
        p.setBrush(QColor(LINE)); p.drawRoundedRect(r, 3, 3)
        p.setBrush(QColor(self.color)); p.drawRoundedRect(QRectF(0, 0, self.width() * self.share, self.height()), 3, 3)


class Photo(QWidget):
    """A round avatar; shows a soft placeholder until the picture loads."""
    def __init__(self, size):
        super().__init__(); self.setFixedSize(size, size); self.pm: QPixmap | None = None

    def set_pixmap(self, pm):
        self.pm = pm; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        path = QPainterPath(); path.addEllipse(QRectF(self.rect())); p.setClipPath(path)
        if not self.pm:
            p.fillRect(self.rect(), QColor("#ece8df")); return
        s = self.pm.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap(int((self.width() - s.width()) / 2), int((self.height() - s.height()) / 2), s)


def card():
    return QFrame(objectName="card")


def eyebrow(text):
    """Small mono section label with a hairline rule after it."""
    row = QHBoxLayout(); row.setSpacing(12)
    row.addWidget(QLabel(text, objectName="eyebrow"))
    rule = QFrame(); rule.setFixedHeight(1); rule.setStyleSheet(f"background: {LINE};")
    rule.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); row.addWidget(rule, 1)
    return row


def pill(text, color):
    lab = QLabel(text.upper())
    lab.setStyleSheet(f"color: {color}; border: 1px solid {color}; border-radius: 4px; padding: 1px 6px; "
                      f"font-family: '{MONO}'; font-size: 10px; letter-spacing: 1px;")
    return lab


def grid_table(headers, rows, colors=None, stretch_first=True):
    """A light table built from labels: mono numbers on the right, hairlines between rows."""
    f = card(); g = QGridLayout(f); g.setContentsMargins(22, 14, 22, 14); g.setHorizontalSpacing(24); g.setVerticalSpacing(0)
    for j, h in enumerate(headers):
        lab = QLabel(h.upper()); lab.setStyleSheet(f"color: {MUTED}; font-family: '{MONO}'; font-size: 10px; "
                                                   "letter-spacing: 1px; padding-bottom: 8px;")
        lab.setAlignment(Qt.AlignLeft if j == 0 else Qt.AlignRight); g.addWidget(lab, 0, j)
    for i, row in enumerate(rows, 1):
        for j, val in enumerate(row):
            lab = QLabel(val); lab.setWordWrap(j == 0)
            col = (colors or {}).get((i - 1, j), INK)
            border = f"border-top: 1px solid {LINE};"
            if j == 0:
                lab.setStyleSheet(f"{border} padding: 8px 0; color: {col};")
            else:
                lab.setStyleSheet(f"{border} padding: 8px 0; font-family: '{MONO}'; font-size: 13px; color: {col};")
                lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            g.addWidget(lab, i, j)
    if stretch_first:
        g.setColumnStretch(0, 1)
    return f


def chart_view(chart: QChart, height=300) -> QChartView:
    chart.setBackgroundBrush(QColor(CARD)); chart.setBackgroundRoundness(12)
    chart.setBackgroundPen(QPen(QColor(LINE), 1))
    chart.legend().setLabelColor(QColor(MUTED)); chart.legend().setFont(QFont(SANS, 10))
    chart.setTitleBrush(QColor(INK)); chart.setTitleFont(QFont(SANS, 12, QFont.DemiBold))
    chart.setMargins(QMargins(10, 6, 10, 6))
    v = QChartView(chart); v.setRenderHint(QPainter.Antialiasing); v.setMinimumHeight(height)
    v.setStyleSheet("background: transparent;")
    return v


def style_axis(ax):
    ax.setLabelsColor(QColor(MUTED)); ax.setGridLineColor(QColor(LINE)); ax.setLinePenColor(QColor(LINE))
    ax.setLabelsFont(QFont(MONO, 9))


# ------------------------------------------------------------------ dialogs
class SettingsDialog(QDialog):
    def __init__(self, win: "MainWindow"):
        super().__init__(win); self.win = win; es = win.lang == "es"
        self.setWindowTitle("Ajustes" if es else "Settings"); self.setMinimumWidth(500)
        v = QVBoxLayout(self); v.setSpacing(10); v.setContentsMargins(22, 20, 22, 18)
        v.addWidget(QLabel("Tasas de interés" if es else "Interest rates", objectName="h2"))
        f = QFormLayout(); f.setSpacing(8)
        st = win.settings
        self.col = QDoubleSpinBox(decimals=2, maximum=50, suffix=" %"); self.col.setValue(st["col_rate"])
        self.us = QDoubleSpinBox(decimals=2, maximum=50, suffix=" %"); self.us.setValue(st["us_rate"])
        f.addRow("Tasa del Banco de la República" if es else "Banco de la República policy rate", self.col)
        f.addRow("Tasa de la Reserva Federal" if es else "US Federal Reserve rate", self.us)
        v.addLayout(f)
        note = QLabel((f"Se usan para el forward, el carry y el precio de las opciones. Revisadas el {st['rates_as_of']}; "
                       "actualícelas cuando los bancos centrales cambien sus tasas.") if es else
                      (f"Used for the forward rate, carry and option prices. Last checked {st['rates_as_of']}; update "
                       "them when the central banks move."), objectName="muted")
        note.setWordWrap(True); v.addWidget(note)
        v.addSpacing(10)
        v.addWidget(QLabel("Clave de la API de Claude (opcional)" if es else "Claude API key (optional)", objectName="h2"))
        info = QLabel(("Con una clave, Claude escribe el resumen del análisis. La clave queda en el llavero del sistema, "
                       "nunca en un archivo.") if es else
                      ("With a key, Claude writes the briefing for each analysis. The key stays in your system "
                       "keychain, never in a file."), objectName="muted")
        info.setWordWrap(True); v.addWidget(info)
        self.key = QLineEdit(); self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("sk-ant-…  (saved)" if get_key() else "sk-ant-…"); v.addWidget(self.key)
        row = QHBoxLayout()
        clear = QPushButton("Borrar clave guardada" if es else "Remove saved key"); clear.clicked.connect(self.remove)
        row.addWidget(clear); row.addStretch(); v.addLayout(row)
        b = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        b.accepted.connect(self.save); b.rejected.connect(self.reject); v.addWidget(b)

    def save(self):
        st = self.win.settings
        if (self.col.value(), self.us.value()) != (st["col_rate"], st["us_rate"]):
            st.update(col_rate=self.col.value(), us_rate=self.us.value(), rates_as_of=date.today().isoformat())
            save_settings(st)
        if self.key.text().strip():
            set_key(self.key.text())
        self.accept()

    def remove(self):
        set_key(None); self.key.setPlaceholderText("sk-ant-…")


class AccountDialog(QDialog):
    """Sign in with Google, and choose whether to get the daily TRM and risk email for the current exposure."""
    def __init__(self, win: "MainWindow"):
        super().__init__(win); self.win = win
        self.setWindowTitle("Cuenta" if win.lang == "es" else "Account"); self.setMinimumWidth(480)
        self.v = QVBoxLayout(self); self.v.setSpacing(12); self.v.setContentsMargins(24, 22, 24, 20)
        self.build()

    def clear(self):
        while self.v.count():
            it = self.v.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                QWidget().setLayout(it.layout())

    def build(self):
        self.clear(); s = self.win.session; es = self.win.lang == "es"
        title = QLabel("COPGuard"); title.setStyleSheet(f"font-family: '{SERIF}'; font-size: 30px; color: {ACCENT};")
        self.v.addWidget(title)
        if not cloud.configured():
            self.v.addWidget(QLabel("Las cuentas no están activas en esta versión." if es else
                                    "Accounts aren't set up in this build yet.", objectName="muted"))
        elif not s:
            m = QLabel("Entre con Google para recibir cada mañana la TRM y el riesgo de su exposición por correo. "
                       "Es la misma cuenta Blue Peak de Market Pulse." if es else
                       "Sign in with Google to get the TRM and the risk on your exposure by email every morning. "
                       "It's the same Blue Peak account as Market Pulse.")
            m.setWordWrap(True); self.v.addWidget(m)
            self.btn = QPushButton("Continuar con Google" if es else "Continue with Google", objectName="primary")
            self.btn.clicked.connect(self.sign_in); self.v.addWidget(self.btn)
            fine = QLabel("Solo guardamos su nombre, correo y foto de Google, y lo que elija para el correo diario." if es
                          else "We keep only your Google name, email and photo, and what you choose for the daily email.",
                          objectName="muted")
            fine.setWordWrap(True); self.v.addWidget(fine)
        else:
            row = QHBoxLayout(); av = Photo(48); self.win.avatar_into(av, s.avatar); row.addWidget(av)
            col = QVBoxLayout(); col.addWidget(QLabel(s.name, objectName="h2")); col.addWidget(QLabel(s.email, objectName="muted"))
            row.addLayout(col, 1); self.v.addLayout(row)
            self.daily = QCheckBox("Enviarme la TRM y mi riesgo cada mañana de lunes a viernes" if es else
                                   "Email me the TRM and my risk every weekday morning")
            self.lang = QComboBox(); self.lang.addItem("English", "en"); self.lang.addItem("Español", "es")
            self.v.addWidget(self.daily)
            lr = QHBoxLayout(); lr.addWidget(QLabel("Idioma del correo" if es else "Email language")); lr.addWidget(self.lang)
            lr.addStretch(); self.v.addLayout(lr)
            e = self.win.exposure()
            side = (("recibe" if e["side"] == "receivable" else "debe") if es else
                    ("receivable" if e["side"] == "receivable" else "payable"))
            self.expo = QLabel((f"El correo usa la exposición de la pantalla: {usd(e['exposure_usd'])} ({side}), "
                                f"{e['horizon_days']} días, {e['confidence']:.0%}. Llega hacia las 7:00 a. m. "
                                "(hora de Bogotá), con la TRM del día.") if es else
                               (f"The email uses the exposure on screen: {usd(e['exposure_usd'])} {side}, "
                                f"{e['horizon_days']} days, {e['confidence']:.0%}. It arrives around 7:00 a.m. "
                                "Bogotá time, with the day's TRM."), objectName="muted")
            self.expo.setWordWrap(True); self.v.addWidget(self.expo)
            self.status = QLabel("", objectName="muted"); self.v.addWidget(self.status)
            br = QHBoxLayout()
            out = QPushButton("Cerrar sesión" if es else "Sign out"); out.clicked.connect(self.sign_out)
            self.save_btn = QPushButton("Guardar" if es else "Save", objectName="primary"); self.save_btn.clicked.connect(self.save)
            br.addWidget(out); br.addStretch(); br.addWidget(self.save_btn); self.v.addLayout(br)
            self.daily.setEnabled(False); self.save_btn.setEnabled(False)
            self.status.setText("Cargando…" if es else "Loading…")
            self.win._run(cloud.get_subscription, self.loaded, s, fail=self.failed)

    def sign_in(self):
        self.btn.setEnabled(False)
        self.btn.setText("Termine en su navegador…" if self.win.lang == "es" else "Finish in your browser…")
        self.win._run(cloud.sign_in_with_google, self.signed_in, fail=self.failed)

    def signed_in(self, s):
        self.win.set_session(s); self.build()

    def loaded(self, sub):
        if not hasattr(self, "daily"):
            return
        self.daily.setChecked(bool(sub.get("daily_email"))); self.lang.setCurrentIndex(1 if sub.get("lang") == "es" else 0)
        self.daily.setEnabled(True); self.save_btn.setEnabled(True); self.status.setText("")

    def save(self):
        self.save_btn.setEnabled(False)
        e = self.win.exposure()
        self.win._run(cloud.set_subscription, self.saved, self.win.session, self.daily.isChecked(),
                      self.lang.currentData(), e["exposure_usd"], e["side"], e["horizon_days"], e["confidence"],
                      fail=self.failed)

    def saved(self, _):
        es = self.win.lang == "es"
        self.status.setText(("Listo. " if es else "Saved. ") + (
            ("Recibirá el correo cada mañana." if es else "You'll get the email every weekday morning.")
            if self.daily.isChecked() else ("No recibirá correos." if es else "You won't get emails.")))
        self.save_btn.setEnabled(True)

    def failed(self, msg):
        QMessageBox.warning(self, "COPGuard", msg)
        if self.win.session is None:
            self.build()
        elif hasattr(self, "save_btn"):
            self.save_btn.setEnabled(True); self.daily.setEnabled(True); self.status.setText("")

    def sign_out(self):
        cloud.sign_out(self.win.session); self.win.set_session(None); self.build()


# ------------------------------------------------------------------ main window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("COPGuard")
        self.resize(1360, 920); self.setMinimumSize(1080, 700)
        self.settings = load_settings()
        self.lang = self.settings.get("lang", "en") if self.settings.get("lang") in ("en", "es") else "en"
        self.trm_data = None
        self.analysis: Analysis | None = None
        self.summary_text, self.summary_src = "", "local"
        self.session = None
        self.net = QNetworkAccessManager(self)
        self._threads = []
        self.inputs = {"exposure_usd": 100000.0, "side": "receivable", "horizon_days": 30, "confidence": 0.95, "spot": None}

        root = QWidget(objectName="root"); self.setCentralWidget(root)
        self.outer = QVBoxLayout(root); self.outer.setContentsMargins(36, 20, 36, 14); self.outer.setSpacing(16)
        self.outer.addLayout(self._header())
        self.body = QScrollArea(); self.body.setWidgetResizable(True); self.body.setFrameShape(QFrame.NoFrame)
        self.outer.addWidget(self.body, 1)
        self._menu()
        self.show_home()
        self.load_data()
        if cloud.configured():
            self._run(cloud.restore, self.set_session, fail=lambda _m: None)

    # ---------- chrome
    def _header(self):
        h = QHBoxLayout(); h.setSpacing(10)
        logo = QLabel()
        if (ASSETS / "icon.png").exists():
            logo.setPixmap(QPixmap(str(ASSETS / "icon.png")).scaled(34, 34, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        h.addWidget(logo)
        name = QLabel("COPGuard"); name.setStyleSheet(f"font-family: '{SERIF}'; font-size: 28px; color: {ACCENT};")
        h.addWidget(name); h.addSpacing(6); h.addWidget(QLabel("BY BLUE PEAK", objectName="eyebrow"), 0, Qt.AlignBottom)
        h.addStretch()
        self.pill = QLabel(""); self.pill.setStyleSheet(f"font-family: '{MONO}'; font-size: 12px; color: {MUTED}; padding-right: 8px;")
        h.addWidget(self.pill)
        self.btn_refresh = QPushButton(); self.btn_refresh.clicked.connect(self.load_data)
        self.btn_present = QPushButton(); self.btn_present.setCheckable(True); self.btn_present.toggled.connect(self.present)
        self.btn_settings = QPushButton(); self.btn_settings.clicked.connect(self.open_settings)
        self.btn_account = QPushButton(); self.btn_account.clicked.connect(self.open_account)
        self.btn_es = QPushButton("ES"); self.btn_en = QPushButton("EN")
        for b, l in ((self.btn_en, "en"), (self.btn_es, "es")):
            b.setCheckable(True); b.setFixedWidth(42); b.clicked.connect(lambda _=False, l=l: self.set_lang(l))
        self.btn_en.setChecked(self.lang == "en"); self.btn_es.setChecked(self.lang == "es")
        for w in (self.btn_refresh, self.btn_present, self.btn_settings, self.btn_en, self.btn_es, self.btn_account):
            h.addWidget(w)
        self._retext()
        return h

    def _menu(self):
        m = self.menuBar().addMenu("File")
        a = QAction("Export report…", self); a.setShortcut("Ctrl+E"); a.triggered.connect(self.export); m.addAction(a)
        a = QAction("Refresh data", self); a.setShortcut("Ctrl+R"); a.triggered.connect(self.load_data); m.addAction(a)
        h = self.menuBar().addMenu("Help")
        a = QAction("About COPGuard", self); a.triggered.connect(self.about); h.addAction(a)

    def t(self, k, **kw):
        s = T[self.lang][k]
        return s.format(**kw) if kw else s

    def tr(self, s):
        return ES.get(s, s) if self.lang == "es" else s

    def _retext(self):
        self.btn_refresh.setText(self.t("refresh")); self.btn_present.setText(self.t("present"))
        self.btn_settings.setText(self.t("settings"))
        self.btn_account.setText(self.session.name.split(" ")[0] if self.session else self.t("account"))

    def set_session(self, s):
        self.session = s; self._retext()

    def set_lang(self, l):
        self.lang = l; self.btn_es.setChecked(l == "es"); self.btn_en.setChecked(l == "en"); self._retext()
        self.settings["lang"] = l; save_settings(self.settings)
        self._pill()
        if self.analysis:
            self.summary_text, self.summary_src = local_summary(self.analysis, l), "local"
            self.render(self.analysis)
            if get_key():
                self.start_summary()
        else:
            self.show_home()

    def avatar_into(self, label: Photo, url: str):
        if not url:
            return
        r = self.net.get(QNetworkRequest(QUrl(url)))

        def done():
            pm = QPixmap()
            if r.error() == QNetworkReply.NoError:
                pm.loadFromData(r.readAll())
            r.deleteLater()
            try:
                if not pm.isNull():
                    label.set_pixmap(pm)
            except RuntimeError:     # the dialog closed first
                pass
        r.finished.connect(done)

    # ---------- the exposure form (on the home screen and beside the dashboard)
    def _form(self, dark: bool):
        f = QFrame(objectName="side"); v = QVBoxLayout(f); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(8)
        f.setFixedWidth(330)
        v.addWidget(QLabel(self.t("exposure"), objectName="eyebrow"))
        lab = lambda k: QLabel(self.t(k), objectName="muted")
        v.addWidget(lab("amount"))
        self.amount = QDoubleSpinBox(decimals=0, maximum=1e10, singleStep=10000, prefix="US$ ")
        self.amount.setGroupSeparatorShown(True); self.amount.setValue(self.inputs["exposure_usd"]); v.addWidget(self.amount)
        v.addWidget(lab("position"))
        self.side = self._choice(v, [(self.t("receive"), "receivable"), (self.t("owe"), "payable")],
                                 self.inputs["side"], cols=1)
        v.addWidget(lab("horizon"))
        self.horizon = self._choice(v, [("1 d", 1), ("10 d", 10), ("30 d", 30), ("90 d", 90)], self.inputs["horizon_days"], cols=4)
        v.addWidget(lab("confidence"))
        self.conf = self._choice(v, [("90%", 0.90), ("95%", 0.95), ("99%", 0.99)], self.inputs["confidence"], cols=3)
        v.addWidget(lab("spot"))
        self.spot = QDoubleSpinBox(decimals=2, minimum=0, maximum=100000, singleStep=10)
        self.spot.setSpecialValueText("…")           # shown at 0, while the official TRM loads
        if self.trm_data:
            self.spot.setValue(self.inputs["spot"] or self.trm_data.last)
        v.addWidget(self.spot)
        v.addSpacing(6)
        self.run_btn = QPushButton(self.t("go") if not dark else self.t("run"), objectName="primary")
        self.run_btn.clicked.connect(self.run); self.run_btn.setEnabled(self.trm_data is not None)
        if self.trm_data is None:
            self.run_btn.setText(self.t("loading"))
        v.addWidget(self.run_btn)
        self.status = QLabel("", objectName="muted"); self.status.setWordWrap(True); v.addWidget(self.status)
        rates = QLabel(f"BanRep {self.settings['col_rate']:.2f}% · Fed {self.settings['us_rate']:.2f}% · "
                       f"{self.t('rates_asof')} {self.settings['rates_as_of']}", objectName="muted")
        rates.setWordWrap(True); v.addWidget(rates)
        return f

    def _choice(self, layout, options, current, cols):
        g = QButtonGroup(self); g.setExclusive(True)
        grid = QGridLayout(); grid.setSpacing(6)
        for i, (label, val) in enumerate(options):
            b = QPushButton(label); b.setCheckable(True); b.setProperty("val", val)
            b.setChecked(val == current)
            g.addButton(b); grid.addWidget(b, i // cols, i % cols)
        layout.addLayout(grid)
        return g

    def exposure(self) -> dict:
        """The exposure as last run (or as typed, before the first run)."""
        try:
            return {"exposure_usd": self.amount.value(), "side": self.side.checkedButton().property("val"),
                    "horizon_days": self.horizon.checkedButton().property("val"),
                    "confidence": self.conf.checkedButton().property("val")}
        except (RuntimeError, AttributeError):
            return {k: self.inputs[k] for k in ("exposure_usd", "side", "horizon_days", "confidence")}

    # ---------- home
    def show_home(self):
        w = QWidget(objectName="scroll"); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0)
        hero = Hero(ASSETS / "hero.jpg"); hv = QHBoxLayout(hero); hv.setContentsMargins(56, 44, 48, 28)
        left = QVBoxLayout(); left.addStretch()
        eb = QLabel("COPGUARD · COP/USD", objectName="eyebrow"); eb.setStyleSheet(f"color: {COPPER_LIGHT};")
        t = QLabel(self.t("title")); t.setStyleSheet(f"font-family: '{SERIF}'; font-size: 64px; color: {PAPER};")
        s = QLabel(self.t("sub")); s.setWordWrap(True); s.setMaximumWidth(560)
        s.setStyleSheet("font-size: 17px; color: #e6e2d8;")
        self.home_trm = QLabel(""); self.home_trm.setStyleSheet(f"font-family: '{MONO}'; font-size: 15px; color: {CREAM};")
        credit = QLabel(self.t("credit")); credit.setStyleSheet("color: #9aa6b2; font-size: 11px;")
        for x in (eb, t, s):
            left.addWidget(x)
        left.addSpacing(18); left.addWidget(self.home_trm); left.addSpacing(26); left.addWidget(credit)
        hv.addLayout(left, 1); hv.addSpacing(30)
        form = self._form(dark=False); hv.addWidget(form, 0, Qt.AlignVCenter)
        v.addWidget(hero, 1)
        d = QLabel(self.t("disclaimer"), objectName="muted"); d.setAlignment(Qt.AlignCenter); v.addWidget(d)
        self.body.setWidget(w)
        self._pill()

    def _pill(self):
        if not self.trm_data:
            self.pill.setText(self.t("loading")); return
        d = self.trm_data
        chg = d.rates.iloc[-1] / d.rates.iloc[-2] - 1
        dot = "●" if "offline" not in d.source else "○"
        self.pill.setText(f"{dot} TRM {trm(d.last)}  {chg:+.2%}  ·  {d.last_date}")
        self.pill.setToolTip(d.source)
        try:
            col = DOWN_ON_DARK if chg > 0 else UP_ON_DARK
            self.home_trm.setText(f"TRM {trm(d.last)}  <span style='color:{col}'>{chg:+.2%}</span>  "
                                  f"<span style='color:#9aa6b2'>· {self.t('in_force')} {d.last_date} · {len(d.rates):,} "
                                  f"{'días de historia' if self.lang == 'es' else 'days of history'}</span>")
        except (RuntimeError, AttributeError):
            pass

    # ---------- work
    def _run(self, fn, ok, *a, fail=None, **kw):
        th = QThread(self); w = Worker(fn, *a, **kw); w.moveToThread(th)
        th.started.connect(w.run); w.done.connect(ok); w.failed.connect(fail or self.on_fail)
        w.done.connect(th.quit); w.failed.connect(th.quit)
        # Keep references until the thread has fully stopped; dropping them early crashes Qt.
        self._threads = [(x, y) for x, y in self._threads if not x.isFinished()]
        self._threads.append((th, w)); th.start()

    def load_data(self):
        self.btn_refresh.setEnabled(False)
        self._run(load_trm, self.on_data, True)

    def on_data(self, t):
        self.trm_data = t; self.btn_refresh.setEnabled(True)
        self._pill()
        try:
            self.spot.setValue(t.last); self.inputs["spot"] = None
            self.run_btn.setEnabled(True)
            self.run_btn.setText(self.t("run") if self.analysis else self.t("go"))
        except RuntimeError:
            pass
        if os.environ.get("COPGUARD_AUTORUN") and self.analysis is None:
            self.run()

    def on_fail(self, msg):
        self.btn_refresh.setEnabled(True)
        try:
            self.run_btn.setEnabled(self.trm_data is not None)
            self.run_btn.setText(self.t("run") if self.analysis else self.t("go"))
        except RuntimeError:
            pass
        if not self.trm_data:
            self.pill.setText("TRM unavailable")
        QMessageBox.warning(self, "COPGuard", msg)

    def run(self):
        if not self.trm_data:
            return
        e = self.exposure()
        spot = self.spot.value()
        self.inputs.update(e, spot=None if abs(spot - self.trm_data.last) < 0.005 else spot)
        self.run_btn.setEnabled(False); self.run_btn.setText(self.t("working"))
        self._run(run_analysis, self.show_result, trm=self.trm_data, exposure_usd=e["exposure_usd"],
                  days=e["horizon_days"], confidence=e["confidence"], side=e["side"], spot=spot,
                  col_rate=self.settings["col_rate"], us_rate=self.settings["us_rate"])

    def start_summary(self):
        lang, a = self.lang, self.analysis
        self._run(lambda: (lang, a, *ai_summary(a, lang)), self.on_summary)

    def on_summary(self, res):
        lang, a, text, src = res
        if lang != self.lang or a is not self.analysis:      # stale: the language or the analysis changed meanwhile
            return
        self.summary_text, self.summary_src = text, src
        try:
            self.summary_label.setText(text)
            self.summary_src_label.setText(self.t("by_claude") if src == "claude" else self.t("by_local"))
        except RuntimeError:
            pass

    def show_result(self, a: Analysis):
        self.analysis = a
        self.summary_text, self.summary_src = local_summary(a, self.lang), "local"
        self.render(a)
        if get_key():
            self.start_summary()
        snap = os.environ.get("COPGUARD_SNAPSHOT")       # used to make the README screenshots
        if snap:
            QTimer.singleShot(1500, lambda: (self.body.widget().grab().save(f"{snap}-full.png"),
                                             self.grab().save(f"{snap}-window.png"), QApplication.quit()))

    # ---------- dashboard
    def render(self, a: Analysis):
        w = QWidget(objectName="scroll"); wrap = QHBoxLayout(w); wrap.setContentsMargins(4, 4, 16, 24); wrap.setSpacing(26)
        side = QVBoxLayout(); side.addWidget(self._form(dark=True)); side.addStretch()
        col = QWidget(objectName="scroll"); col.setMaximumWidth(MAX_WIDTH)
        wrap.addLayout(side); wrap.addWidget(col, 100); wrap.addStretch(1)
        v = QVBoxLayout(col); v.setSpacing(20); v.setContentsMargins(0, 0, 0, 0)

        d = datetime.strptime(a.data_last_date, "%Y-%m-%d").date()
        v.addWidget(QLabel(long_date(d, self.lang), objectName="display"))
        chg = (f" · <span style='color:{DOWN if a.change_1d > 0 else UP}'>{a.change_1d:+.2%}</span> {self.t('vs_prev')}"
               if a.change_1d is not None else "")
        own = "" if self.inputs["spot"] is None else (" · TRM propia" if self.lang == "es" else " · your own TRM")
        sub = QLabel(f"TRM {trm(a.spot)} {self.t('in_force')}{chg}{own} · {a.n_obs:,} "
                     f"{'días de historia' if self.lang == 'es' else 'days of history'}", objectName="muted")
        v.addWidget(sub)

        # risk + briefing
        top = QHBoxLayout(); top.setSpacing(20)
        rk = QFrame(objectName="risk"); rv = QVBoxLayout(rk); rv.setContentsMargins(28, 24, 28, 24); rv.setSpacing(8)
        eb = QLabel(self.t("risk"), objectName="eyebrow"); eb.setStyleSheet(f"color: {COPPER_LIGHT};"); rv.addWidget(eb)
        n = QLabel(cop(a.risk.var)); n.setStyleSheet(f"font-family: '{MONO}'; font-size: 40px; color: {CREAM};")
        rv.addWidget(n)
        rv.addWidget(QLabel(self.t("risk_sub", conf=f"{a.confidence:.0%}", days=a.days, usd=f"US$ {a.risk.var / a.spot:,.0f}")))
        rv.addSpacing(6)
        for k, val in ((self.t("cvar"), cop(a.risk.cvar)), (self.t("equiv"), cop(a.exposure_usd * a.spot))):
            r = QHBoxLayout(); l1 = QLabel(k); l1.setStyleSheet(f"color: {SOFT_ON_DARK};"); r.addWidget(l1); r.addStretch()
            l2 = QLabel(val); l2.setStyleSheet(f"font-family: '{MONO}'; color: {CREAM};"); r.addWidget(l2); rv.addLayout(r)
        rv.addSpacing(8)
        reg = QLabel(f"{self.t('regime')}: {self.tr(a.regime.name)} · {a.regime.score}/100")
        rv.addWidget(reg); rv.addWidget(Meter(a.regime.score))
        note = QLabel(self.tr(a.regime.note)); note.setWordWrap(True); note.setStyleSheet(f"color: {SOFT_ON_DARK}; font-size: 12px;")
        rv.addWidget(note); rv.addStretch()
        top.addWidget(rk, 2)

        su = card(); suv = QVBoxLayout(su); suv.setContentsMargins(28, 24, 28, 24); suv.setSpacing(12)
        suv.addWidget(QLabel(self.t("summary"), objectName="eyebrow"))
        self.summary_label = QLabel(self.summary_text, objectName="body"); self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.summary_src_label = QLabel(self.t("by_claude") if self.summary_src == "claude" else self.t("by_local"),
                                        objectName="muted")
        self.summary_src_label.setWordWrap(True)
        suv.addWidget(self.summary_label); suv.addStretch(); suv.addWidget(self.summary_src_label)
        bt = QHBoxLayout(); c = QPushButton(self.t("copy")); c.clicked.connect(self.copy)
        e = QPushButton(self.t("export")); e.clicked.connect(self.export); bt.addWidget(c); bt.addWidget(e); bt.addStretch()
        suv.addLayout(bt)
        top.addWidget(su, 3)
        v.addLayout(top)

        # key figures
        o = a.outlook
        kr = QHBoxLayout(); kr.setSpacing(16)
        dir_col = {"UP": DOWN, "DOWN": UP, "NEUTRAL": MUTED}[o.direction]
        arrow = {"UP": "▲", "DOWN": "▼", "NEUTRAL": "■"}[o.direction]
        for title, big, small, colr in (
                (self.t("hedge"), f"{a.hedge.ratio:.0%}", f"VaR → {cop(a.hedge.var_hedged)}", ACCENT),
                (self.t("forward"), trm(a.carry.forward), f"{a.days} d · {'+' if a.carry.forward_points >= 0 else ''}"
                                                          f"{trm(a.carry.forward_points)} COP", INK),
                (self.t("regime"), self.tr(a.regime.name), f"vol {a.regime.vol_90d:.1%} · "
                                                           f"{'largo plazo' if self.lang == 'es' else 'long-run'} "
                                                           f"{a.regime.vol_long:.1%}", REGIME_COLOR[a.regime.name]),
                (self.t("outlook_k"), f"{arrow} {o.direction if self.lang == 'en' else {'UP': 'SUBE', 'DOWN': 'BAJA', 'NEUTRAL': 'NEUTRAL'}[o.direction]}",
                 f"{o.confidence:.0%} {self.t('conf_word')}", dir_col)):
            f = card(); fv = QVBoxLayout(f); fv.setContentsMargins(20, 16, 20, 16); fv.setSpacing(4)
            t_ = QLabel(title.upper()); t_.setStyleSheet(f"color: {MUTED}; font-family: '{MONO}'; font-size: 10px; letter-spacing: 1px;")
            b_ = QLabel(big); b_.setStyleSheet(f"font-family: '{MONO}'; font-size: 22px; color: {colr};")
            s_ = QLabel(small, objectName="muted")
            for x in (t_, b_, s_):
                fv.addWidget(x)
            kr.addWidget(f)
        v.addLayout(kr)

        self._outlook(v, a); self._mc(v, a); self._vol(v, a); self._hedge(v, a); self._stress(v, a)
        v.addSpacing(6); v.addWidget(QLabel(self.t("disclaimer"), objectName="muted"))
        self.body.setWidget(w)

    def _outlook(self, v, a):
        o = a.outlook
        v.addSpacing(8)
        head = eyebrow(self.t("outlook"))
        head.addWidget(pill(self.t({"UP": "up", "DOWN": "down", "NEUTRAL": "neutral"}[o.direction]),
                            {"UP": DOWN, "DOWN": UP, "NEUTRAL": MUTED}[o.direction]))
        v.addLayout(head)
        v.addWidget(QLabel(self.t("scenarios", days=a.days), objectName="h2"))
        row = QHBoxLayout(); row.setSpacing(16)
        for (name, x, p, c), colr in zip(o.scenarios, (UP, ACCENT, DOWN)):
            f = card(); fv = QVBoxLayout(f); fv.setContentsMargins(20, 16, 20, 16); fv.setSpacing(6)
            fv.addWidget(QLabel(self.tr(name), objectName="muted"))
            big = QLabel(f"{trm(x)}"); big.setStyleSheet(f"font-family: '{MONO}'; font-size: 22px;"); fv.addWidget(big)
            pr = QLabel(f"<span style='color:{colr}'>{p:.0%}</span> <span style='color:{MUTED}'>· {c:+.2%}</span>")
            pr.setStyleSheet(f"font-family: '{MONO}'; font-size: 13px;"); fv.addWidget(pr)
            fv.addWidget(Bar(p, colr))
            row.addWidget(f)
        v.addLayout(row)
        v.addWidget(QLabel(self.t("signals"), objectName="h2"))
        g = QGridLayout(); g.setHorizontalSpacing(16); g.setVerticalSpacing(16)
        for i, s in enumerate(o.signals):
            f = card(); fv = QVBoxLayout(f); fv.setContentsMargins(20, 16, 20, 16); fv.setSpacing(6)
            r = QHBoxLayout(); r.addWidget(QLabel(self.tr(s.name), objectName="h2")); r.addStretch()
            colr = DOWN if s.score > 0 else UP if s.score < 0 else MUTED
            r.addWidget(pill(f"{s.score:+d}", colr)); fv.addLayout(r)
            d = QLabel(s.detail_es if self.lang == "es" and s.detail_es else s.detail); d.setWordWrap(True); d.setStyleSheet(f"color: {MUTED}; font-size: 13px;"); fv.addWidget(d)
            g.addWidget(f, i // 2, i % 2)
        v.addLayout(g)
        why = QLabel(("Puntaje positivo: empuja la TRM al alza (peso más débil). La confianza nunca pasa del 70%: nadie "
                      "predice bien la dirección de la tasa de cambio.") if self.lang == "es" else
                     ("A positive score pushes the TRM up (a weaker peso). Confidence never goes above 70%: nobody "
                      "predicts exchange-rate direction reliably."), objectName="muted")
        why.setWordWrap(True); v.addWidget(why)

    def _mc(self, v, a):
        v.addSpacing(8); v.addLayout(eyebrow(self.t("mc")))
        counts, edges = np.histogram(a.terminal, bins=60)
        ch = QChart(); ch.setTitle(self.t("mc_title", days=a.days))
        top, base = QLineSeries(), QLineSeries()
        for i, c in enumerate(counts):            # stepped outline of the histogram
            for x in (edges[i], edges[i + 1]):
                top.append(float(x), float(c)); base.append(float(x), 0.0)
        self._mc_lines = (top, base)              # QAreaSeries doesn't own its boundary lines; keep them alive
        area = QAreaSeries(top, base); area.setColor(QColor(29, 60, 90, 150)); area.setBorderColor(QColor(ACCENT))
        ch.addSeries(area)
        markers = []
        for x, name, colr in ((a.spot, self.t("today"), INK), (a.risk.percentiles[5], "P5", COPPER),
                              (a.risk.percentiles[95], "P95", COPPER)):
            m = QLineSeries(); m.setName(f"{name} {trm(x)}"); m.setPen(QPen(QColor(colr), 2, Qt.DashLine))
            m.append(float(x), 0.0); m.append(float(x), float(counts.max()) * 1.05); ch.addSeries(m); markers.append(m)
        ax = QValueAxis(); ax.setLabelFormat("%.0f"); ax.setRange(float(edges[0]), float(edges[-1])); style_axis(ax)
        ay = QValueAxis(); ay.setLabelFormat("%d"); ay.setRange(0, float(counts.max()) * 1.1); style_axis(ay)
        ay.setTitleText(self.t("paths")); ay.setTitleBrush(QColor(MUTED))
        ch.addAxis(ax, Qt.AlignBottom); ch.addAxis(ay, Qt.AlignLeft)
        for sr in [area] + markers:
            sr.attachAxis(ax); sr.attachAxis(ay)
        ch.legend().markers(area)[0].setVisible(False)
        row = QHBoxLayout(); row.setSpacing(16)
        row.addWidget(chart_view(ch, 330), 3)
        sign = 1 if a.side == "receivable" else -1
        items = list(a.risk.percentiles.items())
        rows = [[f"P{p}", trm(x), f"{x / a.spot - 1:+.2%}", cop(sign * a.exposure_usd * (x - a.spot))] for p, x in items]
        colors = {(i, 3): (UP if sign * (x - a.spot) >= 0 else DOWN) for i, (_, x) in enumerate(items)}
        row.addWidget(grid_table([self.t("pct"), "TRM", self.t("change"), self.t("pnl")], rows, colors), 2)
        v.addLayout(row)
        v.addWidget(QLabel(f"P(TRM ↓) {a.risk.p_down:.1%} · P(TRM ↑) {a.risk.p_up:.1%} · "
                           f"{'VaR paramétrico' if self.lang == 'es' else 'parametric VaR'} {cop(a.risk.parametric_var)} · "
                           f"{'volatilidad del horizonte' if self.lang == 'es' else 'horizon volatility'} {a.risk.horizon_vol:.2%}",
                           objectName="muted"))

    def _vol(self, v, a):
        v.addSpacing(8); v.addLayout(eyebrow(self.t("vol")))
        rates = self.trm_data.rates.iloc[-260:]
        ch = QChart(); ch.setTitle(self.t("vol_title"))
        line = QLineSeries(); line.setName("TRM"); line.setPen(QPen(QColor(ACCENT), 2))
        for d, x in rates.items():
            line.append(QDateTime(d.to_pydatetime()).toMSecsSinceEpoch(), float(x))
        last = rates.index[-1]
        up, lo = QLineSeries(), QLineSeries()
        fut = pd.bdate_range(last, periods=a.days + 1)[1:]
        ms0 = QDateTime(last.to_pydatetime()).toMSecsSinceEpoch()
        up.append(ms0, a.spot); lo.append(ms0, a.spot)
        cum = np.cumsum(a.garch.forecast_var(a.days))
        for d, c in zip(fut, cum):
            ms = QDateTime(d.to_pydatetime()).toMSecsSinceEpoch()
            up.append(ms, a.spot * np.exp(1.96 * np.sqrt(c))); lo.append(ms, a.spot * np.exp(-1.96 * np.sqrt(c)))
        self._band_lines = (up, lo)
        band = QAreaSeries(up, lo); band.setName("95%"); band.setColor(QColor(184, 105, 46, 70)); band.setBorderColor(QColor(COPPER))
        ch.addSeries(line); ch.addSeries(band)
        ax = QDateTimeAxis(); ax.setFormat("MMM yy"); style_axis(ax); ch.addAxis(ax, Qt.AlignBottom)
        ay = QValueAxis(); ay.setLabelFormat("%.0f"); style_axis(ay); ch.addAxis(ay, Qt.AlignLeft)
        for s in (line, band):
            s.attachAxis(ax); s.attachAxis(ay)
        end = fut[-1] if len(fut) else last
        ax.setRange(QDateTime(rates.index[0].to_pydatetime()), QDateTime(end.to_pydatetime()))
        hi = max(float(rates.max()), a.spot * float(np.exp(1.96 * np.sqrt(cum[-1]))))
        lo_ = min(float(rates.min()), a.spot * float(np.exp(-1.96 * np.sqrt(cum[-1]))))
        ay.setRange(lo_ * 0.98, hi * 1.02)
        row = QHBoxLayout(); row.setSpacing(16); row.addWidget(chart_view(ch, 330), 3)
        rows = [[str(d), f"{s:.3%}", trm(l95), trm(h95)] for d, s, l95, h95, _l99, _h99 in a.vol_bands]
        row.addWidget(grid_table([self.t("day"), "σ", self.t("low95"), self.t("high95")], rows), 2)
        v.addLayout(row)
        g = a.garch
        v.addWidget(QLabel(f"GARCH(1,1): ω={g.omega:.2e}  α={g.alpha:.3f}  β={g.beta:.3f}  ·  persistence {g.persistence:.3f}  ·  "
                           f"half-life {g.half_life_days:.0f} d  ·  now {g.current_vol_annual:.1%}  ·  "
                           f"long-run {g.long_run_vol_annual:.1%}", objectName="muted"))

    def _hedge(self, v, a):
        es = self.lang == "es"
        v.addSpacing(8); v.addLayout(eyebrow(self.t("hedging")))
        c, h = a.carry, a.hedge
        row = QHBoxLayout(); row.setSpacing(16)
        f = card(); fv = QVBoxLayout(f); fv.setContentsMargins(24, 20, 24, 20); fv.setSpacing(8)
        t_ = QLabel((f"Cubra el {h.ratio:.0%} de la exposición" if es else f"Hedge {h.ratio:.0%} of the exposure"))
        t_.setStyleSheet(f"font-family: '{SERIF}'; font-size: 28px; color: {ACCENT};"); fv.addWidget(t_)
        if es:
            risk = "una TRM que baja" if a.side == "receivable" else "una TRM que sube"
            opt = "put sobre USD" if a.side == "receivable" else "call sobre USD"
            text = (f"Usted {'recibe' if a.side == 'receivable' else 'debe'} dólares, así que el riesgo es {risk}. Un "
                    f"forward fija {trm(c.forward)} para la parte cubierta; una opción {opt} en el dinero conserva el "
                    f"lado favorable a cambio de una prima. Régimen: {self.tr(a.regime.name).lower()} "
                    f"(×{a.regime.hedge_multiplier}).")
        else:
            text = h.explanation
        e = QLabel(text); e.setWordWrap(True); e.setStyleSheet(f"color: {MUTED}; font-size: 14px;"); fv.addWidget(e)
        fv.addSpacing(6)
        for k, val in (("VaR " + ("sin cobertura" if es else "without hedge"), cop(h.var_unhedged)),
                       ("VaR " + ("con forward" if es else "with forward"), cop(h.var_hedged))):
            r = QHBoxLayout(); r.addWidget(QLabel(k)); r.addStretch()
            l2 = QLabel(val); l2.setStyleSheet(f"font-family: '{MONO}'; font-size: 18px;"); r.addWidget(l2); fv.addLayout(r)
        fv.addStretch()
        row.addWidget(f, 1)
        pick = h.forward_pickup_cop
        opt = ("put" if a.side == "receivable" else "call") + (" sobre USD" if es else " on USD")
        rows = [
            ["Forward (paridad cubierta)" if es else "Forward (covered interest parity)", trm(c.forward)],
            ["Puntos forward" if es else "Forward points",
             f"{'+' if c.forward_points >= 0 else '-'}{trm(abs(c.forward_points))} ({c.forward_premium:+.2f}%/{'año' if es else 'yr'})"],
            [(("Puntos ganados" if pick >= 0 else "Puntos pagados") if es else
              ("Points earned" if pick >= 0 else "Points paid")) + (" (parte cubierta)" if es else " (hedged part)"), cop(abs(pick))],
            [("Prima de la " if es else "At-the-money ") + opt + (" en el dinero" if es else " premium"), cop(h.put_premium_cop)],
            ["Banco de la República", f"{c.col_rate:.2f}%"], ["Fed", f"{c.us_rate:.2f}%"],
            ["Diferencial" if es else "Rate differential", f"{c.differential:+.2f} pts"],
            [(f"Carry sobre el equivalente en COP, {a.days} días" if es else f"Carry on the COP equivalent, {a.days} days"),
             cop(c.carry_cop)],
        ]
        row.addWidget(grid_table([self.t("item"), self.t("value")], rows), 1)
        v.addLayout(row)

    def _stress(self, v, a):
        v.addSpacing(8); v.addLayout(eyebrow(self.t("stress")))
        v.addWidget(QLabel(self.t("stress_note"), objectName="muted"))
        rows = [[self.tr(s.name), s.start, s.end, f"{s.move:+.1%}", cop(s.loss_cop), trm(s.implied_trm)] for s in a.stress]
        v.addWidget(grid_table([self.t("scenario"), self.t("from"), self.t("to"), self.t("move"), self.t("loss"),
                                self.t("implied")], rows, {(i, 4): DOWN for i in range(len(rows))}))

    # ---------- actions
    def report(self):
        return markdown(self.analysis, self.summary_text)

    def copy(self):
        if self.analysis:
            QGuiApplication.clipboard().setText(self.report())

    def export(self):
        if not self.analysis:
            return
        path, _ = QFileDialog.getSaveFileName(self, self.t("export"),
                                              str(Path.home() / f"COPGuard {self.analysis.data_last_date}.md"),
                                              "Markdown (*.md);;Text (*.txt)")
        if path:
            Path(path).write_text(self.report(), encoding="utf-8")

    def present(self, on):
        if on:
            self.showFullScreen(); QApplication.instance().setStyleSheet(qss(1.1))
        else:
            self.showNormal(); QApplication.instance().setStyleSheet(qss())
        if self.analysis:
            self.render(self.analysis)

    def open_settings(self):
        if SettingsDialog(self).exec():
            if self.analysis:
                self.run()
            else:
                self.show_home()

    def open_account(self):
        AccountDialog(self).exec()

    def about(self):
        QMessageBox.about(self, "About COPGuard",
                          f"<b>COPGuard {__version__}</b><br>COP/USD risk intelligence by Blue Peak AI &amp; Finance "
                          "Solutions.<br><br>GARCH(1,1) · filtered historical simulation · VaR/CVaR · "
                          "covered interest parity · Garman-Kohlhagen options · historical stress tests.<br>"
                          "Official TRM from the Superintendencia Financiera (datos.gov.co). Not financial advice.<br><br>"
                          "Fonts: IBM Plex Sans and Mono, Instrument Serif (SIL Open Font License).<br>"
                          "Home photo: Bogotá from Usaquén by Alejandro Turola, CC0 (Wikimedia Commons).")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("COPGuard")
    load_fonts()
    app.setFont(QFont(SANS, 13))
    app.setStyleSheet(qss())
    if (ASSETS / "icon.png").exists():
        app.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
    w = MainWindow(); w.show()
    snap = os.environ.get("COPGUARD_SNAPSHOT")
    if snap:
        if not os.environ.get("COPGUARD_AUTORUN"):
            QTimer.singleShot(4000, lambda: (w.grab().save(f"{snap}-home.png"), QApplication.quit()))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
