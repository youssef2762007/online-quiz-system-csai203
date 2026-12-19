"""NFR05 (compatibility) / NFR03 (usability): opens the main pages in Chromium at the 4 screen widths of the SRS (360, 768, 1366, 1920),
checks that the page does not scroll sideways and takes screenshots (saved in docs/screenshots).
Needs:  pip install playwright && playwright install chromium
Run from the project root:  python tests/nfr/responsive_check.py
The script starts its own server with a temporary database filled by src/seed.py."""
import json
import os
import subprocess
import sys
import time

import requests
from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "src")
SHOTS = os.path.join(ROOT, "docs", "screenshots")
DB = os.path.join(ROOT, "responsive_check.db")
PORT = 5056
BASE = f"http://127.0.0.1:{PORT}"
WIDTHS = {"mobile-360": (360, 740), "tablet-768": (768, 1024), "desktop-1366": (1366, 768), "desktop-1920": (1920, 1080)}
PASSWORD = "Password123"


def login(page, email):
    page.goto(BASE + "/login")
    page.fill("input[name=email]", email)
    page.fill("input[name=password]", PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_load_state()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    if os.path.exists(DB):
        os.remove(DB)
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{DB}", SECRET_KEY="shots")
    subprocess.run([sys.executable, os.path.join(SRC, "seed.py")], env=env, check=True, stdout=subprocess.DEVNULL)
    import sqlite3
    con = sqlite3.connect(DB)
    con.execute("UPDATE quizzes SET max_attempts = 10")      # one attempt per screen size
    con.commit()
    con.close()
    server = subprocess.Popen([sys.executable, "-m", "gunicorn", "--chdir", SRC, "--bind", f"127.0.0.1:{PORT}",
                               "--log-level", "warning", "app:create_app()"], env=env)
    results = []
    try:
        for _ in range(40):
            try:
                requests.get(BASE + "/login", timeout=2)
                break
            except requests.RequestException:
                time.sleep(0.5)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name, (w, h) in WIDTHS.items():
                # --- student pages
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                shots = [("login", "/login")]
                page.goto(BASE + "/login")
                results.append(check(page, name, "login", w))
                page.screenshot(path=f"{SHOTS}/{name}-login.png")
                login(page, "s-youssef.taha13@zewailcity.edu.eg")
                page.goto(BASE + "/course/1/quizzes")
                results.append(check(page, name, "student quiz list", w))
                page.screenshot(path=f"{SHOTS}/{name}-student-quizzes.png")
                page.goto(BASE + "/course/1/quizzes")
                page.click("button:has-text('Start')") if page.locator("button:has-text('Start')").count() else None
                page.wait_for_load_state()
                if "/attempt/" in page.url:
                    page.click("label[for^='q1']") if page.locator("label[for^='q1']").count() else None
                    results.append(check(page, name, "attempt page", w))
                    page.screenshot(path=f"{SHOTS}/{name}-attempt.png")
                    page.once("dialog", lambda d: d.accept())
                    page.click("button:has-text('Submit quiz')")
                    page.wait_for_load_state()
                    results.append(check(page, name, "result page", w))
                    page.screenshot(path=f"{SHOTS}/{name}-result.png")
                ctx.close()
                # --- instructor pages
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                login(page, "m.sami@zewailcity.edu.eg")
                for label, url in [("instructor dashboard", "/dashboard"), ("question bank", "/bank"),
                                   ("quiz manage", "/course/1/quiz/1/manage"), ("gradebook", "/course/1/quiz/1/gradebook"),
                                   ("statistics", "/course/1/quiz/1/stats")]:
                    page.goto(BASE + url)
                    results.append(check(page, name, label, w))
                    page.screenshot(path=f"{SHOTS}/{name}-{label.replace(' ', '-')}.png")
                ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
        if os.path.exists(DB):
            os.remove(DB)
    bad = [r for r in results if r["sideways_scroll"]]
    summary = {"browser": "Chromium (Playwright)", "pages_checked": len(results), "pages_with_sideways_scroll": len(bad),
               "details": results}
    with open(os.path.join(ROOT, "docs", "responsive_check_result.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(f"{len(results)} page views checked, {len(bad)} with sideways scroll")
    for r in bad:
        print("  problem:", r)
    sys.exit(1 if bad else 0)


def check(page, size, label, width):
    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    return {"size": size, "page": label, "sideways_scroll": overflow > 1, "overflow_px": overflow}


if __name__ == "__main__":
    main()
