"""The report is a deliverable, so it gets tested like one."""

from __future__ import annotations

import re

import pytest

from costtoserve import engine, report, sensitivity


@pytest.fixture
def page(orders, customers, config) -> str:
    result = engine.run(orders, customers, config)
    rows, base, meta = sensitivity.tornado(orders, customers, config)
    return report.build(result, rows, base, meta)


def test_report_is_self_contained(page):
    """No CDN, no external fonts, no runtime fetch -- it has to open from a file
    share, an email attachment or an air-gapped laptop."""
    assert "<!DOCTYPE html>" in page
    for forbidden in ("http://", "https://", "//cdn", "fetch(", "XMLHttpRequest"):
        assert forbidden not in page, f"report reaches outside itself: {forbidden}"


def test_every_chart_has_a_table_view(page):
    chart_ids = set(re.findall(r'data-toggles="([\w-]+)"', page))
    assert chart_ids, "no table toggles found"
    for table_id in chart_ids:
        assert f'id="{table_id}"' in page


def test_charts_carry_accessible_names(page):
    svgs = re.findall(r"<svg[^>]*>", page)
    assert len(svgs) >= 4
    for svg in svgs:
        assert 'role="img"' in svg and "aria-label=" in svg


def test_no_unrendered_placeholders(page):
    assert "{" not in page.split("<style>")[0]
    assert "nan" not in page.lower().replace("finance", "")
    assert "None" not in re.sub(r"<script.*?</script>", "", page, flags=re.S)


def test_headline_figures_appear_in_the_prose(orders, customers, config, page):
    """The narrative is interpolated from the model, so it cannot drift."""
    result = engine.run(orders, customers, config)
    assert f"{len(result.customers)} customers" in page
    assert "of profit is created and then given back" in page


def test_dark_mode_is_declared_under_both_scopes(page):
    assert "prefers-color-scheme: dark" in page
    assert ':root[data-theme="dark"]' in page


def test_long_row_labels_are_shortened_not_clipped():
    """A label that bleeds outside the plot is an anti-pattern; the full text
    stays in the table view."""
    from costtoserve.charts import _fit

    assert _fit("short", 10) == "short"
    assert _fit("a" * 40, 10) == "a" * 9 + "…"
    assert len(_fit("a" * 40, 10)) == 10
