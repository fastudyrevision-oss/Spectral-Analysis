# -*- coding: utf-8 -*-
"""
ChartEngine — SALIBS
src/gui/charts.py

Stateless chart rendering functions for Step 4 (Elemental Preferences),
Step 5 (Validation), and Step 3 (Element Identification).
All methods operate on existing matplotlib Figure/Axes objects passed from
the owning widget.
"""

from __future__ import annotations

import logging
import math
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap, Normalize, TwoSlopeNorm

from src.gui.theme import (
    C_ACCENT, C_ACCENT2, C_BG_CARD, C_BG_DEEP,
    C_BORDER, C_ERROR, C_SUCCESS, C_TEXT, C_TEXT2, C_WARN,
    C_BG_RAISED, C_BG_BASE, C_BORDER_SUBTLE,
    get_chart_bg, get_chart_axes_bg, get_chart_text, get_chart_text2, get_chart_border,
    is_dark,
    L_SUCCESS, L_ACCENT, L_WARN, L_ERROR, L_BG_RAISED, L_TEXT2,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

ACCENT_CYCLE: list[str] = [C_ACCENT, C_ACCENT2, C_SUCCESS, C_WARN]
TIER_BINS:    list[float] = [0.0, 0.50, 0.70, 0.90, 1.0]
TIER_COLOURS: list[str]  = [C_ERROR, C_WARN, C_ACCENT, C_SUCCESS]   # Weak→Excellent
TIER_LABELS:  list[str]  = ["Weak\n(VC<0.50)", "Moderate\n(0.50–0.69)",
                             "Good\n(0.70–0.89)", "Excellent\n(VC≥0.90)"]

# Constants for render_performance_metrics (Fig 14 style)
METRIC_LABELS_PERC: list[str] = ["Accuracy", "Precision", "Recall", "F1-Score"]
METRIC_KEYS_PERC:   list[str] = ["accuracy", "precision", "recall", "f1_score"]

# Pipeline funnel stage constants (Requirement 6 / Figure 11)
STAGE_LABELS: list[str] = [
    "① Detected Peaks",
    "② NIST Matched",
    "③ Element Ranked",
    "④ UPRSA Accepted",
    "⑤ Validated (VC≥0.50)",
    "⑥ Confirmed (VC≥0.70)",
]
STAGE_KEYS: list[str] = [
    "stage1_detected",
    "stage2_nist_matched",
    "stage3_ranked",
    "stage_uprsa_accepted",
    "stage4_validated",
    "stage5_confirmed",
]

_DISTINCT_PALETTE = [
    "#3FA9F5",  # sky blue
    "#3DDC97",  # emerald teal
    "#F4B942",  # amber gold
    "#E85D75",  # coral red
    "#A78BFA",  # soft violet
    "#FB923C",  # tangerine
    "#22D3EE",  # cyan
    "#F472B6",  # pink
    "#A3E635",  # lime green
    "#FACC15",  # yellow
    "#818CF8",  # indigo
    "#2DD4BF",  # turquoise
    "#FB7185",  # rose
    "#34D399",  # mint
    "#60A5FA",  # cornflower
    "#C084FC",  # purple
    "#FBBF24",  # marigold
    "#4ADE80",  # green
    "#38BDF8",  # azure
    "#E879F9",  # magenta
    "#FCA5A5",  # salmon
    "#6EE7B7",  # seafoam
    "#93C5FD",  # periwinkle
    "#FDBA74",  # peach
]


def _generate_distinct_colours(n: int) -> list[str]:
    """Return *n* visually distinct hex colours without repeating."""
    import colorsys

    if n <= 0:
        return []
    if n <= len(_DISTINCT_PALETTE):
        return list(_DISTINCT_PALETTE[:n])

    colours = list(_DISTINCT_PALETTE)
    used = {c.upper() for c in colours}
    idx = 0
    while len(colours) < n:
        hue = ((idx * 0.618033988749895) + 0.07) % 1.0
        sat = 0.72 if (idx % 2 == 0) else 0.58
        val = 0.92 if (idx % 3 != 0) else 0.80
        r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
        hex_c = f"#{int(r * 255):02X}{int(g * 255):02X}{int(b * 255):02X}"
        if hex_c not in used:
            used.add(hex_c)
            colours.append(hex_c)
        idx += 1
    return colours


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _element_colours(elements: list[str]) -> dict[str, str]:
    """Return a {element: hex_colour} dict with a unique colour per element."""
    colours = _generate_distinct_colours(len(elements))
    return dict(zip(elements, colours))


def _compute_legend_layout(n_items: int) -> tuple[int, float]:
    """Return (ncols, fontsize) optimized for n_items so the legend never overflows."""
    if n_items <= 6:
        return 1, 9.5
    elif n_items <= 12:
        return 2, 9.0
    elif n_items <= 24:
        return 3, 8.5
    elif n_items <= 36:
        return 4, 8.0
    elif n_items <= 48:
        return 5, 7.5
    else:
        return min(6, max(1, (n_items + 7) // 8)), 7.0


def _style_legend(ax: Axes, fontsize: int | float | None = None) -> None:
    """Make legend text visible on the current theme background."""
    leg = ax.get_legend()
    if leg is None:
        return
    leg.get_frame().set_facecolor(get_chart_axes_bg())
    leg.get_frame().set_edgecolor(get_chart_border())
    leg.get_frame().set_alpha(0.9)
    for text in leg.get_texts():
        text.set_color(get_chart_text2())
        if fontsize is not None:
            text.set_fontsize(fontsize)


def _finish(fig: Figure, ax: Axes) -> None:
    """Apply dark style and tighten layout."""
    ChartEngine.apply_dark_style(fig, ax)
    try:
        fig.tight_layout(pad=1.2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# ChartEngine
# ---------------------------------------------------------------------------

class ChartEngine:
    """Stateless chart rendering — all methods are @staticmethod."""

    # ------------------------------------------------------------------
    # Style helpers
    # ------------------------------------------------------------------

    @staticmethod
    def apply_dark_style(fig: Figure, ax: Axes) -> None:
        """Apply the current theme style to figure and axes."""
        fig.patch.set_facecolor(get_chart_bg())
        ax.set_facecolor(get_chart_axes_bg())
        ax.tick_params(colors=get_chart_text2(), which="both", labelsize=10)  # was 8
        ax.xaxis.label.set_color(get_chart_text2())
        ax.yaxis.label.set_color(get_chart_text2())
        ax.xaxis.label.set_size(11)   # was default (~10)
        ax.yaxis.label.set_size(11)   # was default (~10)
        ax.title.set_color(get_chart_text())
        ax.title.set_size(12)         # was default (~10)
        for spine in ax.spines.values():
            spine.set_edgecolor(get_chart_border())
            spine.set_linewidth(0.8)
        ax.grid(True, color=get_chart_border(), alpha=0.6, linewidth=0.5,
                linestyle="--")

    # ------------------------------------------------------------------
    # Colour utilities
    # ------------------------------------------------------------------

    @staticmethod
    def get_bar_colours(n: int) -> list[str]:
        """Return *n* distinct colours for bars without repeating."""
        return _generate_distinct_colours(n)

    @staticmethod
    def classify_vc(vc) -> tuple[str, str, str]:
        """Return (tier_label, bg_hex, fg_hex) for a VC value.

        Tiers:
          Excellent : VC >= 0.90
          Good      : 0.70 <= VC < 0.90
          Moderate  : 0.50 <= VC < 0.70
          Weak      : VC  <  0.50
          Failed    : NaN / None

        Colors are theme-aware: dark theme uses vivid saturated backgrounds
        with white text; light theme uses pastel tinted backgrounds with dark,
        readable foreground text so the label is never lost against a white cell.
        """
        if is_dark():
            # Dark theme — vivid badge-style cells, white text always legible
            _tiers = [
                ("Excellent", C_SUCCESS, "#FFFFFF"),
                ("Good",      C_ACCENT,  "#FFFFFF"),
                ("Moderate",  C_WARN,    "#FFFFFF"),
                ("Weak",      C_ERROR,   "#FFFFFF"),
                ("Failed",    C_BG_CARD, C_TEXT2),
            ]
        else:
            # Light theme — pastel backgrounds, dark themed text for contrast
            _tiers = [
                ("Excellent", "#C6F4DE", "#0D6B3A"),  # green tint / dark green text
                ("Good",      "#C9E4FA", "#0D4F8A"),  # blue tint  / dark blue text
                ("Moderate",  "#FDF0C2", "#7A4F00"),  # amber tint / dark amber text
                ("Weak",      "#FAD4DA", "#8B001A"),  # red tint   / dark red text
                ("Failed",    L_BG_RAISED, L_TEXT2),
            ]

        if vc is None:
            return _tiers[4]  # Failed
        try:
            if math.isnan(float(vc)):
                return _tiers[4]  # Failed
        except (TypeError, ValueError):
            return _tiers[4]  # Failed

        v = float(vc)
        if v >= 0.90:  return _tiers[0]  # Excellent
        if v >= 0.70:  return _tiers[1]  # Good
        if v >= 0.50:  return _tiers[2]  # Moderate
        return              _tiers[3]    # Weak

    # ------------------------------------------------------------------
    # Step 4 charts
    # ------------------------------------------------------------------

    @staticmethod
    def render_ranking_chart(ax: Axes, ranking_df: pd.DataFrame) -> None:
        """Horizontal bar chart of element win counts (Step 4)."""
        ax.clear()
        fig = ax.get_figure()
        try:
            if ranking_df is None or ranking_df.empty:
                ChartEngine._show_placeholder(ax, "No data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            # Sort descending so dominant element is at top of the chart.
            df = ranking_df.sort_values(
                by=["Wins", "Total_Score"], ascending=[False, False]
            ).reset_index(drop=True)

            # Cap at top 15 for readability
            if len(df) > 15:
                df = df.head(15)

            # barh draws bottom-to-top so we reverse the df so that the
            # #1 element ends up at the top visually.
            df_plot   = df.iloc[::-1].reset_index(drop=True)
            elements  = df_plot["Element"].tolist()
            wins      = df_plot["Wins"].tolist()

            n = len(df_plot)
            distinct = _generate_distinct_colours(n)
            colours = [distinct[n - 1 - i] for i in range(n)]

            bars  = ax.barh(elements, wins, color=colours, edgecolor="none",
                            height=0.65)
            x_max = max(wins) if wins else 1
            for bar, val, colour in zip(bars, wins, colours):
                ax.text(
                    bar.get_width() + x_max * 0.02,
                    bar.get_y() + bar.get_height() / 2.0,
                    str(int(val)),
                    va="center", ha="left", color=get_chart_text(), fontsize=10,  # was 8
                    fontweight="bold",
                )

            ax.set_xlabel("Wins", color=get_chart_text())
            ax.set_title("Element Ranking by Wins", color=get_chart_text())
            ax.set_xlim(0, x_max * 1.18)
            # Scale Y-tick font by number of elements to prevent overlap
            tick_fs = max(8, min(11, 150 // max(len(df_plot), 1)))  # was max(6, min(9,...))
            ax.tick_params(axis="y", labelsize=tick_fs)
            _finish(fig, ax)

        except Exception:
            logger.exception("render_ranking_chart failed")
            ax.clear()
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    @staticmethod
    def render_score_scatter(ax: Axes, winner_lines_df: pd.DataFrame) -> None:
        """Wavelength vs. competition score scatter, coloured by element (Step 4).

        Confidence_Score here is the raw Max_Score from peak competition
        (Aki × relative_intensity / Δλ), spanning many orders of magnitude.
        Log scale is used on the Y-axis.  Marker size encodes Num_Competitors.
        """
        ax.clear()
        fig = ax.get_figure()
        try:
            if winner_lines_df is None or winner_lines_df.empty:
                ChartEngine._show_placeholder(ax, "No data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            elements = [
                str(e).strip()
                for e in winner_lines_df["Winning_Element"].dropna().unique().tolist()
                if str(e).strip() and str(e).strip().lower() not in ("nan", "none", "—")
            ]
            colour_map = _element_colours(elements)
            hover_points = []

            has_comp = "Num_Competitors" in winner_lines_df.columns

            for elem in elements:
                subset = winner_lines_df[winner_lines_df["Winning_Element"] == elem]

                # Only plot rows with positive scores (log scale requires > 0)
                valid = subset[subset["Confidence_Score"] > 0]
                if valid.empty:
                    continue

                if has_comp:
                    raw   = valid["Num_Competitors"].fillna(1).clip(lower=1)
                    sizes = (raw / raw.max() * 100 + 20).values
                else:
                    sizes = 40

                col = colour_map[elem]
                wls = valid["Observed_Wavelength"].tolist()
                scores = valid["Confidence_Score"].tolist()
                ax.scatter(
                    wls,
                    scores,
                    label=elem,
                    color=col,
                    s=sizes,
                    alpha=0.78,
                    edgecolors="none",
                    zorder=3,
                )
                for wl_v, sc_v in zip(wls, scores):
                    hover_points.append((float(wl_v), float(sc_v), str(elem), col))

            ax._scatter_hover_points = hover_points

            # Log scale for the wide score range
            try:
                ax.set_yscale("log")
            except Exception:
                pass

            ax.set_xlabel("Wavelength (nm)", color=get_chart_text(), fontsize=11)   # was 9
            ax.set_ylabel("Score (log)", color=get_chart_text(), fontsize=11)        # was 9
            ax.set_title("Emission Line Scores by Element", color=get_chart_text(),
                         fontsize=12, fontweight="bold", pad=6)            # was 10

            n_elem = len(elements)
            ncols, leg_fs = _compute_legend_layout(n_elem)
            leg = ax.legend(
                loc="upper right",
                fontsize=leg_fs,
                framealpha=0.6,
                ncol=ncols,
                handlelength=1.0,
                handletextpad=0.4,
                columnspacing=0.8,
                borderpad=0.35,
                labelspacing=0.25,
            )
            if leg and hasattr(leg, "set_draggable"):
                try:
                    leg.set_draggable(True)
                except Exception:
                    pass
            _style_legend(ax, fontsize=leg_fs)
            _finish(fig, ax)

        except Exception:
            logger.exception("render_score_scatter failed")
            ax.clear()
            ax._scatter_hover_points = []
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    # ------------------------------------------------------------------
    # Step 5 chart
    # ------------------------------------------------------------------

    @staticmethod
    def render_vc_histogram(ax: Axes, validation_results_df: pd.DataFrame) -> None:
        """VC quality histogram with tier annotations and per-bar wavelength lists (Step 5)."""
        ax.clear()
        fig = ax.get_figure()
        try:
            if validation_results_df is None or validation_results_df.empty:
                ChartEngine._show_placeholder(ax, "No data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            vc_values = validation_results_df["Validation_Coefficient"].dropna().values
            if len(vc_values) == 0:
                ChartEngine._show_placeholder(ax, "No data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            # Build a mapping: tier index → list of wavelengths in that tier
            has_wl = "Wavelength_nm" in validation_results_df.columns
            tier_wavelengths: list[list[float]] = [[] for _ in range(len(TIER_BINS) - 1)]

            if has_wl:
                for _, row in validation_results_df.iterrows():
                    vc = row["Validation_Coefficient"]
                    wl = row["Wavelength_nm"]
                    if pd.isna(vc):
                        continue
                    v = float(vc)
                    for i in range(len(TIER_BINS) - 1):
                        lo, hi = TIER_BINS[i], TIER_BINS[i + 1]
                        if i == len(TIER_BINS) - 2:
                            if lo <= v <= hi:
                                tier_wavelengths[i].append(float(wl))
                                break
                        else:
                            if lo <= v < hi:
                                tier_wavelengths[i].append(float(wl))
                                break

            # Draw bars
            bars_drawn = []
            counts = []
            hover_bars = []
            for i in range(len(TIER_BINS) - 1):
                lo, hi = TIER_BINS[i], TIER_BINS[i + 1]
                if i == len(TIER_BINS) - 2:
                    count = int(((vc_values >= lo) & (vc_values <= hi)).sum())
                else:
                    count = int(((vc_values >= lo) & (vc_values < hi)).sum())
                counts.append(count)
                mid   = (lo + hi) / 2.0
                width = (hi - lo) * 0.82
                bar = ax.bar(mid, count, width=width,
                             color=TIER_COLOURS[i],
                             label=TIER_LABELS[i],
                             edgecolor=C_BORDER_SUBTLE,
                             linewidth=0.6,
                             align="center")
                bars_drawn.append((bar, count, i, mid, width))

            y_max = max(counts) if counts else 1

            # Annotate each bar: tier label on top, then wavelengths inside
            for bar_container, count, tier_idx, mid, width in bars_drawn:
                if count == 0:
                    continue

                # Count label above bar
                ax.text(mid, count + y_max * 0.02,
                        str(count),
                        ha="center", va="bottom",
                        color=get_chart_text(), fontsize=11, fontweight="bold")  # was 9

                # Wavelength list inside bar (up to 8 to avoid overflow)
                wls = tier_wavelengths[tier_idx]
                if wls:
                    wls_sorted = sorted(wls)
                    max_show = 8
                    wl_lines = [f"{w:.1f}" for w in wls_sorted[:max_show]]
                    hidden_wls = wls_sorted[max_show:]
                    if hidden_wls:
                        wl_lines.append(f"+{len(hidden_wls)} more")
                    wl_text = "\n".join(wl_lines)
                    # Place text in the middle of the bar
                    text_y = count / 2.0
                    ax.text(mid, text_y,
                            wl_text,
                            ha="center", va="center",
                            color="#FFFFFF", fontsize=10,   # was 8.5
                            fontweight="bold",
                            alpha=0.95,
                            linespacing=1.4)

                    hover_bars.append({
                        "x0": mid - width / 2.0,
                        "x1": mid + width / 2.0,
                        "y0": 0.0,
                        "y1": float(count),
                        "tier_label": TIER_LABELS[tier_idx].replace("\n", " "),
                        "tier_color": TIER_COLOURS[tier_idx],
                        "count": count,
                        "all_wls": wls_sorted,
                        "hidden_wls": hidden_wls,
                    })

            ax._vc_hover_bars = hover_bars

            ax.set_title("Validation Coefficient Distribution", color=get_chart_text(),
                         fontsize=12, fontweight="bold")               # was 10
            ax.set_xlabel("Validation Coefficient (VC)", color=get_chart_text())
            ax.set_ylabel("Number of Lines", color=get_chart_text())
            ax.set_xticks(TIER_BINS)
            ax.set_xticklabels([f"{b:.2f}" for b in TIER_BINS], fontsize=10)  # was 8
            ax.set_xlim(-0.04, 1.06)
            ax.set_ylim(0, y_max * 1.25)

            import matplotlib.ticker as ticker
            ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))

            ax.legend(loc="upper left", fontsize=10, framealpha=0.7,   # was 7.5
                      handlelength=1.2)
            _style_legend(ax)
            _finish(fig, ax)

        except Exception:
            logger.exception("render_vc_histogram failed")
            ax.clear()
            ax._vc_hover_bars = []
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    # ------------------------------------------------------------------
    # Step 6 charts
    # ------------------------------------------------------------------

    @staticmethod
    def render_element_ranking_fig7(ax: Axes, ranking_df: pd.DataFrame | None) -> None:
        """Horizontal bar chart of elemental preference ranking (Figure 7 style).

        Bars are colour-coded by confidence tier:
          C_SUCCESS (green)  — matched_lines >= 10  (High)
          C_WARN    (orange) — 3 <= matched_lines <= 9  (Medium)
          C_ERROR   (red)    — matched_lines < 3  (Low)

        Requirements 5.1 – 5.7
        """
        ax.clear()
        fig = ax.get_figure()
        try:
            if ranking_df is None or ranking_df.empty:
                ChartEngine._show_placeholder(ax, "No ranking data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            # Sort descending by Wins so the dominant element is at top
            df = ranking_df.sort_values(by="Wins", ascending=False).reset_index(drop=True)

            # barh draws bottom-to-top, so reverse the df so the top entry
            # appears at the top visually.
            df_plot = df.iloc[::-1].reset_index(drop=True)
            elements = df_plot["Element"].tolist()
            wins = df_plot["Wins"].tolist()

            # Assign tier colours
            def _tier_colour(w: int) -> str:
                if w >= 10:
                    return C_SUCCESS
                if w >= 3:
                    return C_WARN
                return C_ERROR

            colours = [_tier_colour(w) for w in wins]

            bars = ax.barh(elements, wins, color=colours, edgecolor="none", height=0.65)
            x_max = max(wins) if wins else 1

            # Numeric count labels at the right end of each bar
            for bar, val in zip(bars, wins):
                ax.text(
                    bar.get_width() + x_max * 0.02,
                    bar.get_y() + bar.get_height() / 2.0,
                    str(int(val)),
                    va="center", ha="left", color=get_chart_text(), fontsize=10,  # was 8
                    fontweight="bold",
                )

            ax.set_xlim(0, x_max * 1.18)
            ax.set_xlabel("Matched Lines (Wins)", color=get_chart_text())
            ax.set_title("Elemental Preference Ranking", color=get_chart_text())

            # Scale Y-tick font by number of elements to prevent overlap
            tick_fs = max(8, min(11, 150 // max(len(df_plot), 1)))  # was max(6, min(9,...))
            ax.tick_params(axis="y", labelsize=tick_fs)

            # Legend with three confidence-tier entries
            import matplotlib.patches as mpatches
            legend_handles = [
                mpatches.Patch(color=C_SUCCESS, label="High (≥10)"),
                mpatches.Patch(color=C_WARN,    label="Medium (3–9)"),
                mpatches.Patch(color=C_ERROR,   label="Low (<3)"),
            ]
            ax.legend(handles=legend_handles, loc="lower right", fontsize=10)  # was 8
            _style_legend(ax)

            _finish(fig, ax)

        except Exception:
            logger.exception("render_element_ranking_fig7 failed")
            ax.clear()
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    # ------------------------------------------------------------------
    # Step 3 charts
    # ------------------------------------------------------------------

    @staticmethod
    def render_element_frequency_chart(ax: Axes, matches) -> None:
        """Horizontal bar chart of peak-match count per element (Step 3)."""
        ax.clear()
        fig = ax.get_figure()
        try:
            identified = [
                m for m in (matches or [])
                if getattr(m, "element", None) not in (None, "", "—")
                and not (isinstance(m.element, float) and math.isnan(m.element))
                and str(m.element).strip().lower() not in ("nan", "none", "")
            ]
            if not identified:
                ChartEngine._show_placeholder(ax, "No elements identified")
                ChartEngine.apply_dark_style(fig, ax)
                return

            counts = Counter(m.element for m in identified)
            # Sort ascending so largest count ends at top (barh is bottom-to-top)
            sorted_items = sorted(counts.items(), key=lambda x: x[1])
            elements = [k for k, _ in sorted_items]
            values   = [v for _, v in sorted_items]
            colours  = ChartEngine.get_bar_colours(len(elements))

            bars  = ax.barh(elements, values, color=colours, edgecolor="none")
            x_max = max(values) if values else 1
            n_elem = len(elements)
            val_fs = max(7, min(10, 140 // max(n_elem, 1)))
            tick_fs = max(7, min(10, 150 // max(n_elem, 1)))

            for bar, val in zip(bars, values):
                ax.text(
                    bar.get_width() + x_max * 0.02,
                    bar.get_y() + bar.get_height() / 2.0,
                    str(int(val)),
                    va="center", ha="left", color=get_chart_text(), fontsize=val_fs,
                )
            ax.tick_params(axis="y", labelsize=tick_fs)
            ax.set_xlim(0, x_max * 1.18)
            ax.set_xlabel("Matched Peaks", color=get_chart_text())
            ax.set_title("Element Identification Frequency", color=get_chart_text())
            _finish(fig, ax)

        except Exception:
            logger.exception("render_element_frequency_chart failed")
            ax.clear()
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    @staticmethod
    def render_match_score_scatter(ax: Axes, matches) -> None:
        """Scatter of observed wavelength vs. match score, by element (Step 3)."""
        ax.clear()
        fig = ax.get_figure()
        try:
            identified = [
                m for m in (matches or [])
                if getattr(m, "element", None) not in (None, "", "—")
                and not (isinstance(m.element, float) and math.isnan(m.element))
                and str(m.element).strip().lower() not in ("nan", "none", "")
                and getattr(m, "score", 0)
            ]
            if not identified:
                ChartEngine._show_placeholder(ax, "No data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            by_elem: dict = defaultdict(list)
            for m in identified:
                by_elem[str(m.element).strip()].append(m)

            colour_map = _element_colours(sorted(by_elem))
            hover_points = []

            for elem, pts in sorted(by_elem.items()):
                wls    = [m.observed_wl for m in pts]
                scores = [m.score for m in pts]
                col    = colour_map[elem]
                ax.scatter(wls, scores, label=elem,
                           color=col,
                           s=35, alpha=0.85, edgecolors="none")
                for wl_v, sc_v in zip(wls, scores):
                    hover_points.append((float(wl_v), float(sc_v), str(elem), col))

            ax._scatter_hover_points = hover_points

            ax.set_xlabel("Wavelength (nm)", color=get_chart_text())
            ax.set_ylabel("Match Score", color=get_chart_text())
            ax.set_title("Match Score vs. Wavelength", color=get_chart_text())

            n_elem = len(by_elem)
            ncols, leg_fs = _compute_legend_layout(n_elem)
            leg = ax.legend(
                loc="upper right",
                ncol=ncols,
                fontsize=leg_fs,
                framealpha=0.6,
                handlelength=1.0,
                handletextpad=0.4,
                columnspacing=0.8,
                borderpad=0.35,
                labelspacing=0.25,
            )
            if leg and hasattr(leg, "set_draggable"):
                try:
                    leg.set_draggable(True)
                except Exception:
                    pass
            _style_legend(ax, fontsize=leg_fs)
            _finish(fig, ax)

        except Exception:
            logger.exception("render_match_score_scatter failed")
            ax.clear()
            ax._scatter_hover_points = []
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    # ------------------------------------------------------------------
    # Step 6 charts
    # ------------------------------------------------------------------

    @staticmethod
    def render_correlation_heatmap(
        ax: Axes,
        heatmap_matrix,
        peak_labels: list,
        element_labels: list,
        filter_mode: str = "all",
    ) -> dict:
        """Correlation heatmap: peaks × elements with adaptive colormap (Step 6 / Figure 12).

        Parameters
        ----------
        ax : Axes
            Matplotlib Axes to render on.
        heatmap_matrix : np.ndarray
            Matrix of validation coefficients (peaks × elements).
        peak_labels : list[str]
            Labels for rows (peaks).
        element_labels : list[str]
            Labels for columns (elements).
        filter_mode : str
            "all" (default): full matrix.
            "ambiguous" / "ambiguous_only": only show ambiguous peaks (competing elements).
            "matched" / "matched_only": only show peaks with at least one matched element.
        """
        fig = ax.get_figure()
        default_meta = {"n_total": 0, "n_ambiguous": 0, "n_matched": 0, "filter_mode": filter_mode}
        try:
            # Relax guard: require at least 2 rows AND 2 columns with real data
            if (heatmap_matrix is None
                    or not hasattr(heatmap_matrix, "shape")
                    or heatmap_matrix.shape[0] < 2
                    or heatmap_matrix.shape[1] < 2
                    or heatmap_matrix.size == 0):
                ChartEngine._show_placeholder(ax, "Insufficient heatmap data")
                ChartEngine.apply_dark_style(fig, ax)
                return default_meta

            n_orig_rows, n_orig_cols = heatmap_matrix.shape

            # Analyze original rows for ambiguity and non-zero matches
            is_amb = np.zeros(n_orig_rows, dtype=bool)
            is_matched = np.zeros(n_orig_rows, dtype=bool)
            for i in range(n_orig_rows):
                lbl = peak_labels[i] if i < len(peak_labels) else ""
                row_vals = heatmap_matrix[i]
                fin_vals = row_vals[np.isfinite(row_vals)]
                non_zeros = np.sum(np.abs(fin_vals) > 0.005)
                if "[AMB]" in lbl or non_zeros > 1:
                    is_amb[i] = True
                if non_zeros > 0:
                    is_matched[i] = True

            n_amb = int(np.sum(is_amb))
            n_match = int(np.sum(is_matched))
            meta = {
                "n_total": n_orig_rows,
                "n_ambiguous": n_amb,
                "n_matched": n_match,
                "filter_mode": filter_mode,
            }

            mat = np.copy(heatmap_matrix)
            p_labels = list(peak_labels)
            e_labels = list(element_labels)

            # Apply user filtering if requested
            if filter_mode in ("ambiguous", "ambiguous_only"):
                if n_amb > 0:
                    sel_rows = np.where(is_amb)[0]
                    mat = mat[sel_rows, :]
                    p_labels = [p_labels[i] for i in sel_rows]
                    # Prune element columns with zero correlations in ambiguous subset
                    col_has_val = np.array([np.any(np.abs(mat[:, j]) > 0.005) for j in range(mat.shape[1])])
                    if np.sum(col_has_val) >= 1:
                        sel_cols = np.where(col_has_val)[0]
                        mat = mat[:, sel_cols]
                        e_labels = [e_labels[j] for j in sel_cols]
                    title_text = f"Conflicting Peaks vs Elements ({n_amb} Conflicts)"
                else:
                    ChartEngine._show_placeholder(
                        ax, "No conflicting peaks found\nAll matched peaks are uniquely attributed"
                    )
                    ChartEngine.apply_dark_style(fig, ax)
                    return meta

            elif filter_mode in ("matched", "matched_only"):
                if n_match > 0:
                    sel_rows = np.where(is_matched)[0]
                    mat = mat[sel_rows, :]
                    p_labels = [p_labels[i] for i in sel_rows]
                    col_has_val = np.array([np.any(np.abs(mat[:, j]) > 0.005) for j in range(mat.shape[1])])
                    if np.sum(col_has_val) >= 1:
                        sel_cols = np.where(col_has_val)[0]
                        mat = mat[:, sel_cols]
                        e_labels = [e_labels[j] for j in sel_cols]
                    title_text = f"Active Validated Peaks vs Elements ({n_match} Lines)"
                else:
                    ChartEngine._show_placeholder(ax, "No active validated peaks (|VC| > 0.005)")
                    ChartEngine.apply_dark_style(fig, ax)
                    return meta
            else:
                title_text = f"Peak–Element Validation Matrix ({n_orig_rows} Lines × {n_orig_cols} Species)"

            n_rows, n_cols = mat.shape
            v_finite = mat[np.isfinite(mat)]
            v_min = float(v_finite.min()) if len(v_finite) > 0 else 0.0
            v_max = float(v_finite.max()) if len(v_finite) > 0 else 1.0

            bg_hex = get_chart_axes_bg()
            dark_mode = is_dark()

            # Build theme-adaptive colormap: 0.0 is mapped to neutral background
            # rather than a misleading bright yellow
            if v_min < -0.01:
                norm_vmin = min(v_min, -0.4)
                norm_vmax = max(v_max, 1.0)
                div_colors = [
                    (0.0, C_ERROR),
                    (0.48, "#2D1F24" if dark_mode else "#FCE8E6"),
                    (0.5, bg_hex),
                    (0.52, "#1E2620" if dark_mode else "#E6F4EA"),
                    (0.72, C_WARN),
                    (1.0, C_SUCCESS),
                ]
                cmap = LinearSegmentedColormap.from_list("vc_corr_div", div_colors)
                norm = TwoSlopeNorm(vcenter=0.0, vmin=norm_vmin, vmax=norm_vmax)
            else:
                norm_vmax = max(v_max, 1.0)
                seq_colors = [
                    (0.0, bg_hex),
                    (0.12, "#202620" if dark_mode else "#EDF7ED"),
                    (0.50, C_WARN),
                    (0.75, C_ACCENT),
                    (1.0, C_SUCCESS),
                ]
                cmap = LinearSegmentedColormap.from_list("vc_corr_seq", seq_colors)
                norm = Normalize(vmin=0.0, vmax=norm_vmax)

            im = ax.imshow(mat, aspect="auto", cmap=cmap, norm=norm)

            # Avoid squashing/stretching very sparse matrices into wide ribbons
            if n_rows <= 6 and n_cols <= 6 and hasattr(ax, "set_box_aspect"):
                ax.set_box_aspect(min(0.75, max(0.35, (n_rows / max(n_cols, 1)) * 0.5)))

            # Colorbar
            cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
            cbar.set_label("Validation Coefficient (VC)", color=get_chart_text2(), fontsize=10)
            cbar.ax.tick_params(colors=get_chart_text2(), labelsize=9)
            cbar.ax.yaxis.set_tick_params(color=get_chart_text2())

            # Cell annotations:
            # For small matrices (n_rows <= 12 and n_cols <= 12 and total <= 50),
            # annotate all cells (satisfying Property 10).
            # For dense/large matrices, suppress 0.00 labels to eliminate text noise.
            is_dense = (n_rows > 12 or n_cols > 12 or n_rows * n_cols > 50)
            if n_rows > 40:
                cell_font_size = 6.5
            elif n_rows > 25:
                cell_font_size = 7.5
            elif n_rows > 12:
                cell_font_size = 8.5
            elif n_rows <= 6 and n_cols <= 6:
                cell_font_size = 10.5
            else:
                cell_font_size = 9.0

            for i in range(n_rows):
                for j in range(n_cols):
                    val = mat[i, j]
                    if not np.isfinite(val):
                        if not is_dense:
                            ax.text(j, i, "—", ha="center", va="center",
                                    color=get_chart_text2(), fontsize=cell_font_size)
                        continue

                    if is_dense and abs(val) < 0.005:
                        continue

                    label = f"{val:.2f}"
                    # Choose text colour from the actual cell background luminance
                    rgba = cmap(norm(float(val)))
                    luma = 0.299 * rgba[0] + 0.587 * rgba[1] + 0.114 * rgba[2]
                    text_colour = "#FFFFFF" if luma < 0.52 else C_BG_DEEP
                    ax.text(
                        j, i, label,
                        ha="center", va="center",
                        color=text_colour,
                        fontsize=cell_font_size,
                        fontweight="bold" if abs(val) >= 0.5 else "normal",
                    )

            # Axis labels
            ax.set_yticks(range(n_rows))
            truncated_peak = [
                (lbl[:24] + "…") if len(lbl) > 27 else lbl
                for lbl in p_labels
            ]
            y_font_size = 7.0 if n_rows > 35 else (8.0 if n_rows > 20 else 9.0)
            ax.set_yticklabels(truncated_peak, fontsize=y_font_size)

            # Highlight ambiguous peaks on Y-axis
            for t in ax.get_yticklabels():
                if "[AMB]" in t.get_text():
                    t.set_color(C_WARN)
                    t.set_fontweight("bold")

            ax.set_xticks(range(n_cols))
            x_font_size = 8.0 if n_cols > 15 else 9.5
            ax.set_xticklabels(e_labels, fontsize=x_font_size, rotation=45, ha="right")
            ax.set_xlabel("Elements", color=get_chart_text2(), fontsize=11)
            ax.set_ylabel("Peaks (wavelength)", color=get_chart_text2(), fontsize=11)
            ax.set_title(title_text, color=get_chart_text(), fontsize=12, fontweight="bold")

            # Subtle cell borders
            ax.set_xticks(np.arange(-0.5, n_cols, 1), minor=True)
            ax.set_yticks(np.arange(-0.5, n_rows, 1), minor=True)
            ax.grid(which="minor", color=get_chart_border(), linestyle="-", linewidth=0.5, alpha=0.4)
            ax.grid(which="major", visible=False)
            ax.tick_params(which="minor", bottom=False, left=False)

            _finish(fig, ax)
            return meta

        except Exception:
            logger.exception("render_correlation_heatmap failed")
            ax.clear()
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)
            return default_meta

    # ------------------------------------------------------------------
    # Step 6 charts
    # ------------------------------------------------------------------

    @staticmethod
    def render_element_ranking_fig7(ax: Axes, ranking_df: "pd.DataFrame | None") -> None:
        """Figure 7 style — horizontal bar chart of matched line counts per element,
        colour-coded by confidence tier (High/Medium/Low).  Requirement 5.
        """
        ax.clear()
        fig = ax.get_figure()
        try:
            if ranking_df is None or (hasattr(ranking_df, "empty") and ranking_df.empty):
                ChartEngine._show_placeholder(ax, "No ranking data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            df = ranking_df.copy()
            if "Wins" not in df.columns:
                ChartEngine._show_placeholder(ax, "No ranking data available")
                ChartEngine.apply_dark_style(fig, ax)
                return

            df = df.sort_values("Wins", ascending=False).reset_index(drop=True)
            # barh draws bottom-to-top; reverse so top row = highest wins
            df_plot = df.iloc[::-1].reset_index(drop=True)

            elements = df_plot["Element"].tolist()
            wins     = df_plot["Wins"].tolist()

            # Colour by confidence tier (Requirements 5.2–5.4)
            def _tier_colour(w: int) -> str:
                if w >= 10:
                    return C_SUCCESS
                if w >= 3:
                    return C_WARN
                return C_ERROR

            colours = [_tier_colour(int(w)) for w in wins]

            bars  = ax.barh(elements, wins, color=colours, edgecolor="none", height=0.65)
            x_max = max(wins) if wins else 1
            for bar, val in zip(bars, wins):
                ax.text(
                    bar.get_width() + x_max * 0.02,
                    bar.get_y() + bar.get_height() / 2.0,
                    str(int(val)),
                    va="center", ha="left", color=get_chart_text(), fontsize=10,  # was 8
                    fontweight="bold",
                )

            # Legend for three tiers (Requirement 5.6)
            from matplotlib.patches import Patch
            legend_elements = [
                Patch(facecolor=C_SUCCESS, label="High ≥ 10"),
                Patch(facecolor=C_WARN,    label="Medium 3–9"),
                Patch(facecolor=C_ERROR,   label="Low < 3"),
            ]
            ax.legend(handles=legend_elements, loc="lower right",
                      fontsize=10, framealpha=0.6)   # was 7.5
            _style_legend(ax)

            ax.set_xlabel("Matched Lines", color=get_chart_text())
            ax.set_title("Elemental Preference Ranking", color=get_chart_text(),
                         fontsize=12, fontweight="bold")              # was 10
            ax.set_xlim(0, x_max * 1.22)
            tick_fs = max(8, min(11, 150 // max(len(df_plot), 1)))   # was max(6, min(9,...))
            ax.tick_params(axis="y", labelsize=tick_fs)
            _finish(fig, ax)

        except Exception:
            logger.exception("render_element_ranking_fig7 failed")
            ax.clear()
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    @staticmethod
    def render_pipeline_funnel(ax: Axes, stage_counts: "dict | None") -> None:
        """UX-optimised vertical funnel diagram for the multi-stage validation pipeline.

        UX principles applied:
          • Spatial separation — count INSIDE box (max contrast white-on-colour),
            title/description OUTSIDE LEFT (dark-on-dark bg, large enough to read),
            retention badge OUTSIDE RIGHT (coloured border pill).
          • Visual hierarchy — count (14 pt bold) > title (8.5 pt bold) >
            description (7.5 pt) > meta / filter labels (7 pt).
          • No text overlap — each element owns exactly one zone.
          • Colour consistency — filter annotations always C_WARN amber;
            retention badge border matches stage colour for quick association.
          • Minimum font size 7 pt so nothing is illegible at normal DPI.
        """
        ax.clear()
        fig = ax.get_figure()
        try:
            if stage_counts is None:
                ChartEngine._show_placeholder(ax, "Insufficient pipeline data")
                ChartEngine.apply_dark_style(fig, ax)
                return

            import matplotlib.patches as mpatches
            import matplotlib.colors as mcolors

            has_uprsa = "stage_uprsa_accepted" in stage_counts or "stage_uprsa" in stage_counts
            if has_uprsa:
                uprsa_val = stage_counts.get("stage_uprsa_accepted", stage_counts.get("stage_uprsa", 0))
                counts = [
                    stage_counts.get("stage1_detected", 0),
                    stage_counts.get("stage2_nist_matched", 0),
                    stage_counts.get("stage3_ranked", 0),
                    uprsa_val,
                    stage_counts.get("stage4_validated", 0),
                    stage_counts.get("stage5_confirmed", 0),
                ]
                STAGE_TITLES = [
                    "Detected Peaks",
                    "NIST Matched",
                    "Element Ranked",
                    "UPRSA Accepted  (PQI \u2265 0.60)",
                    "Validated  (VC \u2265 0.50)",
                    "Confirmed  (VC \u2265 0.70)",
                ]
                STAGE_STEPS = ["Step 2", "Step 3", "Step 4", "UPRSA", "Step 5", "Step 5"]
                STAGE_DESC = [
                    "All spectral peaks found by the detector",
                    "Peaks matched against NIST atomic line database",
                    "Element assigned & competition-ranked",
                    "High-quality unassigned peaks recovered",
                    "Line validated vs. reference (moderate confidence)",
                    "High-confidence confirmed emission lines",
                ]
            else:
                counts = [
                    stage_counts.get("stage1_detected", 0),
                    stage_counts.get("stage2_nist_matched", 0),
                    stage_counts.get("stage3_ranked", 0),
                    stage_counts.get("stage4_validated", 0),
                    stage_counts.get("stage5_confirmed", 0),
                ]
                STAGE_TITLES = [
                    "Detected Peaks",
                    "NIST Matched",
                    "Element Ranked",
                    "Validated  (VC \u2265 0.50)",
                    "Confirmed  (VC \u2265 0.70)",
                ]
                STAGE_STEPS = ["Step 2", "Step 3", "Step 4", "Step 5", "Step 5"]
                STAGE_DESC = [
                    "All spectral peaks found by the detector",
                    "Peaks matched against NIST atomic line database",
                    "Element assigned & competition-ranked",
                    "Line validated vs. reference (moderate confidence)",
                    "High-confidence confirmed emission lines",
                ]

            if sum(1 for c in counts if c > 0) < 2:
                ChartEngine._show_placeholder(ax, "Insufficient pipeline data")
                ChartEngine.apply_dark_style(fig, ax)
                return

            n = len(counts)

            # Blue → teal gradient
            rgb1 = mcolors.to_rgb(C_ACCENT)
            rgb2 = mcolors.to_rgb(C_ACCENT2)
            colours = [
                tuple(rgb1[k] + (rgb2[k] - rgb1[k]) * i / (n - 1) for k in range(3))
                for i in range(n)
            ]

            # ── Coordinate layout ────────────────────────────────────────────
            # x zones (normalised 0–1):
            #   [0.00–0.01]  left margin
            #   [0.01–0.30]  LEFT LABEL ZONE  (step badge, title, description)
            #   [0.30–0.72]  FUNNEL ZONE      (trapezoid + count)
            #   [0.72–0.74]  gap
            #   [0.74–0.99]  RIGHT BADGE ZONE (retention pill)
            LZ_X      = 0.01   # left label x anchor
            FZ_LEFT   = 0.30   # funnel zone left edge
            FZ_RIGHT  = 0.72   # funnel zone right edge
            FZ_CX     = (FZ_LEFT + FZ_RIGHT) / 2.0
            FZ_SPAN   = FZ_RIGHT - FZ_LEFT
            RZ_LEFT   = 0.745  # right zone left edge
            RZ_CX     = 0.865  # right zone centre x

            SLOT_H  = 1.02 if n >= 6 else 1.10
            GAP_H   = 0.70 if n >= 6 else 0.80    # taller gap = more space for filter annotation
            TOTAL_H = n * SLOT_H + (n - 1) * GAP_H

            max_count    = max(counts) if any(c > 0 for c in counts) else 1
            stage1_count = counts[0] if counts[0] > 0 else 1

            MAX_HALF = FZ_SPAN / 2.0
            MIN_HALF = FZ_SPAN * 0.14   # narrowest stage still clearly visible

            def _hw(count: int) -> float:
                r = count / max_count if max_count > 0 else 0
                return MIN_HALF + (MAX_HALF - MIN_HALF) * r

            ax.set_xlim(0.0, 1.0)
            ax.set_ylim(-0.15, TOTAL_H + 0.55)
            ax.axis("off")
            fig.patch.set_facecolor(get_chart_bg())
            ax.set_facecolor(get_chart_axes_bg())

            # ── Column header row ────────────────────────────────────────────
            HDR_Y = TOTAL_H + 0.42
            for x, label, ha in [
                (LZ_X,  "Stage",      "left"),
                (FZ_CX, "Count",      "center"),
                (RZ_CX, "Retention",  "center"),
            ]:
                ax.text(x, HDR_Y, label,
                        ha=ha, va="center",
                        color=get_chart_text2(),
                        fontsize=9, fontweight="bold")   # was 7.5

            # thin separator under headers
            ax.axhline(TOTAL_H + 0.28, xmin=0.01, xmax=0.99,
                       color=get_chart_border(), linewidth=0.6, alpha=0.6)

            # ── Draw stages ──────────────────────────────────────────────────
            for i, (count, colour, title, step_lbl, desc) in enumerate(
                zip(counts, colours, STAGE_TITLES, STAGE_STEPS, STAGE_DESC)
            ):
                slot_top = TOTAL_H - i * (SLOT_H + GAP_H)
                slot_bot = slot_top - SLOT_H
                mid_y    = (slot_top + slot_bot) / 2.0

                hw_top = _hw(count)
                hw_bot = _hw(counts[i + 1]) if i < n - 1 else hw_top * 0.80

                # ── Trapezoid (funnel slice) ──────────────────────────────
                verts = [
                    (FZ_CX - hw_top, slot_top),
                    (FZ_CX + hw_top, slot_top),
                    (FZ_CX + hw_bot, slot_bot),
                    (FZ_CX - hw_bot, slot_bot),
                ]
                trap = mpatches.Polygon(
                    verts, closed=True,
                    facecolor=colour,
                    edgecolor=get_chart_bg(),
                    linewidth=2.0, zorder=3,
                )
                ax.add_patch(trap)

                # Subtle highlight stripe at top edge (depth cue)
                ax.plot(
                    [FZ_CX - hw_top + 0.005, FZ_CX + hw_top - 0.005],
                    [slot_top - 0.03, slot_top - 0.03],
                    color="#FFFFFF", alpha=0.15, linewidth=1.2, zorder=4,
                )

                # ── Count — dominant, white-on-colour ────────────────────
                ax.text(FZ_CX, mid_y + 0.15, f"{count:,}",
                        ha="center", va="center",
                        color="#FFFFFF",
                        fontsize=14, fontweight="bold", zorder=5)

                # "peaks / lines" unit label
                unit = "peaks" if (i < 3 or step_lbl == "UPRSA") else "lines"
                ax.text(FZ_CX, mid_y - 0.12, unit,
                        ha="center", va="center",
                        color="#FFFFFF", alpha=0.65,
                        fontsize=8, zorder=5)             # was 7

                # ── LEFT ZONE: step badge ─────────────────────────────────
                # Rounded pill badge: "Step N" or "UPRSA"
                badge_h = 0.24
                badge_w = 0.135
                badge_cx = LZ_X + badge_w / 2
                badge_cy = mid_y + 0.35
                badge = mpatches.FancyBboxPatch(
                    (LZ_X, badge_cy - badge_h / 2),
                    badge_w, badge_h,
                    boxstyle="round,pad=0.025",
                    facecolor=colour, edgecolor="none",
                    alpha=0.92, zorder=4,
                )
                ax.add_patch(badge)
                ax.text(badge_cx, badge_cy, step_lbl,
                        ha="center", va="center",
                        color="#FFFFFF",
                        fontsize=8, fontweight="bold", zorder=5)   # was 7

                # Stage title
                ax.text(LZ_X, mid_y + 0.06, title,
                        ha="left", va="center",
                        color=get_chart_text(),
                        fontsize=10, fontweight="bold", zorder=4)  # was 8.5

                # Description — secondary, smaller, muted
                ax.text(LZ_X, mid_y - 0.22, desc,
                        ha="left", va="center",
                        color=get_chart_text2(),
                        fontsize=8.5, zorder=4)                    # was 7.0

                # ── RIGHT ZONE: retention pill ────────────────────────────
                retention_pct = count / stage1_count * 100.0
                pill_h = 0.36
                pill_w = 0.225
                pill_box = mpatches.FancyBboxPatch(
                    (RZ_LEFT, mid_y - pill_h / 2),
                    pill_w, pill_h,
                    boxstyle="round,pad=0.025",
                    facecolor=get_chart_axes_bg(),
                    edgecolor=colour,
                    linewidth=1.2, zorder=4,
                )
                ax.add_patch(pill_box)
                ax.text(RZ_CX, mid_y + 0.08, f"{retention_pct:.0f}%",
                        ha="center", va="center",
                        color=colour,
                        fontsize=10, fontweight="bold", zorder=5)  # was 9
                sub_label = "recovered" if step_lbl == "UPRSA" else "retained"
                ax.text(RZ_CX, mid_y - 0.13, sub_label,
                        ha="center", va="center",
                        color=get_chart_text2(),
                        fontsize=8, zorder=5)                      # was 6.5

                # ── ARROW + FILTER ANNOTATION between stages ──────────────
                if i < n - 1:
                    a_top = slot_bot - 0.05
                    a_bot = slot_bot - GAP_H + 0.09
                    a_mid = (a_top + a_bot) / 2.0

                    # Arrow centred in funnel zone
                    ax.annotate(
                        "",
                        xy=(FZ_CX, a_bot),
                        xytext=(FZ_CX, a_top),
                        arrowprops=dict(
                            arrowstyle="-|>",
                            color=get_chart_text2(),
                            lw=1.6,
                            mutation_scale=11,
                        ),
                        zorder=5,
                    )

                    nxt = counts[i + 1]
                    if step_lbl == "Step 4" and STAGE_STEPS[i + 1] == "UPRSA":
                        # UPRSA unassigned peak recovery annotation
                        fp_x   = FZ_CX + 0.03
                        fp_w   = 0.21
                        fp_h   = 0.32
                        fp_box = mpatches.FancyBboxPatch(
                            (fp_x, a_mid - fp_h / 2),
                            fp_w, fp_h,
                            boxstyle="round,pad=0.02",
                            facecolor=get_chart_axes_bg(),
                            edgecolor=C_ACCENT2,
                            linewidth=0.9, zorder=5,
                        )
                        ax.add_patch(fp_box)
                        fp_cx = fp_x + fp_w / 2
                        ax.text(fp_cx, a_mid + 0.07,
                                f"+{nxt:,} recovered",
                                ha="center", va="center",
                                color=C_ACCENT2,
                                fontsize=8, fontweight="bold", zorder=6)
                        ax.text(fp_cx, a_mid - 0.10,
                                "PQI \u2265 0.60",
                                ha="center", va="center",
                                color=get_chart_text2(),
                                fontsize=7.5, zorder=6)
                    elif count > 0 and nxt < count:
                        dropped = count - nxt
                        pct     = dropped / count * 100.0
                        # Amber pill to the right of the arrow
                        fp_x   = FZ_CX + 0.03
                        fp_w   = 0.18
                        fp_h   = 0.32
                        fp_box = mpatches.FancyBboxPatch(
                            (fp_x, a_mid - fp_h / 2),
                            fp_w, fp_h,
                            boxstyle="round,pad=0.02",
                            facecolor=get_chart_axes_bg(),
                            edgecolor=C_WARN,
                            linewidth=0.9, zorder=5,
                        )
                        ax.add_patch(fp_box)
                        fp_cx = fp_x + fp_w / 2
                        ax.text(fp_cx, a_mid + 0.07,
                                f"\u2212{dropped:,} filtered",
                                ha="center", va="center",
                                color=C_WARN,
                                fontsize=8, fontweight="bold", zorder=6)  # was 7
                        ax.text(fp_cx, a_mid - 0.10,
                                f"{pct:.0f}% removed",
                                ha="center", va="center",
                                color=get_chart_text2(),
                                fontsize=7.5, zorder=6)                   # was 6.5
                    elif count > 0:
                        ax.text(FZ_CX + 0.03, a_mid,
                                "no reduction",
                                ha="left", va="center",
                                color=get_chart_text2(),
                                fontsize=8, zorder=5)                     # was 7

            ax.set_title(
                "Multi-Stage Validation Pipeline",
                color=get_chart_text(),
                fontsize=12, fontweight="bold", pad=10,  # was 10
            )

            try:
                fig.tight_layout(pad=1.2)
            except Exception:
                pass
            fig.patch.set_facecolor(get_chart_bg())

        except Exception:
            logger.exception("render_pipeline_funnel failed")
            ax.clear()
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    # ------------------------------------------------------------------
    # Step 6 charts
    # ------------------------------------------------------------------

    @staticmethod
    def render_performance_metrics(
        ax: Axes,
        metrics_dict: dict,
        ax2: Axes,
    ) -> None:
        """Figure 14 style — Performance Metrics bar chart (Step 6).

        Draws four percentage bars (Accuracy, Precision, Recall, F1-Score) on
        the primary Y-axis *ax* and a single SBR Improvement bar on the
        secondary Y-axis *ax2*.
        """
        ax.clear()
        ax2.clear()
        fig = ax.get_figure()
        try:
            # ── four percentage bars on primary axis ──────────────────────
            x_perc = range(len(METRIC_LABELS_PERC))
            for i, (label, key) in enumerate(zip(METRIC_LABELS_PERC, METRIC_KEYS_PERC)):
                val = metrics_dict.get(key) if metrics_dict else None
                if val is not None:
                    pct = val * 100
                    ax.bar(i, pct, color=C_SUCCESS, width=0.55, zorder=3)
                    ax.text(
                        i, pct + 1.5, f"{pct:.1f}%",
                        ha="center", va="bottom",
                        color=get_chart_text(), fontsize=11, fontweight="bold",  # was 9
                    )
                else:
                    ax.text(
                        i, 5, "N/A",
                        ha="center", va="bottom",
                        color=get_chart_text2(), fontsize=11, style="italic",    # was 9
                    )

            ax.set_xticks(list(x_perc))
            ax.set_xticklabels(METRIC_LABELS_PERC, fontsize=11)        # was 9
            ax.set_ylim(0, 110)
            ax.set_ylabel("Score (%)", color=get_chart_text())
            ax.set_title(
                "Model Performance Metrics",
                color=get_chart_text(), fontsize=12, fontweight="bold",          # was 10
            )

            # ── SBR bar on secondary axis ──────────────────────────────────
            sbr = metrics_dict.get("sbr_improvement") if metrics_dict else None
            sbr_x = 4
            if sbr is not None and not (isinstance(sbr, float) and sbr == float("inf")):
                ax2.bar(sbr_x, sbr, color=C_ACCENT, width=0.55, zorder=3)
                ax2.text(
                    sbr_x, sbr * 1.02 + 0.05, f"{sbr:.2f}×",
                    ha="center", va="bottom",
                    color=get_chart_text(), fontsize=11, fontweight="bold",   # was 9
                )
            elif sbr == float("inf"):
                ax2.text(
                    sbr_x, 1, "∞×",
                    ha="center", va="bottom",
                    color=C_ACCENT, fontsize=12, fontweight="bold",
                )
            else:
                ax2.text(
                    sbr_x, 0.1, "N/A",
                    ha="center", va="bottom",
                    color=get_chart_text2(), fontsize=11, style="italic",     # was 9
                )

            ax2.set_ylabel("SBR Improvement (×)", color=get_chart_text())
            ax2.tick_params(colors=get_chart_text2(), labelsize=10)  # was 8
            for spine in ax2.spines.values():
                spine.set_edgecolor(get_chart_border())
                spine.set_linewidth(0.8)

            # Extend x-range to include the SBR position; share labels with ax
            all_labels = METRIC_LABELS_PERC + ["SBR"]
            ax.set_xticks(list(range(5)))
            ax.set_xticklabels(all_labels, fontsize=11)              # was 9
            ax.set_xlim(-0.6, 4.6)
            ax2.set_xlim(-0.6, 4.6)

            _finish(fig, ax)

        except Exception:
            logger.exception("render_performance_metrics failed")
            ax.clear()
            ax2.clear()
            ChartEngine._show_placeholder(ax, "Chart unavailable")
            ChartEngine.apply_dark_style(fig, ax)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _show_placeholder(ax: Axes, message: str) -> None:
        """Display a centred placeholder with label text on a cleared axes."""
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_facecolor(get_chart_axes_bg())
        # Large muted dash as visual anchor (no emoji — font may not support it)
        ax.text(0.5, 0.56, "- -",
                transform=ax.transAxes,
                ha="center", va="center",
                color=get_chart_border(), fontsize=28, fontweight="bold",
                fontfamily="monospace")
        ax.text(0.5, 0.36, message,
                transform=ax.transAxes,
                ha="center", va="center",
                color=get_chart_text2(), fontsize=10,
                style="italic", alpha=0.7)
