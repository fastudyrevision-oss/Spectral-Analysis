# -*- coding: utf-8 -*-
"""
Analysis Summary Widget - Spectral Analysis Software

Read-only dashboard that aggregates and visualises results produced by
the five workflow steps.  No analysis logic lives here — it only reads
data already stored on the step widgets and presents it.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox,
    QScrollArea, QSizePolicy, QFrame, QGridLayout,
    QTableWidget, QTableWidgetItem, QHeaderView, QSplitter,
    QPushButton,
)
from PyQt6.QtGui import QFont
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from src.gui.charts import ChartEngine
from src.gui.gui_utils import (
    HighDpiToolbar as NavigationToolbar2QT,
    make_table_toolbar, on_copy_table_clicked, ForegroundDelegate,
    VCHistogramHoverHelper,
    ScatterHoverHelper,
)
import src.gui.theme as _theme
from src.gui.theme import (
    C_ACCENT, C_ACCENT2, C_SUCCESS, C_WARN, C_ERROR,
    C_BG_DEEP, C_BG_CARD, C_BG_INPUT, C_BG_PANEL,
    C_TEXT, C_TEXT2, C_TEXT_MUTED, C_BORDER,
    step_title_font, summary_banner_style, secondary_button_style,
    get_chart_bg, get_chart_text, get_chart_text2,
)

if TYPE_CHECKING:
    from src.gui.step1_widget import Step1Widget
    from src.gui.step2_widget import Step2Widget
    from src.gui.step3_widget import Step3Widget
    from src.gui.step4_widget import Step4Widget
    from src.gui.step5_widget import Step5Widget

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Theme-aware helpers
# ─────────────────────────────────────────────────────────────────────────────

def _card_bg() -> str:
    return _theme.C_BG_CARD if _theme.is_dark() else _theme.L_BG_RAISED

def _card_text() -> str:
    return _theme.C_TEXT2 if _theme.is_dark() else _theme.L_TEXT2

def _card_border(colour: str) -> str:
    return colour  # accent colours work on both themes

def _body_text() -> str:
    return _theme.C_TEXT2 if _theme.is_dark() else _theme.L_TEXT2

def _body_bg() -> str:
    return "transparent"

def _conclusions_bg() -> str:
    return _theme.C_BG_CARD if _theme.is_dark() else _theme.L_BG_RAISED

def _conclusions_border() -> str:
    return _theme.C_BORDER if _theme.is_dark() else _theme.L_BORDER

def _accent2() -> str:
    return _theme.C_ACCENT2 if _theme.is_dark() else _theme.L_ACCENT2

def _accent() -> str:
    return _theme.C_ACCENT if _theme.is_dark() else _theme.L_ACCENT

def _section_header_style() -> str:
    a2 = _accent2()
    a  = _accent()
    return (
        f"QLabel {{ color: {a2}; font-size: 11pt; font-weight: 700; "
        f"border-bottom: 2px solid {a}; padding-bottom: 4px; "
        f"background: transparent; }}"
    )

def _card_frame_style(colour: str) -> str:
    bg = _card_bg()
    return (
        f"QFrame {{ background-color: {bg}; border: 1px solid {colour}; "
        f"border-left: 4px solid {colour}; border-radius: 6px; }}"
    )

def _val_label_style(colour: str) -> str:
    return (
        f"QLabel {{ color: {colour}; font-size: 18pt; font-weight: 700; "
        f"background: transparent; border: none; }}"
    )

def _title_label_style() -> str:
    ct = _card_text()
    return (
        f"QLabel {{ color: {ct}; font-size: 8pt; "
        f"background: transparent; border: none; }}"
    )

def _subtitle_style() -> str:
    ct = _body_text()
    return f"QLabel {{ color: {ct}; font-size: 9pt; background: transparent; }}"

def _stats_label_style() -> str:
    ct = _body_text()
    return f"QLabel {{ color: {ct}; font-size: 9pt; background: transparent; }}"

def _conclusions_label_style() -> str:
    bg     = _conclusions_bg()
    border = _conclusions_border()
    a2     = _accent2()
    ct     = _body_text()
    return (
        f"QLabel {{ color: {ct}; font-size: 9pt; "
        f"background-color: {bg}; border: 1px solid {border}; "
        f"border-left: 4px solid {a2}; border-radius: 6px; padding: 10px; }}"
    )


def _section_header(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(_section_header_style())
    return lbl


def _mini_canvas(figsize=(5, 2.6), dpi=90) -> tuple[Figure, FigureCanvasQTAgg]:
    chart_bg = get_chart_bg()
    fig = Figure(figsize=figsize, dpi=dpi)
    fig.patch.set_facecolor(chart_bg)
    canvas = FigureCanvasQTAgg(fig)
    canvas.setStyleSheet(f"background-color: {chart_bg};")
    canvas.setMinimumHeight(180)
    canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    return fig, canvas


# ─────────────────────────────────────────────────────────────────────────────
# Main widget
# ─────────────────────────────────────────────────────────────────────────────

class SummaryWidget(QWidget):
    """
    Read-only Analysis Summary dashboard.

    Parameters
    ----------
    step1..step5 : step widget instances
        References to the live step widgets — data is read from them on refresh.
    """

    def __init__(self, step1, step2, step3, step4, step5, uprsa=None, step6=None):
        super().__init__()
        self._s1 = step1
        self._s2 = step2
        self._s3 = step3
        self._s4 = step4
        self._s5 = step5
        self._uprsa = uprsa
        self._s6 = step6

        self._cleared = False  # True after Clear; suppresses auto-refresh on tab-switch

        # ── stat-card references (updated on refresh) ─────────────────────
        self._card_peaks: QLabel | None = None
        self._card_elements: QLabel | None = None
        self._card_primary: QLabel | None = None
        self._card_mean_vc: QLabel | None = None
        self._card_uprsa: QLabel | None = None
        self._card_confirmed_lines: QLabel | None = None
        self._card_f1: QLabel | None = None
        self._card_sbr: QLabel | None = None

        # ── executive chart canvases ──────────────────────────────────────
        self._funnel_fig,  self._funnel_canvas  = _mini_canvas((5.5, 4.4))
        self._funnel_canvas.setMinimumHeight(320)
        self._metrics_fig, self._metrics_canvas = _mini_canvas((5.5, 4.4))
        self._metrics_canvas.setMinimumHeight(320)

        # ── collapsible step 1-5 chart canvases ───────────────────────────
        self._peak_fig,    self._peak_canvas    = _mini_canvas((5, 2.8))
        self._s1_fig,      self._s1_canvas      = _mini_canvas((5, 2.8))
        self._elem_fig,    self._elem_canvas     = _mini_canvas((5, 2.8))
        self._score_fig,   self._score_canvas    = _mini_canvas((5, 4.2))
        self._score_canvas.setMinimumHeight(300)
        self._rank_fig,    self._rank_canvas     = _mini_canvas((5, 2.8))
        self._scatter_fig, self._scatter_canvas  = _mini_canvas((5, 2.8))
        self._vc_fig,      self._vc_canvas       = _mini_canvas((8, 2.8))

        self._build_ui()
        self._show_all_placeholders()

    # ──────────────────────────────────────────────────────────────────────
    # UI construction
    # ──────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        """Build the full dashboard layout."""
        # Outer scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(12, 12, 12, 12)
        content_layout.setSpacing(14)

        # ── Title + action buttons row ────────────────────────────────────
        title_row = QHBoxLayout()
        title_row.setSpacing(8)

        title = QLabel("📊  Analysis Summary")
        title.setStyleSheet(step_title_font(14))
        self._title_lbl = title
        title_row.addWidget(title, stretch=1)

        self._reload_button = QPushButton("↻  Reload Data")
        self._reload_button.setToolTip("Re-read all step results and refresh the dashboard")
        self._reload_button.setStyleSheet(secondary_button_style())
        self._reload_button.clicked.connect(self.refresh)
        title_row.addWidget(self._reload_button)

        self._export_png_btn = QPushButton("🖼  Export PNG")
        self._export_png_btn.setToolTip("Save all summary charts as PNG images")
        self._export_png_btn.setStyleSheet(secondary_button_style())
        self._export_png_btn.clicked.connect(self._on_export_png)
        title_row.addWidget(self._export_png_btn)

        self._export_csv_btn = QPushButton("📄  Export CSV")
        self._export_csv_btn.setToolTip("Save all summary tables as CSV files")
        self._export_csv_btn.setStyleSheet(secondary_button_style())
        self._export_csv_btn.clicked.connect(self._on_export_csv)
        title_row.addWidget(self._export_csv_btn)

        self._export_pdf_btn = QPushButton("📑  Export PDF")
        self._export_pdf_btn.setToolTip("Save a full summary report as a PDF")
        self._export_pdf_btn.setStyleSheet(secondary_button_style())
        self._export_pdf_btn.clicked.connect(self._on_export_pdf)
        title_row.addWidget(self._export_pdf_btn)

        self._clear_button = QPushButton("✕  Clear")
        self._clear_button.setToolTip("Reset all charts and tables to their placeholder state")
        self._clear_button.setStyleSheet(secondary_button_style())
        self._clear_button.clicked.connect(self._clear)
        title_row.addWidget(self._clear_button)

        content_layout.addLayout(title_row)

        subtitle = QLabel(
            "Executive summary of Final Sample Composition, UPRSA Peak Recovery, "
            "and Step 6 Model Performance.  Detailed Step 1–5 charts can be expanded below."
        )
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(_subtitle_style())
        self._subtitle_lbl = subtitle
        content_layout.addWidget(subtitle)

        # ── Stat cards row ────────────────────────────────────────────────
        self._section_key_metrics = _section_header("Executive Key Metrics")
        content_layout.addWidget(self._section_key_metrics)
        cards_row_1 = QHBoxLayout()
        cards_row_1.setSpacing(10)
        self._card_peaks    = self._make_card("Detected Peaks",     "—", C_ACCENT,  cards_row_1)
        self._card_elements = self._make_card("Ranked Species",     "—", C_ACCENT2, cards_row_1)
        self._card_primary  = self._make_card("Primary Element",    "—", C_SUCCESS, cards_row_1)
        self._card_mean_vc  = self._make_card("Mean VC",            "—", C_WARN,    cards_row_1)
        content_layout.addLayout(cards_row_1)

        cards_row_2 = QHBoxLayout()
        cards_row_2.setSpacing(10)
        self._card_uprsa           = self._make_card("UPRSA Recovered",           "—", C_ACCENT,  cards_row_2)
        self._card_confirmed_lines = self._make_card("Confirmed Lines (VC≥0.70)", "—", C_SUCCESS, cards_row_2)
        self._card_f1              = self._make_card("Model F1-Score",            "—", C_ACCENT2, cards_row_2)
        self._card_sbr             = self._make_card("SBR Improvement",           "—", C_WARN,    cards_row_2)
        content_layout.addLayout(cards_row_2)

        # ── Final Composition section ─────────────────────────────────────
        self._section_composition = _section_header("Final Sample Composition")
        content_layout.addWidget(self._section_composition)
        self._composition_table = self._make_small_table(
            ["Element", "Confidence Tier", "Matched Lines", "Mean VC", "Avg Δλ (nm)", "Best Lines (nm)"],
            220,
        )
        self._composition_table.setItemDelegateForColumn(1, ForegroundDelegate(self._composition_table))
        content_layout.addWidget(self._wrap_table(self._composition_table, "Identified & Ranked Elements"))

        # ── UPRSA Peak Recovery section ───────────────────────────────────
        self._section_uprsa = _section_header("UPRSA Peak Recovery")
        content_layout.addWidget(self._section_uprsa)
        self._uprsa_stats_lbl = QLabel("No UPRSA recovery data available yet.")
        self._uprsa_stats_lbl.setWordWrap(True)
        self._uprsa_stats_lbl.setStyleSheet(_stats_label_style())
        content_layout.addWidget(self._uprsa_stats_lbl)
        self._uprsa_table = self._make_small_table(
            ["Wavelength (nm)", "Intensity", "Local SNR", "PQI", "Status"],
            180,
        )
        content_layout.addWidget(self._wrap_table(self._uprsa_table, "Top Recovered Unassigned Peaks (PQI ≥ Threshold)"))

        # ── Step 6 Model Performance section ──────────────────────────────
        self._section_s6 = _section_header("Step 6: Model Performance & Pipeline Funnel")
        content_layout.addWidget(self._section_s6)
        self._step6_stats_lbl = QLabel("Run Step 6 (Model Performance) to populate classification metrics.")
        self._step6_stats_lbl.setWordWrap(True)
        self._step6_stats_lbl.setStyleSheet(_stats_label_style())
        content_layout.addWidget(self._step6_stats_lbl)
        s6_row = QHBoxLayout()
        s6_row.setSpacing(10)
        s6_row.addWidget(self._wrap_canvas(self._funnel_canvas, "Multi-Stage Pipeline Funnel (incl. UPRSA)"))
        s6_row.addWidget(self._wrap_canvas(self._metrics_canvas, "Model Performance Metrics"))
        content_layout.addLayout(s6_row)

        # ── Conclusions ───────────────────────────────────────────────────
        self._section_conclusions = _section_header("Executive Conclusions")
        content_layout.addWidget(self._section_conclusions)
        self._conclusions_lbl = QLabel(
            "Run the analysis steps, then navigate back to this tab "
            "to see an automated executive summary of key findings."
        )
        self._conclusions_lbl.setWordWrap(True)
        self._conclusions_lbl.setStyleSheet(_conclusions_label_style())
        content_layout.addWidget(self._conclusions_lbl)

        # ── Collapsible Detailed Step 1–5 Snapshots ───────────────────────
        self._details_toggle_btn = QPushButton("▶  Show Detailed Step 1–5 Snapshots")
        self._details_toggle_btn.setCheckable(True)
        self._details_toggle_btn.setChecked(False)
        self._details_toggle_btn.setStyleSheet(secondary_button_style())
        self._details_toggle_btn.clicked.connect(self._on_toggle_details)
        content_layout.addWidget(self._details_toggle_btn)

        self._details_container = QWidget()
        details_layout = QVBoxLayout(self._details_container)
        details_layout.setContentsMargins(0, 4, 0, 0)
        details_layout.setSpacing(12)
        self._details_container.setVisible(False)

        # ── Step 1 section ────────────────────────────────────────────────
        self._section_s1 = _section_header("① Baseline Correction")
        details_layout.addWidget(self._section_s1)
        s1_row = QHBoxLayout()
        s1_row.setSpacing(10)
        s1_row.addWidget(self._wrap_canvas(self._s1_canvas, "Corrected Spectrum Preview"))
        self._s1_stats_lbl = QLabel("No baseline correction data available.")
        self._s1_stats_lbl.setWordWrap(True)
        self._s1_stats_lbl.setStyleSheet(_stats_label_style())
        s1_row.addWidget(self._s1_stats_lbl)
        details_layout.addLayout(s1_row)

        # ── Step 2 section ────────────────────────────────────────────────
        self._section_s2 = _section_header("② Peak Detection")
        details_layout.addWidget(self._section_s2)
        s2_row = QHBoxLayout()
        s2_row.setSpacing(10)
        s2_row.addWidget(self._wrap_canvas(self._peak_canvas, "Peak Intensity Distribution"))

        # top-10 peaks table
        self._peaks_table = self._make_small_table(
            ["Wavelength (nm)", "Intensity"], 200
        )
        s2_row.addWidget(self._wrap_table(self._peaks_table, "Top Detected Peaks"))
        details_layout.addLayout(s2_row)

        # ── Step 3 section ────────────────────────────────────────────────
        self._section_s3 = _section_header("③ Element Identification")
        details_layout.addWidget(self._section_s3)
        s3_row = QHBoxLayout()
        s3_row.setSpacing(10)
        s3_row.addWidget(self._wrap_canvas(self._elem_canvas, "Element Frequency"))
        s3_row.addWidget(self._wrap_canvas(self._score_canvas, "Match Scores"))
        details_layout.addLayout(s3_row)

        # ── Step 4 section ────────────────────────────────────────────────
        self._section_s4 = _section_header("④ Elemental Preferences")
        details_layout.addWidget(self._section_s4)
        s4_row = QHBoxLayout()
        s4_row.setSpacing(10)
        s4_row.addWidget(self._wrap_canvas(self._rank_canvas, "Element Ranking"))
        self._scatter_hover = ScatterHoverHelper(self._scatter_canvas)
        s4_row.addWidget(self._wrap_canvas(self._scatter_canvas, "Emission Line Scores"))

        self._rank_table = self._make_small_table(
            ["Element", "Wins", "Total Score"], 200
        )
        s4_row.addWidget(self._wrap_table(self._rank_table, "Top Elements"))
        details_layout.addLayout(s4_row)

        # ── Step 5 section ────────────────────────────────────────────────
        self._section_s5 = _section_header("⑤ Validation with Reference Spectra")
        details_layout.addWidget(self._section_s5)
        self._vc_hover = VCHistogramHoverHelper(self._vc_canvas)
        details_layout.addWidget(self._wrap_canvas(self._vc_canvas, "Validation Coefficient Distribution"))

        self._vc_table = self._make_small_table(
            ["Wavelength (nm)", "VC", "Quality"], 180
        )
        self._vc_table.setItemDelegateForColumn(2, ForegroundDelegate(self._vc_table))
        details_layout.addWidget(self._wrap_table(self._vc_table, "Validation Results"))

        content_layout.addWidget(self._details_container)
        content_layout.addStretch()

        scroll.setWidget(content)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    # ──────────────────────────────────────────────────────────────────────
    # Layout helpers
    # ──────────────────────────────────────────────────────────────────────

    def _make_card(self, title: str, value: str, colour: str,
                   layout: QHBoxLayout) -> QLabel:
        """Create a stat card, add to layout, return the value QLabel."""
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setStyleSheet(_card_frame_style(colour))
        cl = QVBoxLayout(card)
        cl.setContentsMargins(10, 8, 10, 8)
        cl.setSpacing(2)
        val_lbl = QLabel(value)
        val_lbl.setStyleSheet(_val_label_style(colour))
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(_title_label_style())
        cl.addWidget(val_lbl)
        cl.addWidget(title_lbl)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout.addWidget(card)
        # Store card frame ref for theme updates
        if not hasattr(self, '_card_frames'):
            self._card_frames: list[tuple[QFrame, QLabel, QLabel, str]] = []
        self._card_frames.append((card, val_lbl, title_lbl, colour))
        return val_lbl

    def _wrap_canvas(self, canvas: FigureCanvasQTAgg, title: str) -> QGroupBox:
        box = QGroupBox(title)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(4, 4, 4, 4)
        bl.addWidget(canvas)
        box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        return box

    def _wrap_table(self, table: QTableWidget, title: str) -> QGroupBox:
        """Wrap a table in a QGroupBox with an integrated copy toolbar."""
        box = QGroupBox(title)
        bl = QVBoxLayout(box)
        bl.setContentsMargins(4, 4, 4, 4)
        bl.setSpacing(0)

        # Build toolbar + container via shared utility
        _container, copy_btn, row_label = make_table_toolbar(
            table, row_label_text="— rows"
        )
        copy_btn.clicked.connect(
            lambda _checked, t=table, b=copy_btn, l=row_label: on_copy_table_clicked(t, b, l)
        )

        # Store refs so populate methods can update them
        if not hasattr(self, '_table_toolbars'):
            self._table_toolbars: dict = {}
        self._table_toolbars[id(table)] = (copy_btn, row_label)

        bl.addWidget(_container)
        box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        return box

    def _update_table_toolbar(self, table: QTableWidget) -> None:
        """Enable copy button and update row label after a table is populated."""
        entry = self._table_toolbars.get(id(table))
        if entry is None:
            return
        copy_btn, row_label = entry
        n = table.rowCount()
        row_label.setText(f"{n} row{'s' if n != 1 else ''}")
        copy_btn.setEnabled(n > 0)
        copy_btn.setChecked(False)
        copy_btn.setText("⎘  Copy")

    def _reset_table_toolbar(self, table: QTableWidget) -> None:
        """Disable copy button and reset row label when a table is cleared."""
        entry = self._table_toolbars.get(id(table))
        if entry is None:
            return
        copy_btn, row_label = entry
        row_label.setText("— rows")
        copy_btn.setEnabled(False)
        copy_btn.setChecked(False)
        copy_btn.setText("⎘  Copy")

    def _make_small_table(self, headers: list[str], min_height: int) -> QTableWidget:
        t = QTableWidget()
        t.setColumnCount(len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        t.setSortingEnabled(True)
        t.setMinimumHeight(min_height)
        hdr = t.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        return t

    def _on_toggle_details(self, checked: bool) -> None:
        """Show or hide the collapsible Step 1–5 detailed chart snapshots."""
        self._details_container.setVisible(checked)
        self._details_toggle_btn.setText(
            "▼  Hide Detailed Step 1–5 Snapshots" if checked
            else "▶  Show Detailed Step 1–5 Snapshots"
        )

    # ──────────────────────────────────────────────────────────────────────
    # Theme
    # ──────────────────────────────────────────────────────────────────────

    def apply_theme(self) -> None:
        """Refresh all inline styles and chart backgrounds when theme changes."""
        chart_bg = get_chart_bg()

        # Section headers
        for lbl in [self._section_key_metrics, self._section_composition,
                    self._section_uprsa, self._section_s6,
                    self._section_s1, self._section_s2,
                    self._section_s3, self._section_s4, self._section_s5,
                    self._section_conclusions]:
            lbl.setStyleSheet(_section_header_style())

        # Title, subtitle, stat text
        self._title_lbl.setStyleSheet(step_title_font(14))
        self._subtitle_lbl.setStyleSheet(_subtitle_style())
        self._s1_stats_lbl.setStyleSheet(_stats_label_style())
        self._uprsa_stats_lbl.setStyleSheet(_stats_label_style())
        self._step6_stats_lbl.setStyleSheet(_stats_label_style())
        self._conclusions_lbl.setStyleSheet(_conclusions_label_style())

        # Action buttons
        from src.gui.theme import secondary_button_style
        self._reload_button.setStyleSheet(secondary_button_style())
        self._clear_button.setStyleSheet(secondary_button_style())
        self._export_png_btn.setStyleSheet(secondary_button_style())
        self._export_csv_btn.setStyleSheet(secondary_button_style())
        self._export_pdf_btn.setStyleSheet(secondary_button_style())
        self._details_toggle_btn.setStyleSheet(secondary_button_style())

        # Stat cards
        if hasattr(self, '_card_frames'):
            for card, val_lbl, title_lbl, colour in self._card_frames:
                card.setStyleSheet(_card_frame_style(colour))
                title_lbl.setStyleSheet(_title_label_style())
                # val_lbl colour stays the accent — no change needed

        # Chart canvases — update background then fully re-render so
        # axis labels, titles and tick colors pick up the new theme.
        chart_bg = get_chart_bg()
        for fig, canvas in [
            (self._funnel_fig,  self._funnel_canvas),
            (self._metrics_fig, self._metrics_canvas),
            (self._s1_fig,      self._s1_canvas),
            (self._peak_fig,    self._peak_canvas),
            (self._elem_fig,    self._elem_canvas),
            (self._score_fig,   self._score_canvas),
            (self._rank_fig,    self._rank_canvas),
            (self._scatter_fig, self._scatter_canvas),
            (self._vc_fig,      self._vc_canvas),
        ]:
            fig.patch.set_facecolor(chart_bg)
            canvas.setStyleSheet(f"background-color: {chart_bg};")

        # Re-render all charts with updated theme colors
        if hasattr(self, "_vc_hover"):
            self._vc_hover.update_theme()
        if hasattr(self, "_scatter_hover"):
            self._scatter_hover.update_theme()
        self.refresh()

    # ──────────────────────────────────────────────────────────────────────
    # Placeholder rendering
    # ──────────────────────────────────────────────────────────────────────

    def _show_all_placeholders(self):
        if hasattr(self, "_vc_hover"):
            self._vc_hover.hide_popup()
        if hasattr(self, "_scatter_hover"):
            self._scatter_hover.hide_popup()
        for fig, canvas in [
            (self._funnel_fig,  self._funnel_canvas),
            (self._metrics_fig, self._metrics_canvas),
            (self._s1_fig,      self._s1_canvas),
            (self._peak_fig,    self._peak_canvas),
            (self._elem_fig,    self._elem_canvas),
            (self._score_fig,   self._score_canvas),
            (self._rank_fig,    self._rank_canvas),
            (self._scatter_fig, self._scatter_canvas),
            (self._vc_fig,      self._vc_canvas),
        ]:
            fig.clear()
            ax = fig.add_subplot(111)
            ChartEngine._show_placeholder(ax, "No data — run analysis first")
            ChartEngine.apply_dark_style(fig, ax)   # theme-aware: respects is_dark()
            canvas.draw()

    # ──────────────────────────────────────────────────────────────────────
    # Refresh  (called when user switches to this tab)
    # ──────────────────────────────────────────────────────────────────────

    def refresh(self):
        """Pull the latest data from every step widget and update all panels."""
        from PyQt6.QtWidgets import QApplication
        self._cleared = False  # explicit refresh rearms auto-refresh
        for step_fn in (
            self._refresh_step1,
            self._refresh_step2,
            self._refresh_step3,
            self._refresh_step4,
            self._refresh_step5,
            self._refresh_uprsa,
            self._refresh_step6,
            self._refresh_composition,
            self._refresh_conclusions,
        ):
            step_fn()
            QApplication.processEvents()

    def refresh_if_not_cleared(self) -> None:
        """Called on tab-switch. Skips refresh when user has explicitly cleared."""
        if not self._cleared:
            self.refresh()

    def _clear(self):
        """Reset all charts and tables to placeholder state without re-reading data."""
        self._cleared = True  # suppress auto-refresh on next tab-switch
        self._show_all_placeholders()

        # Reset stat cards
        for lbl, default in [
            (self._card_peaks,           "—"),
            (self._card_elements,        "—"),
            (self._card_primary,         "—"),
            (self._card_mean_vc,         "—"),
            (self._card_uprsa,           "—"),
            (self._card_confirmed_lines, "—"),
            (self._card_f1,              "—"),
            (self._card_sbr,             "—"),
        ]:
            if lbl is not None:
                lbl.setText(default)

        # Reset stats labels
        self._s1_stats_lbl.setText("No baseline correction data available.")
        self._uprsa_stats_lbl.setText("No UPRSA recovery data available yet.")
        self._step6_stats_lbl.setText("Run Step 6 (Model Performance) to populate classification metrics.")

        # Clear tables
        for table in (
            self._composition_table, self._uprsa_table,
            self._peaks_table, self._rank_table, self._vc_table,
        ):
            table.setSortingEnabled(False)
            table.setRowCount(0)
            table.setSortingEnabled(True)
            self._reset_table_toolbar(table)

        # Reset conclusions
        self._conclusions_lbl.setText(
            "Run the analysis steps, then navigate back to this tab "
            "to see an automated executive summary of key findings."
        )

        logger.debug("Analysis Summary cleared")

    # ── Step 1 ────────────────────────────────────────────────────────────

    def _refresh_step1(self):
        data = getattr(self._s1, 'processed_data', None)
        fig, canvas = self._s1_fig, self._s1_canvas
        fig.clear()
        ax = fig.add_subplot(111)
        if data is not None:
            try:
                wl = np.asarray(data.wavelength)
                corr = np.asarray(data.corrected)
                ax.plot(wl, corr, color=C_ACCENT, linewidth=0.9, alpha=0.95)
                ax.set_xlabel("Wavelength (nm)", fontsize=11)   # was 8
                ax.set_ylabel("Intensity", fontsize=11)          # was 8
                ax.set_title("Corrected Spectrum", fontsize=12)  # was 9
                ChartEngine.apply_dark_style(fig, ax)
                pts = len(wl)
                rng = f"{wl.min():.2f} – {wl.max():.2f} nm"
                self._s1_stats_lbl.setText(
                    f"Points: {pts:,}\nWavelength range: {rng}\n"
                    f"Corrected range: {corr.min():.3g} – {corr.max():.3g}"
                )
            except Exception:
                logger.exception("summary step1 chart failed")
                ChartEngine._show_placeholder(ax, "Chart unavailable")
                ChartEngine.apply_dark_style(fig, ax)
        else:
            ChartEngine._show_placeholder(ax, "No data — run Step 1 first")
            ChartEngine.apply_dark_style(fig, ax)
            self._s1_stats_lbl.setText("No baseline correction data available.")
        canvas.draw()

    # ── Step 2 ────────────────────────────────────────────────────────────

    def _refresh_step2(self):
        peaks = getattr(self._s2, 'detected_peaks', None)
        fig, canvas = self._peak_fig, self._peak_canvas
        fig.clear()
        ax = fig.add_subplot(111)

        if peaks:
            try:
                intensities = np.array([p.intensity for p in peaks])
                ax.hist(intensities, bins=min(30, len(peaks)),
                        color=C_ACCENT2, edgecolor='none', alpha=0.85)
                ax.set_xlabel("Intensity", color=get_chart_text(), fontsize=11)              # was 8
                ax.set_ylabel("Count", color=get_chart_text(), fontsize=11)                   # was 8
                ax.set_title("Peak Intensity Distribution", color=get_chart_text(), fontsize=12)  # was 9
                ChartEngine.apply_dark_style(fig, ax)

                # Update stat card
                self._card_peaks.setText(str(len(peaks)))

                # Top-10 peaks table
                sorted_peaks = sorted(peaks, key=lambda p: p.intensity, reverse=True)[:10]
                self._peaks_table.setRowCount(len(sorted_peaks))
                for i, pk in enumerate(sorted_peaks):
                    self._peaks_table.setItem(i, 0, QTableWidgetItem(f"{pk.wavelength:.4f}"))
                    self._peaks_table.setItem(i, 1, QTableWidgetItem(f"{pk.intensity:.4g}"))
                self._update_table_toolbar(self._peaks_table)
            except Exception:
                logger.exception("summary step2 chart failed")
                ChartEngine._show_placeholder(ax, "Chart unavailable")
                ChartEngine.apply_dark_style(fig, ax)
        else:
            ChartEngine._show_placeholder(ax, "No data — run Step 2 first")
            ChartEngine.apply_dark_style(fig, ax)
            self._card_peaks.setText("—")
            self._peaks_table.setRowCount(0)
            self._reset_table_toolbar(self._peaks_table)
        canvas.draw()

    # ── Step 3 ────────────────────────────────────────────────────────────

    @staticmethod
    def _valid_identified_elements(matches) -> set[str]:
        """Return unique non-empty, non-NaN element names from Step 3 matches."""
        result: set[str] = set()
        for m in (matches or []):
            elem = getattr(m, 'element', None)
            if elem is None or (isinstance(elem, float) and elem != elem):
                continue
            s = str(elem).strip()
            if s and s.lower() not in ('nan', 'none', '—'):
                result.add(s)
        return result

    def _refresh_step3(self):
        matches = getattr(self._s3, 'matches', None)

        # Frequency chart
        self._elem_fig.clear()
        ax_f = self._elem_fig.add_subplot(111)
        if matches:
            ChartEngine.render_element_frequency_chart(ax_f, matches)
        else:
            ChartEngine._show_placeholder(ax_f, "No data — run Step 3 first")
            ChartEngine.apply_dark_style(self._elem_fig, ax_f)
        self._elem_canvas.draw()

        # Score scatter chart
        self._score_fig.clear()
        ax_s = self._score_fig.add_subplot(111)
        if matches:
            ChartEngine.render_match_score_scatter(ax_s, matches)
        else:
            ChartEngine._show_placeholder(ax_s, "No data — run Step 3 first")
            ChartEngine.apply_dark_style(self._score_fig, ax_s)
        self._score_canvas.draw()

        # Stat card
        if matches:
            identified = self._valid_identified_elements(matches)
            self._card_elements.setText(str(len(identified)))
        else:
            self._card_elements.setText("—")

    # ── Step 4 ────────────────────────────────────────────────────────────

    def _refresh_step4(self):
        results = getattr(self._s4, 'analysis_results', None)

        # Ranking chart
        self._rank_fig.clear()
        ax_r = self._rank_fig.add_subplot(111)
        if results and 'ranking' in results:
            ChartEngine.render_ranking_chart(ax_r, results['ranking'])
        else:
            ChartEngine._show_placeholder(ax_r, "No data — run Step 4 first")
            ChartEngine.apply_dark_style(self._rank_fig, ax_r)
        self._rank_canvas.draw()

        # Scatter chart
        self._scatter_fig.clear()
        ax_sc = self._scatter_fig.add_subplot(111)
        if results and 'winner_lines' in results:
            ChartEngine.render_score_scatter(ax_sc, results['winner_lines'])
        else:
            ChartEngine._show_placeholder(ax_sc, "No data — run Step 4 first")
            ChartEngine.apply_dark_style(self._scatter_fig, ax_sc)
        self._scatter_canvas.draw()

        # Ranking table (top 5) and stat card
        if results and 'ranking' in results:
            rdf = results['ranking']
            top = rdf.sort_values(
                by=['Wins', 'Total_Score'], ascending=[False, False]
            ).head(5)
            self._rank_table.setRowCount(len(top))
            for i, (_, row) in enumerate(top.iterrows()):
                self._rank_table.setItem(i, 0, QTableWidgetItem(str(row['Element'])))
                self._rank_table.setItem(i, 1, QTableWidgetItem(str(int(row['Wins']))))
                self._rank_table.setItem(i, 2, QTableWidgetItem(f"{row['Total_Score']:.3e}"))
            self._update_table_toolbar(self._rank_table)
            primary = str(results.get('primary_element', '—'))
            self._card_primary.setText(primary)
        else:
            self._rank_table.setRowCount(0)
            self._reset_table_toolbar(self._rank_table)
            self._card_primary.setText("—")

    # ── Step 5 ────────────────────────────────────────────────────────────

    def _refresh_step5(self):
        vresults = getattr(self._s5, 'validation_results', None)

        # VC Histogram
        self._vc_fig.clear()
        ax_v = self._vc_fig.add_subplot(111)
        if vresults is not None and not vresults.empty:
            ChartEngine.render_vc_histogram(ax_v, vresults)
        else:
            ChartEngine._show_placeholder(ax_v, "No data — run Step 5 first")
            ChartEngine.apply_dark_style(self._vc_fig, ax_v)
        self._vc_canvas.draw()

        # VC table and mean VC card
        if vresults is not None and not vresults.empty:
            self._vc_table.setRowCount(len(vresults))
            for i, (_, row) in enumerate(vresults.iterrows()):
                self._vc_table.setItem(i, 0, QTableWidgetItem(
                    f"{row['Wavelength_nm']:.2f}"))
                vc_val = row.get('Validation_Coefficient')
                tier, cell_bg, cell_fg = ChartEngine.classify_vc(vc_val)
                vc_str = f"{float(vc_val):.4f}" if (vc_val is not None and
                          not (isinstance(vc_val, float) and
                          __import__('math').isnan(vc_val))) else "—"
                self._vc_table.setItem(i, 1, QTableWidgetItem(vc_str))
                from PyQt6.QtGui import QColor
                quality_item = QTableWidgetItem(tier)
                quality_item.setBackground(QColor(cell_bg))
                quality_item.setForeground(QColor(cell_fg))
                self._vc_table.setItem(i, 2, quality_item)

            self._update_table_toolbar(self._vc_table)

            valid = vresults['Validation_Coefficient'].dropna()
            if not valid.empty:
                mean_vc = valid.mean()
                _, colour, _ = ChartEngine.classify_vc(mean_vc)
                self._card_mean_vc.setText(f"{mean_vc:.3f}")
                self._card_mean_vc.setStyleSheet(
                    f"QLabel {{ color: {colour}; font-size: 18pt; font-weight: 700; "
                    f"background: transparent; border: none; }}"
                )
            else:
                self._card_mean_vc.setText("—")
        else:
            self._vc_table.setRowCount(0)
            self._reset_table_toolbar(self._vc_table)
            self._card_mean_vc.setText("—")

    # ── Executive: UPRSA Peak Recovery ────────────────────────────────────

    def _refresh_uprsa(self):
        ures = getattr(self._uprsa, 'uprsa_result', None) if self._uprsa else None
        self._uprsa_table.setSortingEnabled(False)
        if ures is not None:
            acc = getattr(ures, 'accepted_count', 0)
            unass = getattr(ures, 'unassigned_count', 0)
            rej = getattr(ures, 'rejected_count', 0)
            det = getattr(ures, 'detected_count', 0)
            conf = getattr(ures, 'confirmed_count', 0)
            pct = getattr(ures, 'accepted_percentage', 0.0)
            self._card_uprsa.setText(f"{acc} / {unass}")
            self._uprsa_stats_lbl.setText(
                f"Detected Peaks: {det}   |   Confirmed (Step 4): {conf}   |   "
                f"Unassigned Evaluated: {unass}   |   "
                f"Accepted (PQI ≥ threshold): {acc} ({pct:.1f}%)   |   "
                f"Rejected: {rej}"
            )
            df_acc = getattr(ures, 'df_accepted', None)
            if df_acc is not None and not df_acc.empty:
                top_acc = df_acc.head(15)
                self._uprsa_table.setRowCount(len(top_acc))
                for i, (_, row) in enumerate(top_acc.iterrows()):
                    wl = row.get('Wavelength_nm', row.get('Wavelength', 0.0))
                    inten = row.get('Intensity', 0.0)
                    snr = row.get('Local_SNR', row.get('SNR', 0.0))
                    pqi = row.get('PQI', 0.0)
                    status = row.get('Classification', row.get('Status', 'ACCEPTED'))
                    self._uprsa_table.setItem(i, 0, QTableWidgetItem(f"{float(wl):.2f}"))
                    self._uprsa_table.setItem(i, 1, QTableWidgetItem(f"{float(inten):.3g}"))
                    self._uprsa_table.setItem(i, 2, QTableWidgetItem(f"{float(snr):.2f}"))
                    self._uprsa_table.setItem(i, 3, QTableWidgetItem(f"{float(pqi):.3f}"))
                    self._uprsa_table.setItem(i, 4, QTableWidgetItem(str(status)))
                self._update_table_toolbar(self._uprsa_table)
            else:
                self._uprsa_table.setRowCount(0)
                self._reset_table_toolbar(self._uprsa_table)
        else:
            self._card_uprsa.setText("—")
            self._uprsa_stats_lbl.setText(
                "No UPRSA recovery data available yet. Run UPRSA: Peak Recovery to inspect unassigned peaks."
            )
            self._uprsa_table.setRowCount(0)
            self._reset_table_toolbar(self._uprsa_table)
        self._uprsa_table.setSortingEnabled(True)

    # ── Executive: Step 6 Model Performance ───────────────────────────────

    def _refresh_step6(self):
        pres = getattr(self._s6, 'performance_results', None) if self._s6 else None

        # Funnel chart
        self._funnel_fig.clear()
        ax_f = self._funnel_fig.add_subplot(111)
        if pres and pres.get('pipeline_stages'):
            ps = pres['pipeline_stages']
            stage_counts = {
                "stage1_detected":      ps.get("stage1_detected", 0),
                "stage2_nist_matched":  ps.get("stage2_nist_matched", 0),
                "stage3_ranked":        ps.get("stage3_ranked", 0),
                "stage_uprsa_accepted": ps.get("stage_uprsa_accepted", 0),
                "stage4_validated":     ps.get("stage4_validated", 0),
                "stage5_confirmed":     ps.get("stage5_confirmed", 0),
            }
            ChartEngine.render_pipeline_funnel(ax_f, stage_counts)
            self._card_confirmed_lines.setText(str(ps.get("stage5_confirmed", 0)))
        else:
            ChartEngine._show_placeholder(ax_f, "No data — run Step 6 first")
            ChartEngine.apply_dark_style(self._funnel_fig, ax_f)
            self._card_confirmed_lines.setText("—")
        self._funnel_canvas.draw()

        # Performance metrics bar chart
        self._metrics_fig.clear()
        ax_m = self._metrics_fig.add_subplot(111)
        if pres and not pres.get("missing_steps"):
            ax_m2 = ax_m.twinx()
            metrics_dict = {
                "accuracy":        pres.get("accuracy"),
                "precision":       pres.get("precision"),
                "recall":          pres.get("recall"),
                "f1_score":        pres.get("f1_score"),
                "sbr_improvement": pres.get("sbr_improvement"),
            }
            ChartEngine.render_performance_metrics(ax_m, metrics_dict, ax_m2)

            acc = pres.get("accuracy")
            prec = pres.get("precision")
            rec = pres.get("recall")
            f1 = pres.get("f1_score")
            sbr = pres.get("sbr_improvement")
            ps = pres.get("pipeline_stages") or {}
            el_conf = ps.get("elements_confirmed", 0)
            el_rank = ps.get("elements_ranked", 0)

            self._card_f1.setText(f"{f1 * 100:.1f}%" if f1 is not None else "—")
            if sbr is not None:
                sbr_str = "∞" if sbr == float("inf") else f"{sbr:.2f}×"
            else:
                sbr_str = "—"
            self._card_sbr.setText(sbr_str)

            acc_s  = f"{acc * 100:.1f}%"  if acc  is not None else "N/A"
            prec_s = f"{prec * 100:.1f}%" if prec is not None else "N/A"
            rec_s  = f"{rec * 100:.1f}%"  if rec  is not None else "N/A"
            f1_s   = f"{f1 * 100:.1f}%"   if f1   is not None else "N/A"
            self._step6_stats_lbl.setText(
                f"Accuracy: {acc_s} ({el_conf}/{el_rank} elements confirmed)   |   "
                f"Precision: {prec_s}   |   Recall: {rec_s}   |   "
                f"F1-Score: {f1_s}   |   SBR Improvement: {sbr_str}"
            )
        else:
            ChartEngine._show_placeholder(ax_m, "No data — run Step 6 first")
            ChartEngine.apply_dark_style(self._metrics_fig, ax_m)
            self._card_f1.setText("—")
            self._card_sbr.setText("—")
            self._step6_stats_lbl.setText(
                "Run Step 6 (Model Performance) to populate classification metrics."
            )
        self._metrics_canvas.draw()

    # ── Executive: Final Sample Composition ───────────────────────────────

    def _refresh_composition(self):
        from PyQt6.QtGui import QColor
        pres = getattr(self._s6, 'performance_results', None) if self._s6 else None
        elem_rows = (pres or {}).get("element_rows") or []

        self._composition_table.setSortingEnabled(False)
        if elem_rows:
            self._composition_table.setRowCount(len(elem_rows))
            tier_colours = {
                "High":   "#3DDC97",
                "Medium": "#F4B942",
                "Low":    "#FF6B6B",
            }
            for i, row in enumerate(elem_rows):
                el = str(row.get("element", "—"))
                tier = str(row.get("confidence_tier", "—"))
                lines = str(row.get("matched_lines", 0))
                mvc = row.get("mean_vc")
                mvc_s = f"{float(mvc):.4f}" if mvc is not None else "—"
                delta = row.get("avg_delta")
                delta_s = f"{float(delta):.4f}" if delta is not None else "—"
                best = row.get("best_lines") or []
                best_s = ", ".join(f"{float(w):.2f}" for w in best[:5]) if best else "—"

                self._composition_table.setItem(i, 0, QTableWidgetItem(el))
                tier_item = QTableWidgetItem(tier)
                tier_item.setForeground(QColor(tier_colours.get(tier, get_chart_text2())))
                self._composition_table.setItem(i, 1, tier_item)
                self._composition_table.setItem(i, 2, QTableWidgetItem(lines))
                self._composition_table.setItem(i, 3, QTableWidgetItem(mvc_s))
                self._composition_table.setItem(i, 4, QTableWidgetItem(delta_s))
                self._composition_table.setItem(i, 5, QTableWidgetItem(best_s))
            self._update_table_toolbar(self._composition_table)
        else:
            # Fallback to Step 4 ranking if Step 6 hasn't run yet
            results4 = getattr(self._s4, 'analysis_results', None)
            rdf = results4.get('ranking') if isinstance(results4, dict) else None
            if rdf is not None and not rdf.empty:
                rdf_sorted = rdf.sort_values(by=['Wins', 'Total_Score'], ascending=[False, False])
                self._composition_table.setRowCount(len(rdf_sorted))
                for i, (_, r) in enumerate(rdf_sorted.iterrows()):
                    self._composition_table.setItem(i, 0, QTableWidgetItem(str(r.get('Element', '—'))))
                    self._composition_table.setItem(i, 1, QTableWidgetItem("Pending Step 6"))
                    self._composition_table.setItem(i, 2, QTableWidgetItem(str(int(r.get('Wins', 0)))))
                    self._composition_table.setItem(i, 3, QTableWidgetItem("—"))
                    self._composition_table.setItem(i, 4, QTableWidgetItem("—"))
                    self._composition_table.setItem(i, 5, QTableWidgetItem("—"))
                self._update_table_toolbar(self._composition_table)
            else:
                self._composition_table.setRowCount(0)
                self._reset_table_toolbar(self._composition_table)
        self._composition_table.setSortingEnabled(True)

    # ── Conclusions ───────────────────────────────────────────────────────

    # ── Exports ───────────────────────────────────────────────────────────

    def _pick_export_dir(self) -> Path | None:
        """Ask the user to choose an output folder. Returns None if cancelled."""
        from PyQt6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "Select Export Directory",
                                             str(Path.home()))
        return Path(d) if d else None

    def _on_export_png(self) -> None:
        """Save every summary chart as a separate PNG into a chosen directory."""
        from src.gui.gui_utils import show_error, show_info
        out_dir = self._pick_export_dir()
        if out_dir is None:
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        charts = [
            (self._funnel_fig,  f"summary_pipeline_funnel_{ts}.png"),
            (self._metrics_fig, f"summary_performance_metrics_{ts}.png"),
            (self._s1_fig,      f"summary_step1_corrected_{ts}.png"),
            (self._peak_fig,    f"summary_step2_peak_dist_{ts}.png"),
            (self._elem_fig,    f"summary_step3_elem_freq_{ts}.png"),
            (self._score_fig,   f"summary_step3_match_scores_{ts}.png"),
            (self._rank_fig,    f"summary_step4_ranking_{ts}.png"),
            (self._scatter_fig, f"summary_step4_scatter_{ts}.png"),
            (self._vc_fig,      f"summary_step5_vc_hist_{ts}.png"),
        ]
        saved, failed = [], []
        for fig, fname in charts:
            path = out_dir / fname
            try:
                fig.savefig(str(path), dpi=150, bbox_inches="tight",
                            facecolor=fig.get_facecolor())
                saved.append(fname)
            except Exception as exc:
                logger.warning("PNG export failed for %s: %s", fname, exc)
                failed.append(fname)

        if failed:
            show_error("Export Partial",
                       f"Saved {len(saved)} chart(s).\n"
                       f"Failed ({len(failed)}):\n" + "\n".join(failed))
        else:
            show_info("Export Successful",
                      f"{len(saved)} chart(s) saved to:\n{out_dir}")
        logger.info("Summary PNG export: %d saved, %d failed", len(saved), len(failed))

    def _on_export_csv(self) -> None:
        """Save every summary table as a separate CSV into a chosen directory."""
        from src.gui.gui_utils import show_error, show_info
        out_dir = self._pick_export_dir()
        if out_dir is None:
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")

        def _table_to_df(table: QTableWidget) -> pd.DataFrame:
            headers = [table.horizontalHeaderItem(c).text()
                       for c in range(table.columnCount())]
            rows = []
            for r in range(table.rowCount()):
                row = []
                for c in range(table.columnCount()):
                    item = table.item(r, c)
                    row.append(item.text() if item else "")
                rows.append(row)
            return pd.DataFrame(rows, columns=headers)

        exports = [
            (self._composition_table, f"summary_final_composition_{ts}.csv"),
            (self._uprsa_table,       f"summary_uprsa_recovered_{ts}.csv"),
            (self._peaks_table,       f"summary_step2_top_peaks_{ts}.csv"),
            (self._rank_table,        f"summary_step4_top_elements_{ts}.csv"),
            (self._vc_table,          f"summary_step5_vc_results_{ts}.csv"),
        ]

        # Also export full Step 4 ranking and Step 5 results if available
        results4 = getattr(self._s4, 'analysis_results', None)
        if results4:
            for key, fname in [
                ("ranking",      f"summary_step4_full_ranking_{ts}.csv"),
                ("winner_lines", f"summary_step4_winner_lines_{ts}.csv"),
                ("competition",  f"summary_step4_competition_{ts}.csv"),
            ]:
                df = results4.get(key)
                if df is not None and isinstance(df, pd.DataFrame) and not df.empty:
                    try:
                        df.to_csv(out_dir / fname, index=False, lineterminator='\n')
                    except Exception as exc:
                        logger.warning("CSV export failed for %s: %s", fname, exc)

        vresults = getattr(self._s5, 'validation_results', None)
        if vresults is not None and not vresults.empty:
            fname = f"summary_step5_full_validation_{ts}.csv"
            try:
                vresults.to_csv(out_dir / fname, index=False, lineterminator='\n')
            except Exception as exc:
                logger.warning("CSV export failed for %s: %s", fname, exc)

        saved, failed = [], []
        for table, fname in exports:
            if table.rowCount() == 0:
                continue
            path = out_dir / fname
            try:
                _table_to_df(table).to_csv(str(path), index=False, lineterminator='\n')
                saved.append(fname)
            except Exception as exc:
                logger.warning("CSV export failed for %s: %s", fname, exc)
                failed.append(fname)

        if not saved and not failed:
            show_info("Nothing to Export",
                      "No table data available yet — run the analysis steps first.")
            return

        if failed:
            show_error("Export Partial",
                       f"Saved {len(saved)} file(s).\n"
                       f"Failed ({len(failed)}):\n" + "\n".join(failed))
        else:
            show_info("Export Successful",
                      f"CSV files saved to:\n{out_dir}")
        logger.info("Summary CSV export: %d saved, %d failed", len(saved), len(failed))

    def _on_export_pdf(self) -> None:
        """Generate a multi-page PDF summary report."""
        from PyQt6.QtWidgets import QFileDialog
        from src.gui.gui_utils import show_error, show_info

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"SALIBS_Analysis_Summary_{ts}.pdf"
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Save Summary PDF",
            str(Path.home() / default_name),
            "PDF Files (*.pdf)"
        )
        if not filepath:
            return

        try:
            from matplotlib.backends.backend_pdf import PdfPages
            import matplotlib.pyplot as plt

            with PdfPages(filepath) as pdf:

                # ── Cover page ──────────────────────────────────────────
                cover_fig = plt.figure(figsize=(8.27, 11.69))
                cover_fig.patch.set_facecolor("#1A1D2B")
                ax_c = cover_fig.add_axes([0, 0, 1, 1])
                ax_c.set_facecolor("#1A1D2B")
                ax_c.axis("off")

                ax_c.text(0.5, 0.72, "SALIBS",
                          ha="center", va="center", fontsize=24,
                          fontweight="bold", color="#3FA9F5",
                          transform=ax_c.transAxes)
                ax_c.text(0.5, 0.64, "Analysis Summary Report",
                          ha="center", va="center", fontsize=16,
                          color="#AEB7C4", transform=ax_c.transAxes)
                ax_c.text(0.5, 0.56,
                          datetime.now().strftime("%B %d, %Y  •  %H:%M"),
                          ha="center", va="center", fontsize=11,
                          color="#6B7589", transform=ax_c.transAxes)

                # Key metrics block on cover
                peaks_n    = len(getattr(self._s2, 'detected_peaks', None) or [])
                matches    = getattr(self._s3, 'matches', None) or []
                identified = self._valid_identified_elements(matches)
                results4   = getattr(self._s4, 'analysis_results', None)
                primary    = (results4 or {}).get('primary_element', '—')
                vresults   = getattr(self._s5, 'validation_results', None)
                mean_vc_str = "—"
                if vresults is not None and not vresults.empty:
                    valid = vresults['Validation_Coefficient'].dropna()
                    if not valid.empty:
                        mean_vc_str = f"{valid.mean():.4f}"

                metrics = [
                    ("Detected Peaks",     str(peaks_n) if peaks_n else "—", "#3FA9F5"),
                    ("Identified Elements", str(len(identified)) if identified else "—", "#3DDC97"),
                    ("Primary Element",    primary, "#4CAF50"),
                    ("Mean VC",            mean_vc_str, "#F4B942"),
                ]
                for i, (label, value, colour) in enumerate(metrics):
                    x = 0.15 + i * 0.18
                    ax_c.text(x, 0.42, value, ha="center", va="center",
                              fontsize=20, fontweight="bold", color=colour,
                              transform=ax_c.transAxes)
                    ax_c.text(x, 0.37, label, ha="center", va="center",
                              fontsize=8, color="#AEB7C4",
                              transform=ax_c.transAxes)

                pdf.savefig(cover_fig, bbox_inches="tight")
                plt.close(cover_fig)

                # ── One page per chart ──────────────────────────────────
                chart_pages = [
                    (self._s1_fig,      "Step 1 — Corrected Spectrum"),
                    (self._peak_fig,    "Step 2 — Peak Intensity Distribution"),
                    (self._elem_fig,    "Step 3 — Element Frequency"),
                    (self._score_fig,   "Step 3 — Match Score Scatter"),
                    (self._rank_fig,    "Step 4 — Element Ranking"),
                    (self._scatter_fig, "Step 4 — Emission Line Scores"),
                    (self._vc_fig,      "Step 5 — Validation Coefficient Distribution"),
                ]
                for src_fig, page_title in chart_pages:
                    page_fig = plt.figure(figsize=(11, 7))
                    page_fig.patch.set_facecolor(src_fig.get_facecolor())
                    # Copy the rendered content by re-drawing via savefig to a buffer
                    import io
                    buf = io.BytesIO()
                    src_fig.savefig(buf, format="png", dpi=130,
                                    bbox_inches="tight",
                                    facecolor=src_fig.get_facecolor())
                    buf.seek(0)
                    img = plt.imread(buf)
                    ax_p = page_fig.add_subplot(111)
                    ax_p.imshow(img)
                    ax_p.axis("off")
                    ax_p.set_title(page_title, fontsize=12,
                                   color="#AEB7C4", pad=8)
                    page_fig.tight_layout()
                    pdf.savefig(page_fig, bbox_inches="tight")
                    plt.close(page_fig)

                # ── Conclusions page ────────────────────────────────────
                conc_fig = plt.figure(figsize=(8.27, 11.69))
                conc_fig.patch.set_facecolor("#1A1D2B")
                ax_conc = conc_fig.add_axes([0.1, 0.1, 0.8, 0.8])
                ax_conc.set_facecolor("#1A1D2B")
                ax_conc.axis("off")
                ax_conc.text(0.5, 0.95, "Conclusions",
                             ha="center", va="top", fontsize=16,
                             fontweight="bold", color="#3DDC97",
                             transform=ax_conc.transAxes)

                conc_parts = []
                if peaks_n:
                    conc_parts.append(f"  • {peaks_n} spectral peaks detected.")
                if identified:
                    conc_parts.append(
                        f"  • {len(identified)} element(s) identified: "
                        + ", ".join(sorted(str(e) for e in identified)) + ".")
                if primary and primary != "—":
                    conc_parts.append(
                        f"  • Primary element by competition analysis: {primary}.")
                if mean_vc_str != "—":
                    conc_parts.append(
                        f"  • Validation: mean VC = {mean_vc_str}.")
                if not conc_parts:
                    conc_parts = ["  No analysis data available."]

                ax_conc.text(0.05, 0.85, "\n\n".join(conc_parts),
                             ha="left", va="top", fontsize=11,
                             color="#AEB7C4", linespacing=1.6,
                             transform=ax_conc.transAxes,
                             wrap=True)
                pdf.savefig(conc_fig, bbox_inches="tight")
                plt.close(conc_fig)

                # PDF metadata
                info = pdf.infodict()
                info['Title']   = "SALIBS Analysis Summary"
                info['Subject'] = "SALIBS Spectral Analysis Report"
                info['Creator'] = "SALIBS"

            show_info("Export Successful", f"PDF report saved to:\n{filepath}")
            logger.info("Summary PDF export complete: %s", filepath)

        except Exception as exc:
            logger.exception("PDF export failed")
            show_error("Export Failed", f"Failed to generate PDF:\n{exc}")

    def _refresh_conclusions(self):
        parts = []
        peaks = getattr(self._s2, 'detected_peaks', None)
        if peaks:
            parts.append(f"• <b>{len(peaks)}</b> spectral peaks detected.")
        matches = getattr(self._s3, 'matches', None)
        if matches:
            identified = self._valid_identified_elements(matches)
            if identified:
                parts.append(
                    f"• <b>{len(identified)}</b> element(s) identified: "
                    + ", ".join(sorted(str(e) for e in identified)) + "."
                )
        results4 = getattr(self._s4, 'analysis_results', None)
        if results4:
            primary = results4.get('primary_element', '')
            if primary:
                parts.append(f"• Primary element by competition: <b>{primary}</b>.")
        vresults = getattr(self._s5, 'validation_results', None)
        if vresults is not None and not vresults.empty:
            valid = vresults['Validation_Coefficient'].dropna()
            if not valid.empty:
                mean_vc = valid.mean()
                _, colour, _ = ChartEngine.classify_vc(mean_vc)
                parts.append(
                    f"• Validation: mean VC = "
                    f"<span style='color:{colour};font-weight:700'>{mean_vc:.4f}</span> "
                    f"over {len(valid)} wavelengths."
                )

        ures = getattr(self._uprsa, 'uprsa_result', None) if self._uprsa else None
        if ures is not None:
            parts.append(
                f"• UPRSA Peak Recovery: <b>{ures.accepted_count}</b> / {ures.unassigned_count} "
                f"unassigned peaks accepted ({ures.accepted_percentage:.1f}%)."
            )

        pres = getattr(self._s6, 'performance_results', None) if self._s6 else None
        if pres and not pres.get("missing_steps"):
            ps = pres.get("pipeline_stages") or {}
            acc = pres.get("accuracy")
            f1 = pres.get("f1_score")
            sbr = pres.get("sbr_improvement")
            acc_s = f"{acc * 100:.1f}%" if acc is not None else "N/A"
            f1_s = f"{f1 * 100:.1f}%" if f1 is not None else "N/A"
            sbr_s = "∞" if sbr == float("inf") else (f"{sbr:.2f}×" if sbr is not None else "N/A")
            parts.append(
                f"• Model Performance (Step 6): <b>{ps.get('stage5_confirmed', 0)}</b> confirmed lines "
                f"(VC ≥ 0.70), <b>{ps.get('elements_confirmed', 0)}/{ps.get('elements_ranked', 0)}</b> "
                f"elements confirmed — Accuracy: <b>{acc_s}</b>, F1: <b>{f1_s}</b>, SBR: <b>{sbr_s}</b>."
            )

        if parts:
            self._conclusions_lbl.setText("<br/>".join(parts))
        else:
            self._conclusions_lbl.setText(
                "Run the analysis steps, then navigate back to this tab "
                "to see an automated executive summary of key findings."
            )
        self._conclusions_lbl.setTextFormat(Qt.TextFormat.RichText)
