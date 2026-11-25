# -*- coding: utf-8 -*-
"""
Unit tests for SignatureCircularProgress and SignatureLoadingOverlay.
tests/test_signature_loader.py
"""

import sys
import pytest
from PyQt6.QtWidgets import QApplication, QWidget, QTabWidget, QLabel
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtCore import Qt

from src.gui.signature_loader import (
    SignatureCircularProgress,
    SignatureLoadingOverlay,
    ease_out_cubic,
    ease_in_out_sine,
)


@pytest.fixture(scope="session")
def qapp():
    """Ensure QApplication instance is initialized for tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_easing_curves():
    """Verify easing curves satisfy boundary and monotonic conditions."""
    assert ease_out_cubic(0.0) == 0.0
    assert ease_out_cubic(1.0) == 1.0
    prev = 0.0
    for i in range(1, 10):
        t = i / 10.0
        val = ease_out_cubic(t)
        assert val >= prev
        prev = val

    assert ease_in_out_sine(0.0) == 0.0
    assert abs(ease_in_out_sine(1.0) - 1.0) < 1e-6
    assert abs(ease_in_out_sine(0.5) - 0.5) < 1e-6


def test_signature_circular_progress_init_and_render(qapp):
    """Verify circular progress initializes and renders properly."""
    parent = QWidget()
    progress = SignatureCircularProgress(parent, diameter=60, thickness=5.0)
    assert progress._diameter == 60.0
    assert progress._thickness == 5.0

    # Start and stop animation timer
    progress.start()
    assert progress._timer.isActive()
    progress.stop()
    assert not progress._timer.isActive()

    # Verify paintEvent executes without exception
    img = QImage(100, 100, QImage.Format.Format_ARGB32)
    img.fill(0)
    painter = QPainter(img)
    progress.render(painter)
    painter.end()


def test_signature_loading_overlay_lifecycle(qapp):
    """Verify overlay show_over, update_status, and finish lifecycle."""
    window = QWidget()
    window.resize(600, 400)
    window.show()

    overlay = SignatureLoadingOverlay(window)
    assert overlay._phase == SignatureLoadingOverlay.PHASE_HIDDEN

    overlay.show_over(window, title="Step 6 Test", status="Rendering chart…", min_display_ms=50.0)
    assert overlay.isVisible()
    assert overlay._phase in (SignatureLoadingOverlay.PHASE_ENTERING, SignatureLoadingOverlay.PHASE_RUNNING)
    assert overlay._title_text == "Step 6 Test"
    assert overlay._status_text == "Rendering chart…"

    overlay.update_status("Finalizing…")
    assert overlay._status_text == "Finalizing…"

    # Force finish immediately
    overlay.finish(force=True)
    assert overlay._phase == SignatureLoadingOverlay.PHASE_HIDDEN
    assert not overlay.isVisible()


def test_signature_loading_overlay_tab_attachment(qapp):
    """Verify attaching loader to QTabWidget."""
    window = QWidget()
    tabs = QTabWidget(window)
    tabs.addTab(QLabel("Tab A"), "Overview")
    tabs.addTab(QLabel("Tab B"), "Diagnostics")

    overlay = SignatureLoadingOverlay.attach_to_tab_widget(
        tabs,
        parent_window=window,
        step_name="UPRSA",
    )
    assert overlay is not None

    # Change tab
    tabs.setCurrentIndex(1)
    # Cleanup
    overlay.finish(force=True)
