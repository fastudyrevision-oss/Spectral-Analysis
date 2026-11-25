# -*- coding: utf-8 -*-
"""
Theme consistency test:
Verifies that all GUI tabs and Matplotlib charts properly adapt to Dark and Light modes.
"""

import pytest
from PyQt6.QtWidgets import QApplication
from src.gui.theme import set_theme, is_dark, get_chart_bg, get_chart_axes_bg
from src.gui.main_window import SpectralAnalysisApp


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_theme_toggle_all_tabs(qapp):
    win = SpectralAnalysisApp()

    # App starts in dark mode
    assert win._dark_mode is True
    assert is_dark() is True
    assert get_chart_bg() == "#141519"
    assert get_chart_axes_bg() == "#2F3443"

    # All figures in dark mode should have chart_bg "#141519"
    for name, fig in [
        ("Step 1 raw", win.step1_tab.fig_raw),
        ("Step 2 fig", win.step2_tab.fig),
        ("Step 3 freq", win.step3_tab.freq_fig),
        ("Step 4 ranking", win.step4_tab.ranking_fig),
        ("UPRSA overview", win.uprsa_tab.fig_overview),
        ("Step 5 vc", win.step5_tab.vc_fig),
        ("Step 5 overlay", win.step5_tab.overlay_fig),
        ("Step 6 fig7", win.step6_tab.fig7),
    ]:
        bg = fig.get_facecolor()
        # Matplotlib get_facecolor returns RGBA float tuple; convert to hex
        r, g, b = int(bg[0] * 255), int(bg[1] * 255), int(bg[2] * 255)
        hex_color = f"#{r:02X}{g:02X}{b:02X}"
        assert hex_color == "#141519", f"{name} background in dark mode is {hex_color}, expected #141519"

    # Switch to Light Mode
    win._dark_mode = False
    win._apply_theme_work()

    assert is_dark() is False
    assert get_chart_bg() == "#FFFFFF"
    assert get_chart_axes_bg() == "#F4F5F8"

    # All figures in light mode should have chart_bg "#FFFFFF"
    for name, fig in [
        ("Step 1 raw", win.step1_tab.fig_raw),
        ("Step 2 fig", win.step2_tab.fig),
        ("Step 3 freq", win.step3_tab.freq_fig),
        ("Step 4 ranking", win.step4_tab.ranking_fig),
        ("UPRSA overview", win.uprsa_tab.fig_overview),
        ("UPRSA comparison", win.uprsa_tab.fig_comparison),
        ("UPRSA hist", win.uprsa_tab.fig_hist),
        ("UPRSA map", win.uprsa_tab.fig_map),
        ("UPRSA profiles", win.uprsa_tab.fig_profiles),
        ("Step 5 vc", win.step5_tab.vc_fig),
        ("Step 5 overlay", win.step5_tab.overlay_fig),
        ("Step 6 fig7", win.step6_tab.fig7),
        ("Step 6 fig11", win.step6_tab.fig11),
        ("Step 6 fig12", win.step6_tab.fig12),
        ("Step 6 fig14", win.step6_tab.fig14),
    ]:
        bg = fig.get_facecolor()
        r, g, b = int(bg[0] * 255), int(bg[1] * 255), int(bg[2] * 255)
        hex_color = f"#{r:02X}{g:02X}{b:02X}"
        assert hex_color == "#FFFFFF", f"{name} background in light mode is {hex_color}, expected #FFFFFF"

    # Verify UPRSA title is NOT light/white text in Light Mode
    title_style = win.uprsa_tab._title_label.styleSheet()
    assert "color: #000000" in title_style or "color: #1" in title_style, f"UPRSA title style: {title_style}"

    # Switch back to Dark Mode
    win._dark_mode = True
    win._apply_theme_work()

    assert is_dark() is True
    for name, fig in [
        ("UPRSA overview", win.uprsa_tab.fig_overview),
        ("Step 5 vc", win.step5_tab.vc_fig),
        ("Step 6 fig7", win.step6_tab.fig7),
    ]:
        bg = fig.get_facecolor()
        r, g, b = int(bg[0] * 255), int(bg[1] * 255), int(bg[2] * 255)
        hex_color = f"#{r:02X}{g:02X}{b:02X}"
        assert hex_color == "#141519", f"{name} background in dark mode is {hex_color}, expected #141519"


