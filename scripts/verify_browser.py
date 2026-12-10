"""Check the standalone article in Chrome and optionally capture screenshots."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from markdown_it import MarkdownIt
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_article(page: Page) -> None:
    slider = page.locator("#slack")
    allowance = page.locator("#slack-value")
    slider.fill("11")
    expect(allowance).to_have_text("+0.11")
    slider.press("ArrowLeft")
    expect(allowance).to_have_text("+0.10")
    expect(page.locator("#readout")).to_contain_text(re.compile(r"\b0\.956\b"))

    page.locator("#scenario").select_option("victoria_up")
    expect(page.locator("#unattainable")).to_be_visible()


def check_default_scenario_labels(page: Page) -> None:
    page.locator("#scenario").select_option("base_2007")
    expect(page.locator("#slack-value")).to_have_text("+0.10")
    expect(page.locator("#readout")).to_contain_text("0.282 log points")

    finding = page.locator("#study-finding")
    expect(finding).to_contain_text("0.96 log points")
    expect(finding).to_contain_text(re.compile(r"default scenario.*January 2012", re.I))

    page.locator(".budget-detail summary").click()
    expect(page.locator("#budget-caption")).to_contain_text("January 2012")


def readme_preview() -> str:
    markdown = MarkdownIt("commonmark", {"html": True}).enable("table")
    body = markdown.render((ROOT / "README.md").read_text(encoding="utf-8"))
    base = ROOT.as_uri() + "/"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <base href="{base}"><title>scfrontier README</title>
    <style>body{{margin:0;color:#1f2328;background:#fff;font:16px/1.55 system-ui,sans-serif}}
    main{{max-width:920px;margin:auto;padding:34px 28px 70px}}img{{max-width:100%;height:auto}}
    h1,h2{{line-height:1.25;border-bottom:1px solid #d8dee4;padding-bottom:.3em}}
    h1{{font-size:31px}}h2{{font-size:23px}}a{{color:#0969da}}
    pre,code{{background:#f6f8fa}}pre{{padding:16px;overflow:auto}}
    table{{border-collapse:collapse}}td,th{{border:1px solid #d8dee4;padding:6px 13px}}</style>
    <main>{body}</main></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Directory for README, desktop and phone screenshots")
    args = parser.parse_args()
    article = ROOT / "docs/index.html"
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory() as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch_persistent_context(
            temp, channel="chrome", headless=True, viewport={"width": 1280, "height": 1450},
            args=["--disable-crash-reporter", "--disable-breakpad"],
        )
        browser.route(re.compile(r"^https?://"), lambda route: route.abort())
        page = browser.pages[0]
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(article.as_uri(), wait_until="load")
        expect(page.locator("#selected-point")).to_be_visible()
        if args.screenshots:
            page.screenshot(path=args.screenshots / "demo.png")

        check_article(page)
        check_default_scenario_labels(page)
        page.set_viewport_size({"width": 390, "height": 1250})
        page.reload(wait_until="load")
        expect(page.locator("#selected-point")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Article overflows at 390 px"
        assert not errors, errors
        print(
            "Chrome checks passed for the slider, keyboard, scenario switch, "
            "0.956 log-point cap, and 390 px layout."
        )

        if args.screenshots:
            page.screenshot(path=args.screenshots / "demo-mobile.png")
            preview = Path(temp) / "readme.html"
            preview.write_text(readme_preview(), encoding="utf-8")
            page.set_viewport_size({"width": 1280, "height": 1100})
            page.goto(preview.as_uri(), wait_until="load")
            page.screenshot(path=args.screenshots / "README.png")
        browser.close()


if __name__ == "__main__":
    main()
