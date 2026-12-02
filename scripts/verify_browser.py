"""Exercise the standalone article in Chrome and optionally capture review images."""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import unquote, urljoin, urlsplit

from markdown_it import MarkdownIt
from playwright.sync_api import APIRequestContext, Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CAP_TEXT = re.compile(r"up to (\d+(?:\.\d+)?) log points")


class QuietStaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


def check_hosted_assets(request: APIRequestContext, site_root: Path, favicon: str) -> int:
    """Resolve Markdown evidence as if only the published directory existed."""
    handler = partial(QuietStaticHandler, directory=site_root)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            root_url = f"http://127.0.0.1:{server.server_port}/"
            icon = request.get(urljoin(root_url, favicon), timeout=6000, max_redirects=0)
            assert icon.ok, f"Hosted favicon returned HTTP {icon.status}"
            assert icon.headers.get("content-type", "").startswith("image/"), icon.headers
            method_url = urljoin(root_url, "method.md")
            pending = [method_url]
            visited: set[str] = set()
            failures = []
            direct_links = 0
            markdown = MarkdownIt()
            while pending:
                url = pending.pop()
                if url in visited:
                    continue
                visited.add(url)
                response = request.get(url, timeout=6000, max_redirects=0)
                if not response.ok:
                    failures.append(f"{urlsplit(url).path} → HTTP {response.status}")
                    continue
                if not urlsplit(url).path.endswith(".md"):
                    continue
                for group in markdown.parse(response.text()):
                    for token in group.children or []:
                        target = token.attrGet("href") if token.type == "link_open" else None
                        if not target or not urlsplit(target).path:
                            continue
                        parts = urlsplit(target)
                        if parts.scheme or parts.netloc:
                            continue
                        if url == method_url:
                            direct_links += 1
                        pending.append(urljoin(url, target).split("#", 1)[0])
            assert not failures, "Broken deployment links: " + "; ".join(failures)
            assert direct_links >= 4, "The derivation should include its four evidence links"
            return len(visited) - 1
        finally:
            server.shutdown()
            thread.join()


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


def derivation_prose(path: Path) -> str:
    """Ignore URLs rewritten for the standalone site when comparing the derivation."""
    return re.sub(r"\]\((?![a-zA-Z][a-zA-Z0-9+.-]*:|//)[^)\s]+\)", "](linked evidence)",
                  path.read_text(encoding="utf-8"))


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
                    readout: document.getElementById('readout').textContent,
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
                if radius > 0:
                    displayed_cap = CAP_TEXT.search(seen["readout"])
                    assert displayed_cap, seen["readout"]
                    assert 0 <= float(displayed_cap.group(1)) - radius <= 0.001000000001, (name, point["slack"])
                assert f"{point['pre_error']:.3f}" in seen["fit"]
                equation = re.fullmatch(r"(\S+) observed gap ([−+]) (\S+) spillover correction ≈ 0 log points\.",
                                        seen["equation"])
                assert equation, seen["equation"]
                gap, correction_sign, correction = equation.groups()
                assert abs(numeric_display(gap) - point["gap"]) <= 0.000501
                assert abs(numeric_display(correction_sign + correction) - point["correction"]) <= 0.000501
                expected = {donor: weight for donor, weight in point["weights"].items() if weight > 1e-10}
                assert {row[0] for row in seen["weights"]} == expected.keys()
                for donor, weight, shift in seen["weights"]:
                    assert weight.startswith("≈")
                    assert abs(numeric_display(weight.removesuffix("%")) / 100 - expected[donor]) <= 0.000051
                    actual_shift = point["spillover"].get(donor, 0)
                    assert shift.startswith("≈") == (actual_shift != 0)
                    assert abs(numeric_display(shift) - actual_shift) <= 0.000000501
            count += 1
    return count


