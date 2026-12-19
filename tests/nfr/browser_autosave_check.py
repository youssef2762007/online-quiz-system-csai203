"""NFR04 (reliability) in a real browser: answer + flag, wait for the 15 second autosave, reload the page,
then go offline and come back online. Needs playwright + chromium (see responsive_check.py).
Run from the project root:  python tests/nfr/browser_autosave_check.py"""
import os, subprocess, sys, time, requests, sqlite3
from playwright.sync_api import sync_playwright
ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__),"..","..")); SRC=ROOT+"/src"; DB=os.path.join(ROOT,"jscheck.db")
if os.path.exists(DB): os.remove(DB)
env=dict(os.environ, DATABASE_URL=f"sqlite:///{DB}", SECRET_KEY="x")
subprocess.run([sys.executable, SRC+"/seed.py"], env=env, check=True, stdout=subprocess.DEVNULL)
srv=subprocess.Popen([sys.executable,"-m","gunicorn","--chdir",SRC,"--bind","127.0.0.1:5057","--log-level","warning","app:create_app()"],env=env)
try:
    for _ in range(30):
        try: requests.get("http://127.0.0.1:5057/login",timeout=2); break
        except Exception: time.sleep(.5)
    with sync_playwright() as p:
        b=p.chromium.launch(); pg=b.new_page()
        pg.goto("http://127.0.0.1:5057/login")
        pg.fill("input[name=email]","s-youssef.taha13@zewailcity.edu.eg"); pg.fill("input[name=password]","Password123"); pg.click("button[type=submit]")
        pg.goto("http://127.0.0.1:5057/course/1/quizzes"); pg.click("button:has-text('Start')"); pg.wait_for_load_state()
        pg.check("#q1B") if pg.locator("#q1B").count() else pg.locator(".qcard").first.locator("input[type=radio]").first.check()
        pg.locator(".flag-btn").nth(1).click()
        print("panel:", pg.locator(".panel-btn").all_inner_texts(), pg.inner_text("#countAnswered"))
        pg.wait_for_timeout(16500)
        print("status:", pg.inner_text("#saveStatus"))
        pg.reload()
        print("after reload checked:", pg.locator("input[type=radio]:checked").count(), "flag2:", pg.input_value("#flag-"+pg.locator(".qcard").nth(1).get_attribute("data-qid")))
        # offline
        pg.context.set_offline(True); pg.locator(".qcard").first.locator("input[type=radio]").nth(1).check(); pg.wait_for_timeout(16000)
        print("offline status:", pg.inner_text("#saveStatus"))
        pg.context.set_offline(False); pg.wait_for_timeout(1500)
        print("online status:", pg.inner_text("#saveStatus"))
        b.close()
finally:
    srv.terminate()
    if os.path.exists(DB): os.remove(DB)
