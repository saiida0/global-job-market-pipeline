import pytest
import altair as alt
import pandas as pd

from dashboard import theme


def _relative_luminance(hex_color):
    channels = [
        int(hex_color[index : index + 2], 16) / 255
        for index in (1, 3, 5)
    ]
    linear = [
        channel / 12.92
        if channel <= 0.04045
        else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(foreground, background):
    luminances = sorted(
        (_relative_luminance(foreground), _relative_luminance(background)),
        reverse=True,
    )
    return (luminances[0] + 0.05) / (luminances[1] + 0.05)


def test_spacing_tokens_use_the_requested_scale_and_multiples_of_four():
    assert theme.SPACING_PX == (4, 8, 12, 16, 20, 24, 32, 40, 48, 64)
    assert all(value % 4 == 0 for value in theme.SPACING_PX)


@pytest.mark.parametrize(
    "foreground",
    [
        theme.TEXT_PRIMARY,
        theme.TEXT_SECONDARY,
        theme.TEXT_MUTED,
        theme.LINK_TEXT,
    ],
)
@pytest.mark.parametrize("background", [theme.SURFACE_PAGE, theme.SURFACE_CARD])
def test_text_tokens_meet_wcag_contrast_on_page_and_card(foreground, background):
    assert _contrast_ratio(foreground, background) >= 4.5


def test_dashboard_css_has_no_shadows_gradients_or_animation():
    css = theme.dashboard_css().casefold()

    for forbidden in ("box-shadow", "gradient", "animation", "transition"):
        assert forbidden not in css


def test_panels_have_one_transparent_hairline_frame_and_tables_have_no_frame():
    css = theme.dashboard_css()
    panel_rules = css.split(
        '[data-testid="stVerticalBlockBorderWrapper"] {', 1
    )[1].split("}", 1)[0]
    table_rules = css.split('[data-testid="stDataFrame"] {', 1)[1].split("}", 1)[0]

    assert f"background-color: {theme.PANEL_BACKGROUND};" in panel_rules
    assert (
        f"border: {theme.HAIRLINE_WIDTH_PX}px solid var(--hairline);" in panel_rules
    )
    assert f"border-radius: {theme.PANEL_RADIUS_PX}px;" in panel_rules
    assert f"padding: {theme.PANEL_PADDING_PX}px;" in panel_rules
    assert f"border: {theme.TABLE_OUTER_BORDER};" in table_rules
    assert f"border-radius: {theme.TABLE_RADIUS_PX}px;" in table_rules


def test_main_scroll_container_is_excluded_from_visible_focus_ring():
    css = theme.dashboard_css()

    assert '[data-testid="stMain"]:focus-visible' in css
    assert "outline: none;" in css
    assert ':focus-visible:not([data-testid="stMain"])' in css
    assert "outline: 2px solid var(--link-text);" in css


def test_system_font_stack_is_used_by_css():
    assert theme.FONT_STACK == (
        '"Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif'
    )
    css = theme.dashboard_css()
    assert f"font-family: {theme.FONT_STACK};" in css
    assert "color: var(--text-secondary);\n  font-size: 14px;\n  line-height: 20px;" in css


def test_altair_chart_style_sets_font_and_hairline_gridlines():
    chart = alt.Chart(pd.DataFrame({"value": [1]})).mark_bar().encode(
        x=alt.X("value:Q")
    )

    config = theme.style_chart(chart).to_dict()["config"]

    assert config["font"] == theme.FONT_STACK
    assert config["axis"]["gridColor"] == theme.HAIRLINE_COLOR
    assert config["axis"]["grid"] is True
    assert config["axis"]["labelFont"] == theme.FONT_STACK
    assert config["background"] == theme.CHART_BACKGROUND
    assert config["padding"] == theme.CHART_PADDING_PX


def test_chart_heading_uses_section_heading_and_formatted_sample_tag(monkeypatch):
    rendered = {}

    class FakeColumn:
        def header(self, title):
            rendered["title"] = title

        def markdown(self, markup, unsafe_allow_html=False):
            rendered["sample"] = markup
            rendered["unsafe_allow_html"] = unsafe_allow_html

    def fake_columns(widths, vertical_alignment):
        rendered["widths"] = widths
        rendered["vertical_alignment"] = vertical_alignment
        return FakeColumn(), FakeColumn()

    monkeypatch.setattr(theme.st, "columns", fake_columns)

    theme.render_chart_heading("Most demanded skills", 2233)

    assert rendered["title"] == "Most demanded skills"
    assert rendered["sample"] == '<div class="sample-tag">n = 2,233</div>'
    assert rendered["unsafe_allow_html"] is True


def test_heading_rules_override_streamlit_default_weight_and_line_height():
    css = theme.dashboard_css()

    assert '[data-testid="stHeading"] h1' in css
    assert '[data-testid="stHeading"] h2' in css
    assert '[data-testid="stHeading"] h3' in css
    assert "font-weight: 500 !important;" in css
    assert "line-height: 1.2 !important;" in css
    assert "h2, h3 { font-size: 20px; }" in css


def test_heading_anchor_actions_are_hidden():
    css = theme.dashboard_css()

    assert '[data-testid="stHeaderActionElements"]' in css
    assert "display: none !important;" in css


def test_sidebar_navigation_links_share_color_and_mark_active_surface():
    css = theme.dashboard_css()

    assert '[data-testid="stSidebarNavLink"]' in css
    assert '[data-testid="stSidebarNavLink"][aria-current="page"]' in css
    assert "background-color: var(--surface-raised) !important;" in css
    assert ".st-key-overview_latest_update" not in css
    assert ".st-key-pipeline_latest_run" not in css
