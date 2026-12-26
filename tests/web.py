"""Exercise the offline workbench. Optional --save DIR retains three exported Icarus kits."""

from pathlib import Path
import argparse
import os
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--save", type=Path)
parser.add_argument("--capture", action="store_true")
opt = parser.parse_args()
if opt.save:
    opt.save.mkdir(exist_ok=False)
with sync_playwright() as api:
    browser = api.chromium.launch(
        channel=os.environ.get("BROWSER_CHANNEL") or None, args=["--mute-audio"]
    )
    errors = []

    def open_page():
        tab = browser.new_page(offline=True, viewport={"width": 1420, "height": 1060})
        tab.set_default_timeout(10000)
        tab.on("pageerror", lambda exc: errors.append(str(exc)))
        tab.goto((root / "FirFold.html").as_uri())
        assert not errors, errors
        return tab

    page = open_page()

    def download(button):
        with page.expect_download() as got:
            page.click("#" + button)
        d = got.value
        return d.suggested_filename, d.path().read_bytes()

    def collect(index):
        page.click("#files")
        out = opt.save / str(index) if opt.save else None
        if out:
            out.mkdir()
        for id in ["rtl2", "tb", "vectors"]:
            name, body = download(id)
            if index == 0 and id != "vectors":
                assert body == (root / "example" / name).read_bytes(), name
            if out:
                (out / name).write_bytes(body)
        page.locator("#kit form button").click()

    expect(page.locator("#meters")).to_contain_text("60.36")
    assert page.locator("#sweep button").count() == 11
    expect(page.locator("#verdict")).to_contain_text("达标")
    if opt.capture:
        (root / "docs").mkdir(exist_ok=True)
        page.screenshot(path=root / "docs/workbench.png")
    name, body = download("audioFile")
    assert body == (root / "evidence/synthlab/filtered.wav").read_bytes(), name
    page.click("summary")
    assert download("csv")[1] == (root / "example/coefficients.csv").read_bytes()
    page.click("summary")
    collect(0)
    page.locator("#sweep button").first.click()
    expect(page.locator("#verdict")).to_contain_text("未达标")
    page.select_option("#sample", "8")
    page.select_option("#length", "43")
    collect(1)
    # Exercise the third export in a fresh session. Browsers may throttle
    # more than ten rapid downloads from one page, even with explicit clicks.
    page.close()
    page = open_page()
    page.select_option("#preset", "1")
    page.select_option("#sample", "24")
    page.locator("#sweep button").last.click()
    collect(2)
    page.select_option("#preset", "2")
    page.locator("#response").hover()
    expect(page.locator("#tip")).to_contain_text("Hz")
    page.click("#wet")
    expect(page.locator("#wet")).to_have_class("playing")
    page.click("#stop")
    page.click("#reset")
    expect(page.locator("#widthValue")).to_have_text("14 bit")
    for width in (360, 390, 520, 768, 1024, 1280):
        page.set_viewport_size({"width": width, "height": 1024})
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), width
        assert page.locator("#response").bounding_box()["height"] >= 200
    assert not errors, errors
    browser.close()
    print("WEB_PASS 3 RTL kits, bit-exact WAV, CSV, 11 widths, audio controls, 6 viewport sizes")