def numeric_display(value: str) -> float:
    return float(value.removeprefix("≈").replace("−", "-"))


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
        favicon = page.locator("link[rel=icon]").get_attribute("href")
        assert favicon == "favicon.ico"
        hosted_links = check_hosted_assets(browser.request, article.parent, favicon)
        print(f"Hosted favicon and {hosted_links} derivation evidence assets returned HTTP 200 under the docs-only root.")
        assert page.locator("#scenario").input_value() == results["meta"]["default_scenario"]
        assert page.locator("#slack").get_attribute("aria-valuetext") is not None
        assert_no_horizontal_overflow(page)
        links = check_local_links(page, article, article.parent)
        assert derivation_prose(ROOT / "docs/method.md") == derivation_prose(ROOT / "paper/method.md")
        default = results["scenarios"][results["meta"]["default_scenario"]]
        point = next(row for row in default["frontier"] if row["slack"] == results["meta"]["default_slack"])
        finding = page.locator("#study-finding").inner_text()
        assert f"{point['radius']:.2f}" in finding and f"+{point['slack']:.2f}" in finding
        assert "zero counterfactual prediction error" in finding
        assert page.locator(".controls + #chart").is_visible(), "Chart is immediately after the controls"
        assert page.locator(".range-control").bounding_box()["y"] < page.locator("#chart").bounding_box()["y"]
        assert "fixed at zero" in page.locator("#plot-assumption").inner_text()
        assert page.locator("figure:has(figcaption) + #witness").is_visible()
        assert page.locator("table:has(#simulation-rows) caption").inner_text().startswith("Sign decisions under simulated")
        assert "wrong-sign rate" not in page.locator("#validation-rows").inner_text()
        assert "wrong-sign rate" in page.locator("#simulation-rows").inner_text()
        error_cases = results["diagnostics"]["counterfactual_error"]
        spatial = results["diagnostics"]["spatial_calibration"]
        calibration = page.locator("#spatial-calibration").inner_text()
        assert spatial["dominant_budget_market"] in calibration
        assert f"{spatial['leave_city_out_excluding_dominant_covered']} of {spatial['backtest_count']}" in calibration
        frozen = spatial["fixed_anchor_p90"]
        assert f"{frozen['vancouver_covered']} of {frozen['vancouver_count']}" in calibration
        assert f"{frozen['vancouver_budget']:.3f}" in calibration
        risk_cases = results["stress_simulation"]["risk_coverage_rows"]
        heldout = next(row for row in risk_cases if row["assumed_radius"] == 0.35
                       and row["target_coverage"] == 0.50 and row["method"] == "joint")
        heldout_text = page.locator("#simulation-rows tr", has_text="separate simulations").inner_text()
        assert f"{heldout['evaluation_coverage']:.1%}" in heldout_text
        assert f"{heldout['wrong_given_call']:.1%}" in heldout_text
        page.locator(".budget-detail summary").click()
        budget_readout = CAP_TEXT.search(page.locator("#budget-summary").inner_text())
        assert budget_readout and float(budget_readout.group(1)) >= error_cases["zero_spillover_budget"]
        budget_rows = page.locator("#budget-rows tr").all()
        assert len(budget_rows) == 3
        for element, case in zip(budget_rows, error_cases["rows"][:3], strict=True):
            shown_budget, shown_radius = map(numeric_display, element.locator("td").all_text_contents())
            assert abs(shown_budget - case["budget"]) <= 0.000501
            assert abs(shown_radius - case["radius"]) <= 0.000501
        page.locator(".budget-detail summary").click()
        if args.screenshots:
            page.screenshot(path=args.screenshots / "demo.png")
        # A positive threshold near the exact crossing must retain its magnitude and sign.
        near_crossing = next(
            row for row in results["scenarios"]["victoria_down"]["frontier"] if row["slack"] == 0.49
        )
        page.locator("#slack").fill("49")
        assert near_crossing["radius"] > 0
        near_crossing_readout = page.locator("#readout").inner_text()
        displayed_cap = CAP_TEXT.search(near_crossing_readout)
        assert displayed_cap and "decline" in near_crossing_readout, near_crossing_readout
        assert 0 <= float(displayed_cap.group(1)) - near_crossing["radius"] < 0.00001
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
        alternative = results["scenarios"]["base_2013"]["frontier"]
        default_index = next(i for i, row in enumerate(alternative) if row["slack"] == results["meta"]["default_slack"])
        page.locator("#slack").fill(str(default_index))
        readout = page.locator("#readout").inner_text()
        displayed = CAP_TEXT.search(readout)
        assert displayed is not None, readout
        displayed_cap = float(displayed.group(1))
        point = alternative[default_index]
        rounded_gap = point["gap"] - displayed_cap * point["weights"]["Victoria"]
        assert displayed_cap >= point["radius"], (readout, point["radius"], rounded_gap)
        assert rounded_gap <= 1e-10, rounded_gap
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
        print("Chrome article: verified sufficient rounded caps, the near-crossing and 2013 cases, and the shared chart scale.")
        print("Chrome article: prediction-error cases and downloadable derivation checked.")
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