def test_collapsible_step_instructions_and_theme(qapp):
    """Verify every step hides descriptions under an icon, expands on click,
    adapts colours to Dark/Light theme, and stays independent across tabs."""
    set_theme("dark")
    try:
        win = SpectralAnalysisApp()

        step_tabs = [
            ("Step 1", win.step1_tab),
            ("Step 2", win.step2_tab),
            ("Step 3", win.step3_tab),
            ("Step 4", win.step4_tab),
            ("UPRSA", win.uprsa_tab),
            ("Step 5", win.step5_tab),
            ("Step 6", win.step6_tab),
        ]

        # 1. Collapsed by default on all steps
        for name, tab in step_tabs:
            assert not tab._header.is_expanded(), f"{name} should start collapsed"
            assert tab._instructions_label.isHidden(), f"{name} instructions should be hidden initially"
            assert tab._header.toggle_btn.isVisibleTo(tab._header), f"{name} icon button should be visible"

        # 2. Expand Step 1 via click — only Step 1 expands, others stay collapsed
        win.step1_tab._header.toggle_btn.click()
        assert win.step1_tab._header.is_expanded() is True
        assert not win.step1_tab._instructions_label.isHidden()
        for name, tab in step_tabs[1:]:
            assert not tab._header.is_expanded(), f"{name} should remain collapsed when Step 1 is toggled"
            assert tab._instructions_label.isHidden()

        # 3. Collapse Step 1 via second click
        win.step1_tab._header.toggle_btn.click()
        assert win.step1_tab._header.is_expanded() is False
        assert win.step1_tab._instructions_label.isHidden()

        # 4. Theme adaptation (Dark -> Light -> Dark)
        dark_btn_style = win.step2_tab._header.toggle_btn.styleSheet()
        dark_banner_style = win.step2_tab._instructions_label.styleSheet()
        assert "#2F3443" in dark_btn_style
        assert "#1A2030" in dark_banner_style

        set_theme("light")
        for name, tab in step_tabs:
            tab.apply_theme()
            light_btn_style = tab._header.toggle_btn.styleSheet()
            light_banner_style = tab._instructions_label.styleSheet()
            assert "#EDF0F5" in light_btn_style, f"{name} toggle btn did not switch to light theme"
            assert "#EEF4FF" in light_banner_style, f"{name} banner did not switch to light theme"

        set_theme("dark")
        for name, tab in step_tabs:
            tab.apply_theme()
            assert "#2F3443" in tab._header.toggle_btn.styleSheet()
            assert "#1A2030" in tab._instructions_label.styleSheet()
    finally:
        set_theme("dark")


def test_collapsible_parameters_sections_and_theme(qapp):
    """Verify Parameters / Advanced Settings sections on Steps 1-3 and 5 start
    collapsed, toggle on click without affecting parameter values or other tabs,
    and adapt their colours to Dark/Light theme."""
    set_theme("dark")
    try:
        win = SpectralAnalysisApp()

        param_tabs = [
            ("Step 1", win.step1_tab),
            ("Step 2", win.step2_tab),
            ("Step 3", win.step3_tab),
            ("Step 5", win.step5_tab),
        ]

        for name, tab in param_tabs:
            assert not tab._params_section.is_expanded(), f"{name} params should start collapsed"
            assert tab._params_section._body.isHidden(), f"{name} params body should be hidden initially"

        # Parameter values remain readable while collapsed
        assert win.step1_tab.lambda_control.value() > 0
        assert win.step2_tab.height_control.value() > 0
        assert win.step3_tab.tolerance_control.value() > 0
        assert win.step5_tab.window_spinbox.value() > 0

        # Expand Step 1 params only
        win.step1_tab._params_section.toggle_btn.click()
        assert win.step1_tab._params_section.is_expanded() is True
        assert not win.step1_tab._params_section._body.isHidden()
        for name, tab in param_tabs[1:]:
            assert not tab._params_section.is_expanded(), f"{name} params should remain collapsed"

        # Collapse Step 1 params
        win.step1_tab._params_section.toggle_btn.click()
        assert win.step1_tab._params_section.is_expanded() is False
        assert win.step1_tab._params_section._body.isHidden()

        # Theme switch Light -> Dark
        set_theme("light")
        for name, tab in param_tabs:
            tab.apply_theme()
            assert "#EDF0F5" in tab._params_section.toggle_btn.styleSheet(), (
                f"{name} params header did not switch to light theme"
            )

        set_theme("dark")
        for name, tab in param_tabs:
            tab.apply_theme()
            assert "#2F3443" in tab._params_section.toggle_btn.styleSheet(), (
                f"{name} params header did not switch back to dark theme"
            )
    finally:
        set_theme("dark")
