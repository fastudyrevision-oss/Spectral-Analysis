# -*- coding: utf-8 -*-
"""
Signature Circular Loading & Transition Manager — Spectral Analysis Software
src/gui/signature_loader.py

A physics-driven, high-performance circular loading indicator and modal/panel
transition overlay designed according to Emil Kowalski's animation philosophy.

Key Motion & Design Features:
  - Natural Breathing Arc: Morphing arc sweep (30° ↔ 270°) with non-linear easing
    synchronized to continuous rotational momentum.
  - Spectral Conical Gradient: Luminous cyan-to-emerald plasma sweep in dark mode,
    deep royal azure in light mode.
  - Leading Glow Bead: Concentrated radiant orb tracing the head of the arc with
    soft radial aura.
  - Micro-Scale Entrance & Exit:
      Entrance: 180ms ease-out (opacity 0 → 1, scale 0.92 → 1.00).
      Exit:     160ms ease-out (opacity 1 → 0, scale 1.00 → 1.04).
  - 60 FPS Delta-Time Independence: Driven by QElapsedTimer to guarantee smooth
    interpolation without frame-jitter under heavy chart rendering.
  - Universal Hook: Seamlessly wraps step tabs and inner chart sub-tabs.
"""

from __future__ import annotations

import logging
import math
from typing import Callable

from PyQt6.QtCore import (
    QEvent, QObject, QPointF, QRectF, Qt, QTimer, QElapsedTimer, pyqtSignal
)
from PyQt6.QtGui import (
    QBrush, QColor, QConicalGradient, QFont, QPainter, QPaintEvent, QPen,
    QRadialGradient
)
from PyQt6.QtWidgets import (
    QApplication, QLabel, QVBoxLayout, QWidget, QTabWidget
)

