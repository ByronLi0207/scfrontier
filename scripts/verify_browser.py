"""Exercise the standalone article in Chrome and optionally capture review images."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_local_links(page: Page, page_path: Path, root: Path) -> int:
    links = page.locator("a[href], img[src], script[src], link[href]").evaluate_all(
        "nodes => nodes.map(node => node.getAttribute('href') ?? node.getAttribute('src'))"
    )
    count = 0
    for link in links:
        target = urlsplit(link)
        if target.scheme or target.netloc:
            continue
        if target.path:
            resolved = (page_path.parent / unquote(target.path)).resolve()
            assert resolved.is_relative_to(root), f"Link escapes its document root: {link}"
            assert resolved.exists(), f"Broken local link: {link}"
        elif target.fragment:
            assert page.evaluate("name => Boolean(document.getElementById(name))", unquote(target.fragment)), link
        count += 1
    return count


def assert_no_horizontal_overflow(page: Page) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def check_grid(page: Page, results: dict) -> int:
    recorded = page.evaluate("""() => {
        const scenario = document.getElementById('scenario');
        const slack = document.getElementById('slack');
        const snapshots = {};
        for (const option of scenario.options) {
            scenario.value = option.value;
            scenario.dispatchEvent(new Event('change'));
            snapshots[option.value] = [];
            for (let i = +slack.min; i <= +slack.max; i++) {
                slack.value = i;
                slack.dispatchEvent(new Event('input'));
                const point = document.getElementById('selected-point');
                snapshots[option.value].push({
                    radius: point ? Number(point.getAttribute('data-radius')) : null,
                    slack: document.getElementById('slack-value').textContent,
                    witness: !document.getElementById('witness').hidden,
                    unavailable: !document.getElementById('unattainable').hidden,
                    equation: document.getElementById('equation').textContent,
                    fit: document.getElementById('witness-fit').textContent,
                    weights: Array.from(document.querySelectorAll('#weights tr'),
                        row => Array.from(row.cells, cell => cell.textContent)),
                });
            }
        }
        return snapshots;
    }""")
    assert recorded.keys() == results["scenarios"].keys()
    count = 0
    for name, scenario in results["scenarios"].items():
        for seen, point in zip(recorded[name], scenario["frontier"], strict=True):
            radius = point["radius"]
            assert seen["radius"] == radius, (name, point["slack"], seen["radius"], radius)
            assert seen["slack"] == f"+{point['slack']:.2f}"
            assert seen["witness"] == (radius is not None)
            assert seen["unavailable"] == (radius is None)
            if radius is not None:
                assert f"{point['pre_error']:.3f}" in seen["fit"]
                correction_sign = "−" if point["correction"] < -1e-9 else "+"
                assert seen["equation"] == (
                    f"{signed_display(point['gap'])} observed gap {correction_sign} "
                    f"{abs(point['correction']):.3f} spillover correction = 0.000 log points."
                )
                expected = {donor: weight for donor, weight in point["weights"].items() if weight > 1e-10}
                assert {row[0] for row in seen["weights"]} == expected.keys()
                for donor, weight, shift in seen["weights"]:
                    assert abs(float(weight.removesuffix("%")) / 100 - expected[donor]) <= 0.000051
                    assert abs(float(shift.replace("−", "-")) - point["spillover"].get(donor, 0)) <= 0.000501
            count += 1
    return count


def signed_display(value: float) -> str:
    magnitude = f"{abs(value):.3f}"
    return magnitude if float(magnitude) == 0 else ("−" if value < 0 else "+") + magnitude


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
    results = json.loads((ROOT / "validation/results.json").read_text(encoding="utf-8"))
    article = ROOT / "docs/index.html"
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=cache) as temp, sync_playwright() as playwright:
        browser = playwright.chromium.launch_persistent_context(
            temp, channel="chrome", headless=True, viewport={"width": 1280, "height": 1450},
            args=["--disable-crash-reporter", "--disable-breakpad"],
        )
        browser.route("http://**/*", lambda route: route.abort())
        browser.route("https://**/*", lambda route: route.abort())
        page = browser.pages[0]
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(article.as_uri(), wait_until="load")
        page.locator("#selected-point").wait_for()
        assert page.locator("#scenario").input_value() == results["meta"]["default_scenario"]
        assert page.locator("#slack").get_attribute("aria-valuetext") is not None
        assert_no_horizontal_overflow(page)
        links = check_local_links(page, article, article.parent)
        if args.screenshots:
            page.screenshot(path=args.screenshots / "demo.png")
        # A positive threshold near the exact crossing must retain its magnitude and sign.
        near_crossing = next(
            row for row in results["scenarios"]["victoria_down"]["frontier"] if row["slack"] == 0.49
        )
        page.locator("#slack").fill("49")
        assert near_crossing["radius"] > 0
        near_crossing_readout = page.locator("#readout").inner_text()
        expected_shift = f"−{near_crossing['radius']:.2g} log points"
        assert expected_shift in near_crossing_readout, near_crossing_readout
        page.locator("#slack").press("Home")
        assert page.locator("#slack-value").inner_text() == "+0.00"
        page.locator("#slack").press("End")
        assert "zero spillover" in page.locator("#readout").inner_text()
        y_max = float(page.locator("#chart").get_attribute("data-y-max"))
        assert y_max >= max(
            row["radius"] or 0
            for scenario in results["scenarios"].values()
            for row in scenario["frontier"]
        )
        page.locator("#scenario").select_option("base_2013")
        assert float(page.locator("#chart").get_attribute("data-y-max")) == y_max
        if common := results["comparisons"].get("common_fit_cap"):
            assert "changes the index anchor" in page.locator("#common-fit").inner_text()
            page.locator("#scenario").select_option("victoria_excluded")
            common_fit = page.locator("#common-fit").inner_text()
            assert f"{common['cap']:.3f}" in common_fit and "no weights fit" in common_fit
            excluded = next(row for row in common["rows"] if row["scenario"] == "victoria_excluded")
            assert f"{excluded['fit_error']:.3f}" in common_fit
            print("Chrome article: common absolute fit cap checked across donor and anchor changes.")
        page.locator("#scenario").select_option("victoria_up")
        page.locator("#slack").press("Home")
        assert page.locator("#unattainable").is_visible()
        count = check_grid(page, results)
        assert not errors, errors
        print(f"Chrome article: {count} selections match Python results, including every displayed witness.")
        print("Chrome article: small positive threshold and shared chart scale checked.")
        print(f"Chrome article: {links} local assets/links resolve. No script errors. Keyboard, standalone file, and desktop width checked.")

        page.set_viewport_size({"width": 390, "height": 1250})
        page.reload(wait_until="load")
        page.locator("#selected-point").wait_for()
        assert_no_horizontal_overflow(page)
        if args.screenshots:
            page.screenshot(path=args.screenshots / "demo-mobile.png")
        print("Chrome article: no horizontal overflow at 390 px.")

        if args.screenshots:
            # The temporary preview resolves its assets from the repository root.
            preview = Path(temp) / "readme.html"
            preview.write_text(readme_preview(), encoding="utf-8")
            page.set_viewport_size({"width": 1280, "height": 1100})
            page.goto(preview.as_uri(), wait_until="load")
            assert page.locator("main img").first.evaluate("image => image.complete && image.naturalWidth > 0")
            links = check_local_links(page, ROOT / "README.md", ROOT)
            assert_no_horizontal_overflow(page)
            page.screenshot(path=args.screenshots / "README.png")
            print(f"Chrome README: lead figure loaded and {links} local links/assets resolve.")
        browser.close()


if __name__ == "__main__":
    main()