from src.gui.theme import (
    is_dark, C_ACCENT, C_SUCCESS, C_TEXT, C_TEXT2, C_TEXT_MUTED,
    get_chart_axes_bg, get_chart_bg
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Easing & Math Helpers (Emil Kowalski Animation Principles)
# ---------------------------------------------------------------------------

def ease_out_cubic(t: float) -> float:
    """Strong ease-out curve: rapid initial velocity with natural deceleration."""
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - math.pow(1.0 - t, 3.0)


def ease_in_out_sine(t: float) -> float:
    """Smooth sinusoidal easing for organic oscillation."""
    t = max(0.0, min(1.0, float(t)))
    return (1.0 - math.cos(math.pi * t)) / 2.0


# ---------------------------------------------------------------------------
# Signature Circular Progress Widget (Standalone Component)
# ---------------------------------------------------------------------------

class SignatureCircularProgress(QWidget):
    """Bespoke physics-driven circular loader for spectral analysis workflows.

    Features a breathing morphing arc, continuous rotation, glowing lead orb,
    and pulsating center spark.
    """

    def __init__(
        self,
        parent: QWidget | None = None,
        diameter: int = 54,
        thickness: float = 4.5,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(diameter + 16, diameter + 16)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._diameter = float(diameter)
        self._thickness = float(thickness)

        # Animation timing
        self._elapsed_timer = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(16)  # ~60 FPS
        self._timer.timeout.connect(self._on_tick)

        # Motion parameters
        self._rotation_period_ms = 1350.0   # continuous 360-deg rotation
        self._breath_period_ms   = 1650.0   # expansion/contraction cycle
        self._min_arc_deg        = 28.0
        self._max_arc_deg        = 270.0

        # Dynamic state
        self._opacity = 1.0
        self._scale   = 1.0

    # ------------------------------------------------------------------
    # Public Controls
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the 60 FPS animation loop."""
        if not self._elapsed_timer.isValid():
            self._elapsed_timer.start()
        elif self._elapsed_timer.hasExpired(2000000000):
            self._elapsed_timer.restart()

        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def stop(self) -> None:
        """Stop animation and freeze frame."""
        self._timer.stop()

    def set_motion_transforms(self, opacity: float = 1.0, scale: float = 1.0) -> None:
        """Set entrance/exit interpolation factors."""
        self._opacity = max(0.0, min(1.0, float(opacity)))
        self._scale = max(0.5, min(2.0, float(scale)))
        self.update()

    # ------------------------------------------------------------------
    # Internal Render
    # ------------------------------------------------------------------

    def _on_tick(self) -> None:
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        if self._opacity <= 0.001:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        cx = w / 2.0
        cy = h / 2.0
        r_eff = (self._diameter / 2.0) * self._scale

        # Opacity scaling for entire widget
        painter.setOpacity(self._opacity)

        elapsed = float(self._elapsed_timer.elapsed()) if self._elapsed_timer.isValid() else 0.0

        # ── 1. Calculate Arc Dynamics (Breathing Physics) ──────────────
        breath_u = (elapsed % self._breath_period_ms) / self._breath_period_ms
        # Non-linear expansion & contraction
        span_factor = (1.0 - math.cos(2.0 * math.pi * breath_u)) / 2.0
        span_deg = self._min_arc_deg + (self._max_arc_deg - self._min_arc_deg) * span_factor

        rot_u = (elapsed % self._rotation_period_ms) / self._rotation_period_ms
        lead_angle = (360.0 * rot_u + 180.0 * (breath_u + math.sin(2.0 * math.pi * breath_u) / (2.0 * math.pi))) % 360.0
        start_angle = (lead_angle - span_deg) % 360.0

        dark = is_dark()

        # ── 2. Background Track Ring ──────────────────────────────────
        track_color = QColor(80, 95, 130, 35) if dark else QColor(160, 175, 205, 45)
        track_pen = QPen(track_color, max(1.5, self._thickness * 0.45 * self._scale))
        painter.setPen(track_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r_eff, r_eff)

        # ── 3. Gradient Arc (LIBS / Spectral Neon Plasma) ──────────────
        # Conical gradient rotating with the arc
        grad = QConicalGradient(QPointF(cx, cy), -start_angle)
        if dark:
            # Luminous Neon Cyan -> Electric Emerald
            grad.setColorAt(0.0, QColor(56, 189, 248, 40))    # tail: translucent sky cyan
            grad.setColorAt(0.5, QColor(63, 169, 245, 220))   # mid: intense blue
            grad.setColorAt(1.0, QColor(34, 197, 94, 255))    # head: vibrant plasma green
        else:
            # Royal Azure -> Deep Cobalt
            grad.setColorAt(0.0, QColor(147, 197, 253, 50))
            grad.setColorAt(0.5, QColor(37, 99, 235, 220))
            grad.setColorAt(1.0, QColor(2, 132, 199, 255))

        arc_rect = QRectF(cx - r_eff, cy - r_eff, r_eff * 2.0, r_eff * 2.0)
        arc_pen = QPen(
            QBrush(grad),
            self._thickness * self._scale,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap
        )
        painter.setPen(arc_pen)
        # In Qt, 0 deg = 3 o'clock; angles increase counter-clockwise
        painter.drawArc(arc_rect, int(start_angle * 16.0), int(span_deg * 16.0))

        # ── 4. Leading Glow Bead (Active Laser/Plasma Tip) ─────────────
        lead_rad = math.radians(lead_angle)
        bead_x = cx + r_eff * math.cos(lead_rad)
        bead_y = cy - r_eff * math.sin(lead_rad)  # In Qt, Y increases downwards

        # Outer soft glow aura
        glow_rad = QRadialGradient(QPointF(bead_x, bead_y), 7.0 * self._scale)
        if dark:
            glow_rad.setColorAt(0.0, QColor(56, 225, 255, 180))
            glow_rad.setColorAt(0.5, QColor(34, 197, 94, 70))
            glow_rad.setColorAt(1.0, QColor(34, 197, 94, 0))
        else:
            glow_rad.setColorAt(0.0, QColor(2, 132, 199, 180))
            glow_rad.setColorAt(0.6, QColor(37, 99, 235, 60))
            glow_rad.setColorAt(1.0, QColor(37, 99, 235, 0))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow_rad))
        painter.drawEllipse(QPointF(bead_x, bead_y), 7.0 * self._scale, 7.0 * self._scale)

        # Core solid bead
        core_color = QColor("#FFFFFF") if dark else QColor("#0284C7")
        painter.setBrush(QBrush(core_color))
        painter.drawEllipse(QPointF(bead_x, bead_y), 2.4 * self._scale, 2.4 * self._scale)

        # ── 5. Center Pulsing Spark ───────────────────────────────────
        spark_r = (2.2 + 1.2 * span_factor) * self._scale
        spark_alpha = int(70 + 130 * span_factor)
        spark_color = QColor(56, 189, 248, spark_alpha) if dark else QColor(37, 99, 235, spark_alpha)
        painter.setBrush(QBrush(spark_color))
        painter.drawEllipse(QPointF(cx, cy), spark_r, spark_r)

        painter.end()


# ---------------------------------------------------------------------------
# Signature Loading Overlay (Window / Container Transition Manager)
# ---------------------------------------------------------------------------

class SignatureLoadingOverlay(QWidget):
    """Full-coverage glassmorphic transition overlay for tab and step switches.

    Displays the signature circular progress bar, step title, and loading status
    with Emil Kowalski-standard entrance/exit easing and frame-budget discipline.
    """

    transition_finished = pyqtSignal()

    PHASE_HIDDEN   = 0
    PHASE_ENTERING = 1
    PHASE_RUNNING  = 2
    PHASE_EXITING  = 3

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)

        self._target_widget: QWidget | None = None
        self._phase = self.PHASE_HIDDEN
        self._title_text = ""
        self._status_text = ""

        # Transition timers
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)  # ~60 FPS
        self._anim_timer.timeout.connect(self._on_animation_frame)

        self._transition_timer = QElapsedTimer()
        self._entrance_duration_ms = 180.0
        self._exit_duration_ms     = 160.0
        self._show_timestamp_ms    = 0.0
        self._min_display_ms       = 100.0  # prevents jarring micro-flickers on instant operations

        # Visual state
        self._opacity = 0.0
        self._scale   = 0.92

        # Embedded circular progress
        self._spinner = SignatureCircularProgress(self, diameter=54, thickness=4.5)
        self.hide()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def show_over(
        self,
        widget: QWidget,
        title: str = "Loading Analysis…",
        status: str = "Rendering charts and preparing data…",
        min_display_ms: float = 120.0,
    ) -> None:
        """Mount overlay over *widget* and begin smooth entrance animation."""
        if widget is None:
            return

        self._title_text = title
        self._status_text = status
        self._min_display_ms = min_display_ms

        # Re-parent and sync geometry
        if self._target_widget != widget:
            if self._target_widget is not None:
                try:
                    self._target_widget.removeEventFilter(self)
                except Exception:
                    pass
            self._target_widget = widget
            self.setParent(widget)
            widget.installEventFilter(self)

        self.setGeometry(0, 0, widget.width(), widget.height())
        self._position_spinner()

        # Start motion sequence
        self._phase = self.PHASE_ENTERING
        self._opacity = 0.0
        self._scale = 0.92
        self._transition_timer.restart()
        self._show_timestamp_ms = float(self._transition_timer.elapsed())

        self._spinner.start()
        self._spinner.set_motion_transforms(self._opacity, self._scale)

        self.raise_()
        self.show()

        if not self._anim_timer.isActive():
            self._anim_timer.start()

        # Pump Qt event queue so the entrance frame draws immediately
        QApplication.processEvents()

    def update_status(self, status: str) -> None:
        """Update the status message while active."""
        self._status_text = status
        self.update()

    def finish(self, force: bool = False) -> None:
        """Transition out smoothly with ease-out dissolve.

        Parameters
        ----------
        force : bool
            If True, instantly hides without exit animation (useful in unit tests).
        """
        if self._phase == self.PHASE_HIDDEN:
            return

        if force:
            self._phase = self.PHASE_HIDDEN
            self._anim_timer.stop()
            self._spinner.stop()
            self.hide()
            self.transition_finished.emit()
            return

        elapsed_since_show = float(self._transition_timer.elapsed())
        # If the work finished faster than min_display_ms, defer exit to avoid flicker
        if elapsed_since_show < self._min_display_ms:
            rem = int(self._min_display_ms - elapsed_since_show)
            QTimer.singleShot(max(10, rem), self._start_exit_phase)
        else:
            self._start_exit_phase()

    def _start_exit_phase(self) -> None:
        """Initiate the 160ms exit animation."""
        if self._phase in (self.PHASE_HIDDEN, self.PHASE_EXITING):
            return
        self._phase = self.PHASE_EXITING
        self._transition_timer.restart()

    # ------------------------------------------------------------------
    # Universal Hook for Tab Widgets
    # ------------------------------------------------------------------

    @classmethod
    def attach_to_tab_widget(
        cls,
        tab_widget: QTabWidget,
        parent_window: QWidget,
        step_name: str = "Step",
        get_status: Callable[[int], str] | None = None,
    ) -> SignatureLoadingOverlay:
        """Attach signature loader to any QTabWidget to animate sub-tab shifts."""
        overlay = cls(parent_window)

        def _on_subtab_changed(idx: int) -> None:
            if idx < 0 or not tab_widget.isVisible():
                return
            tab_text = tab_widget.tabText(idx).strip()
            status_msg = get_status(idx) if get_status else f"Loading {tab_text} view…"
            overlay.show_over(
                tab_widget,
                title=f"{step_name}: {tab_text}",
                status=status_msg,
                min_display_ms=100.0,
            )
            # Give the canvas a micro-tick to draw, then exit smoothly
            QTimer.singleShot(40, overlay.finish)

        tab_widget.currentChanged.connect(_on_subtab_changed)
        return overlay

    # ------------------------------------------------------------------
    # Frame Tick & Painting
    # ------------------------------------------------------------------

    def _on_animation_frame(self) -> None:
        """Drive entrance and exit transitions."""
        if self._phase == self.PHASE_ENTERING:
            elapsed = float(self._transition_timer.elapsed())
            progress = min(1.0, elapsed / self._entrance_duration_ms)
            eased = ease_out_cubic(progress)
            self._opacity = eased
            self._scale = 0.92 + (1.00 - 0.92) * eased
            self._spinner.set_motion_transforms(self._opacity, self._scale)

            if progress >= 1.0:
                self._phase = self.PHASE_RUNNING
                self._opacity = 1.0
                self._scale = 1.00
                self._spinner.set_motion_transforms(1.0, 1.0)
            self.update()

        elif self._phase == self.PHASE_EXITING:
            elapsed = float(self._transition_timer.elapsed())
            progress = min(1.0, elapsed / self._exit_duration_ms)
            eased = ease_out_cubic(progress)
            self._opacity = 1.0 - eased
            self._scale = 1.00 + (1.04 - 1.00) * eased
            self._spinner.set_motion_transforms(self._opacity, self._scale)

            if progress >= 1.0:
                self._phase = self.PHASE_HIDDEN
                self._anim_timer.stop()
                self._spinner.stop()
                self.hide()
                self.transition_finished.emit()
            self.update()

    def _position_spinner(self) -> None:
        """Center the spinner widget inside overlay."""
        sw = self._spinner.width()
        sh = self._spinner.height()
        cx = (self.width() - sw) // 2
        # Position slightly above vertical center to account for labels below
        cy = max(10, (self.height() - sh) // 2 - 28)
        self._spinner.move(cx, cy)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        if self._phase == self.PHASE_HIDDEN or self._opacity <= 0.001:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._opacity)

        dark = is_dark()

        # ── 1. Frosted Scrim Background ────────────────────────────────
        scrim_color = QColor(14, 16, 23, 205) if dark else QColor(246, 248, 252, 215)
        painter.fillRect(self.rect(), scrim_color)

        # ── 2. Glassmorphic Center Card ───────────────────────────────
        card_w = min(float(self.width()) - 24.0, 310.0)
        card_h = 160.0
        card_x = (float(self.width()) - card_w) / 2.0
        card_y = (float(self.height()) - card_h) / 2.0 - 12.0
        card_rect = QRectF(card_x, card_y, card_w, card_h)

        card_bg = QColor(22, 25, 36, 230) if dark else QColor(255, 255, 255, 240)
        card_border = QColor(255, 255, 255, 22) if dark else QColor(200, 212, 230, 180)

        painter.setBrush(QBrush(card_bg))
        painter.setPen(QPen(card_border, 1.0))
        painter.drawRoundedRect(card_rect, 14.0, 14.0)

        # ── 3. Typography Labels ──────────────────────────────────────
        # Title text
        title_y = card_y + 98.0
        painter.setPen(QPen(QColor("#FFFFFF") if dark else QColor("#0F172A")))
        title_font = QFont("Segoe UI", 10)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.drawText(
            QRectF(card_x + 10.0, title_y, card_w - 20.0, 22.0),
            Qt.AlignmentFlag.AlignCenter,
            self._title_text,
        )

        # Subtitle / status text
        status_y = title_y + 24.0
        painter.setPen(QPen(QColor("#94A3B8") if dark else QColor("#64748B")))
        status_font = QFont("Segoe UI", 8)
        status_font.setWeight(QFont.Weight.Normal)
        painter.setFont(status_font)
        painter.drawText(
            QRectF(card_x + 10.0, status_y, card_w - 20.0, 18.0),
            Qt.AlignmentFlag.AlignCenter,
            self._status_text,
        )

        painter.end()

    # ------------------------------------------------------------------
    # Target Widget Sync (Event Filter)
    # ------------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Keep overlay geometry perfectly matched to target widget."""
        if watched == self._target_widget and event.type() == QEvent.Type.Resize:
            if self._target_widget is not None:
                self.setGeometry(0, 0, self._target_widget.width(), self._target_widget.height())
                self._position_spinner()
                self.update()
        return super().eventFilter(watched, event)
