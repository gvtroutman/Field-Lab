"""Optional browser regression test. Install Playwright and Chromium before running."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import tempfile
import threading
from unittest.mock import patch
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cycle_review
import field as f
import qwxrk
import research_cycle
import study_book


def walkthrough(b, width):
    p=b.new_page(viewport={'width':width,'height':840})
    p.set_default_timeout(10000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    def check(name):
        print(name,width,p.evaluate('[document.documentElement.scrollWidth,document.body.dataset.space]'),errors,flush=True)
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert p.locator('body').get_attribute('data-space') == name
    def nav(key):
        if width<940:p.click('#menu')
        p.click(f'[data-space-link="{key}"]')
    p.goto(f'http://127.0.0.1:{f.port}/')
    p.wait_for_selector('#tryForecast:enabled')
    check('home')
    p.click('#tryForecast')
    p.wait_for_selector('body[data-space=research]')
    check('research')
    p.click('#pRun')
    p.wait_for_selector('body[data-space=analyze]')
    p.wait_for_selector('#phaseChart svg')
    check('analyze')
    if width > 1100:
        p.click('#studySteps [data-go=reproduce]')
    else:
        p.select_option('#stagePicker', 'reproduce')
    check('reproduce')
    assert p.inner_text('#workTitle') == 'Reproduce'
    assert p.is_visible('#comparisonPanel')
    nav('notebook')
    p.fill('#pEntry','Review the gap in cycle 33')
    nav('home')
    nav('notebook')
    assert p.input_value('#pEntry')=='Review the gap in cycle 33'
    p.click('#pAppend')
    p.wait_for_function("!document.querySelector('#pEntry').value")
    check('notebook')
    nav('publish')
    check('publish')
    with p.expect_download() as d:p.click('#pPackage')
    with ZipFile(d.value.path()) as archive:
        assert archive.namelist() and archive.testzip() is None
    nav('explore')
    p.fill('#searchStudies','TESS')
    check('explore')
    with p.expect_popup() as popup:
        p.click('#workExplore a[href="/community.html"]')
    board = popup.value
    board.set_default_timeout(6000)
    board.get_by_role("button", name="Geometry").click()
    board.locator("article:visible textarea").first.fill("Equal area")
    board.get_by_role("button", name="New proposal").click()
    board.get_by_role("button", name="Geometry").click()
    assert board.locator("article:visible textarea").first.input_value() == "Equal area"
    board.click("article:visible summary")
    assert "22" in board.inner_text("article:visible details")
    board.select_option("article:visible select", label="Match")
    for index in (1, 2):
        board.locator("article:visible textarea").nth(index).fill("Count shared faces")
    with board.expect_download() as draft:
        board.click("article:visible button")
    report = draft.value.path().read_text(encoding="utf8")
    assert "Equal area" in report and "cubes.qwxrk" in report and "Match" in report
    assert board.evaluate("document.documentElement.scrollWidth<=innerWidth")
    board.close()
    p.keyboard.press('Control+k')
    p.fill('#queryWork','Home')
    p.keyboard.press('Enter')
    p.wait_for_selector('#workHome')
    p.click('#workNew')
    p.click('#gCancel')
    p.click('#pFork')
    p.fill('#pQuestion','Unsaved research question')
    nav('explore')
    nav('home')
    assert p.inner_text('#openQuestion') == 'Unsaved research question'
    p.click('#returnProject')
    assert p.input_value('#pQuestion')=='Unsaved research question'
    nav('home')
    p.click('#firstLesson')
    p.wait_for_selector('#welcome')
    p.click('#wSkip')
    p.wait_for_selector('main')
    assert not errors,errors
    p.close()


def import_measurements(browser, width, paste):
    page = browser.new_page(viewport={"width": width, "height": 840})
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"http://127.0.0.1:{f.port}/#work/research")
    page.click("#pImport")
    if paste:
        page.select_option("#gMode", "paste")
        page.fill("#gPaste", "site\tpair\tA\tB\nLake\t01\t1\t\nLake\t01\t2\t4")
        page.fill("#gUnit", "mL")
        page.fill("#gSource", "Synthetic test data")
        page.click("#gNext")
        page.wait_for_selector("#gError:has-text('Records 1 and 2')")
        assert "measurement B" in page.inner_text("#gError")
        page.fill("#gPaste", "place\ttrial\tbefore\tafter\textra\nLake\t01\t1\t3\tPRIVATE")
    else:
        page.set_input_files("#gFile", {
            "name": "local.json", "mimeType": "application/json",
            "buffer": b'[{"place":"Lake","trial":"01","before":1,"after":3,"extra":"PRIVATE"}]'
        })
    page.click("#gMap")
    for index, field in enumerate(("place", "trial", "before", "after")):
        page.locator("#gColumns select").nth(index).select_option(field)
    page.fill("#gUnit", "mL")
    page.fill("#gSource", "Synthetic test data")
    page.click("#gNext")
    page.wait_for_selector("#gStats dd")
    assert page.locator("#gStats dd").all_text_contents() == ["1", "1", "1 to 1", "3 to 3"]
    assert page.eval_on_selector("#guide", "el => el.scrollWidth <= el.clientWidth")
    page.click("#gNext")
    page.wait_for_selector("body[data-space=analyze]")
    with page.expect_download() as download:
        page.locator("#workActions button", has_text="Save with result").click()
    raw = download.value.path().read_bytes()
    assert b"PRIVATE" not in raw and b"local.json" not in raw
    project = json.loads(raw)
    assert project["inputs"]["pairs"] == [["Lake", "01", 1, 3]]
    assert project["expected"]["mean_change"] == 2
    assert f.qwxrk.builtins().process(project, True)["status"] == "match"
    assert not errors, errors
    page.close()
    print("Import and replay passed", width, "paste" if paste else "file")


def worth_running(page):
    """Answer the four questions, including each warning and required answer."""
    page.click("#gNext")
    assert "mean change is greater than 5" in page.inner_text("#gClaim")
    page.click("#gNext")
    assert "Move the slider" in page.inner_text("#gError")
    page.fill("#gSure", "95")
    assert "almost certain" in page.inner_text("#gSureNote")
    page.fill("#gSure", "80")
    assert "about 16" in page.inner_text("#gSureNote")
    page.click("#gNext")
    page.select_option("#gActs", "no")
    assert "same action" in page.inner_text("#gActsNote") and page.is_hidden("#gRight")
    page.select_option("#gActs", "yes")
    page.fill("#gWrong", "")
    page.click("#gNext")
    assert "both actions" in page.inner_text("#gError")
    page.fill("#gWrong", "Collect more pairs at Lake.")
    page.click("#gNext")
    assert page.eval_on_selector("#guide", "el => el.scrollWidth <= el.clientWidth")
    page.click("#gNext")
    recap = page.inner_text("#gRecap")
    assert "80% that mean change > 5" in recap and "Worth checking" not in recap
    assert "If wrong: Collect more pairs at Lake." in recap
    assert recap.count("(unedited example)") == 2


def assistant(browser):
    page = browser.new_page(viewport={"width": 375, "height": 840})
    page.set_default_timeout(7000)
    calls, runs, errors = [], [], []
    def critique(route):
        calls.append(route.request.post_data_json)
        route.fulfill(json={"choices": [{"message": {"content": "Check site imbalance."}}]},
                      headers={"Access-Control-Allow-Origin": "*"})
    page.route("https://model.invalid/v1/chat/completions", critique)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: runs.append(r.post_data_json)
            if "/project-record/" in r.url or "/project-run" in r.url else None)
    page.goto(f"http://127.0.0.1:{f.port}/#work/research")
    page.click("#pAssistant")
    page.fill("#gIdea", "Compare paired measurements at two sites")
    page.click("#gSuggest")
    assert "paired" in page.inner_text("#gReason")
    page.click("#gPaired")
    page.fill("#gPrediction", "The mean increase is more than 5 mL.")
    page.fill("#gTarget", "5")
    page.once("dialog", lambda d: d.accept())
    page.click("#gDraftPrediction")
    assert "greater than 5" in page.input_value("#gPrediction")
    worth_running(page)
    page.click("#gPlan summary")
    page.fill("#gEndpoint", "https://model.invalid/v1/chat/completions")
    page.fill("#gModel", "test-model")
    page.fill("#gToken", "dummy-token")
    page.once("dialog", lambda d: d.accept())
    page.click("#gCritique")
    page.wait_for_selector("#gFeedback:has-text('imbalance')")
    assert len(calls) == 1 and "Hill" not in json.dumps(calls)
    page.click("#gNext")
    page.wait_for_selector("#gAudit:visible")
    assert not runs and "mean change > 5" in page.inner_text("#gAudit")
    assert "Distinguishing test" in page.inner_text("#gAudit")
    assert "excluding each site" in page.inner_text("#gEvidence")
    with page.expect_download() as download:
        page.click("#gDownload")
    brief = json.loads(download.value.path().read_bytes())
    assert brief["fingerprint"] in page.inner_text("#gAudit")
    assert "dummy-token" not in json.dumps(brief) and not runs
    page.click("#gBack")
    page.click("#gNext")
    page.get_by_text("Approve and run once", exact=True).click()
    page.wait_for_selector("#pConclusion:visible")
    assert len(runs) == 1 and "dummy-token" not in json.dumps(runs)
    assert "test-model" in runs[0]["notes"]
    assert "Confidence: 80% that mean change > 5" in runs[0]["notes"]
    conclusion = page.input_value("#pConclusion")
    assert "not met" in conclusion and "80% chance. That is a surprise" in conclusion
    assert "Your plan for this outcome: Collect more pairs at Lake." in conclusion
    page.click("#pFollow")
    assert page.input_value("#cBudget") == "3" and len(runs) == 1
    assert not page.inner_text("#cProgress")
    page.evaluate("window.labSpace.go('analyze')")
    page.fill("#pConclusion", "Two mL fell short of the threshold.")
    page.click("#pToNote")
    assert page.input_value("#pEntryKind") == "Conclusion"
    assert page.input_value("#pEntry").startswith("Two mL")
    page.click("#pAppend")
    page.wait_for_function("!document.querySelector('#pEntry').value")
    page.fill("#cBudget", "2")
    for step in (1, 2):
        page.click("#cStep")
        page.wait_for_selector(f"#cProgress:has-text('{step} / 2')")
        if step == 1:
            page.click("#cReasoning summary")
            assert "Decision rule" in page.inner_text("#cReasons")
            page.fill("#cRationale", "Check sensitivity before interpreting the mean.")
        else:
            assert page.is_hidden("#cNote")
    assert not errors and len(runs) == 1
    page.close()
    print("Assistant approval, mock critique and notebook passed")

    for key in ("paired", "rain", "grid", "cubes", "simulation", "transit"):
        page = browser.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"http://127.0.0.1:{f.port}/#work/research")
        page.click("#pAssistant")
        page.click(f'[data-method="{key}"]')
        page.click("#gNext")
        if key == "rain":
            # Warnings advise and never block.
            page.fill("#gSure", "100")
            page.click("#gNext")
            page.select_option("#gActs", "no")
            page.click("#gNext")
        page.click("#gSkip")
        assert page.locator("#gRecap .g-flag").count() == (2 if key == "rain" else 0)
        assert "not answered" in page.inner_text("#gRecap")
        page.click("#gNext")
        page.wait_for_selector("#gRecord:visible")
        page.uncheck("#gRecord")
        page.click("#gNext")
        page.wait_for_selector("#pConclusion:visible", timeout=15000)
        assert "criterion" in page.input_value("#pConclusion"), key
        assert page.is_hidden("#pToNote")
        assert not errors, errors
        print("Offline plan passed", key, flush=True)
        page.close()


def participation(browser):
    page = browser.new_page(viewport={"width": 320, "height": 800})
    page.set_default_timeout(8000)
    page.goto((Path(__file__).resolve().parents[1]/"community.html").as_uri())
    for title in ("Thermal design", "Rain capture", "TESS timing", "Plugin lab"):
        page.get_by_role("button", name=title, exact=True).click()
        assert page.locator("article:visible code").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.select_option("#path", "7")
    page.fill("article:visible input[required]", "Can runoff improve?")
    for field in page.locator("article:visible textarea").all():
        field.fill("Private test <img src=x> with controls")
    with page.expect_download() as draft:
        page.click("article:visible button")
    raw = draft.value.path().read_bytes()
    assert b"Can runoff improve?" in raw
    page.select_option("#path", "8")
    page.set_input_files("article:visible input[type=file]", draft.value.path())
    page.wait_for_selector("article:visible pre:has-text('Private test')")
    assert not page.locator("article img").count()
    for field in page.locator("article:visible textarea").all():
        field.fill("Check the source")
    with page.expect_download() as review:
        page.click("article:visible button")
    text = review.value.path().read_text(encoding="utf8")
    assert sha256(raw).hexdigest() in text and "Private test" not in text
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.close()
    print("Offline challenges, proposal and review passed", flush=True)


def physical(browser):
    from test_physical_study import sample
    page = browser.new_page(viewport={"width": 375, "height": 840})
    page.set_default_timeout(15000)
    page.goto(f"http://127.0.0.1:{f.port}/physical")
    page.select_option("#study", "water")
    for key in ("team", "condition", "fixture"):
        page.fill("#"+key, "Synthetic fixture")
    for box in page.locator(".sensor").all():
        for field, value in zip(box.locator("input").all(), ["test", "mock", "2025-01-01", "0", ".01"]):
            field.fill(value)
    page.click("#setup button")
    with page.expect_download() as download:
        page.click("#save")
    plan = json.loads(download.value.path().read_bytes())
    page.reload()
    page.set_input_files("#load", download.value.path())
    page.wait_for_selector("#plan:visible")
    page.set_input_files("#raw", dict(name="fixture.csv", mimeType="text/csv", buffer=sample(plan).encode()))
    page.click("#run")
    page.wait_for_selector("#decision:has-text('6 / 6')")
    with page.expect_download() as saved:
        page.click("#export")
    page.reload()
    page.set_input_files("#replay", saved.value.path())
    page.wait_for_selector("#summary:has-text('10.00 percentage points')")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.close()
    print("Physical plan, sensor import and evidence replay passed", flush=True)


def first_studies(browser):
    for key in ("paired-outlier", "rain", "forecast", "cubes", "ribs"):
        page = browser.new_page(viewport={"width": 320, "height": 800})
        errors, runs = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: runs.append(r.url)
                if "/project-record/" in r.url or "/project-run" in r.url else None)
        page.set_default_timeout(15000)
        page.goto(f"http://127.0.0.1:{f.port}/")
        page.select_option("#discipline", key)
        page.click("#lessonButtons button:first-child:enabled")
        page.wait_for_selector("body[data-space=research]")
        assert not runs
        if key == "rain":
            page.uncheck("#pRecord")
        page.click("#lessonButtons button:first-child:enabled")
        page.wait_for_selector("#lessonChart .measure")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert len(runs) == 1
        assert ("Saved in" in page.inner_text("#lessonProgress")) == (key != "rain")
        with page.expect_download() as saved:
            page.click("#lessonButtons button:first-child:enabled")
        project = json.loads(saved.value.path().read_bytes())
        page.click("#lessonButtons button:nth-child(2)")
        page.wait_for_selector("body[data-space=reproduce]")
        assert json.loads(page.inner_text("#comparisonBase")) == project["expected"]
        assert json.loads(page.inner_text("#comparisonObserved")) == project["expected"]
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.click("#workActions button:first-child:enabled")
        page.wait_for_function("!document.querySelector('#pRun').disabled")
        assert len(runs) == 2 and not errors, (key, errors)
        assert "Matched" in page.inner_text("#workState")
        assert page.is_hidden("#runProgress")
        if key == "cubes":
            project["expected"]["A"]["area"] = 99
            page.set_input_files("#pFile", dict(name="changed.qwxrk", mimeType="application/json",
                                                buffer=json.dumps(project).encode()))
            page.wait_for_selector("#comparisonBase:has-text('99')")
            page.click("#workActions button:first-child:enabled")
            page.wait_for_selector("#workState:has-text('/A/area')")
            assert json.loads(page.inner_text("#comparisonObserved"))["A"]["area"] == 22
            assert json.loads(page.inner_text("#comparisonBase"))["A"]["area"] == 99
        page.reload()
        page.wait_for_selector("#workActions button")
        assert page.is_hidden("#comparisonPanel")
        page.goto(f"http://127.0.0.1:{f.port}/#work/home")
        page.wait_for_selector("#discipline")
        assert page.input_value("#discipline") == key
        page.close()
        print("First study and reproduction passed", key, flush=True)


def conflicted_cycle(browser, folder):
    """A known disagreement must halt automatic approval until it is explained."""
    books, registry = study_book.Books(folder), qwxrk.builtins()
    base = registry.plugins["rain@1"].template()
    recorded = books.run("new", registry, base)
    capture = recorded["result"]["capture_basis_points"]
    choice, _ = research_cycle.propose(base, dict(target=6000, trials=[[base["inputs"]["capacity"], capture]]))
    bad = dict(cycle_review.candidate(base, choice), expected={"wrong": 0})
    assert books.run("new", registry, bad)["status"] == "mismatch"
    page = browser.new_page(viewport={"width": 375, "height": 840})
    page.set_default_timeout(10000)
    errors, steps = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: steps.append(r.post_data_json) if "/project-cycle" in r.url else None)
    page.goto(f"http://127.0.0.1:{f.port}/#work/notebook")
    page.wait_for_selector("#pBooks option", state="attached")
    page.select_option("#pBooks", recorded["book"])
    page.click("#pResume")
    page.wait_for_selector("#cAuto:enabled")
    page.fill("#cBudget", "8")
    page.click("#cAuto")
    page.wait_for_selector("#cWarning:visible")
    page.wait_for_selector("#cStep:enabled")
    assert len(steps) == 1 and page.is_hidden("#cAuto")
    assert "1 / 8" in page.inner_text("#cProgress")
    page.click("#cStep")
    page.wait_for_selector("#pStatus:has-text('explain why')", state="attached")
    page.wait_for_selector("#cStep:enabled")
    assert "1 / 8" in page.inner_text("#cProgress")
    page.fill("#cRationale", "The earlier expected value used the wrong field.")
    page.click("#cStep")
    page.wait_for_selector("#cProgress:has-text('2 / 8')")
    page.wait_for_selector("#cAuto:enabled")
    assert page.is_hidden("#cWarning") and not page.input_value("#cRationale")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth") and not errors
    page.close()
    print("Conflicting history paused the cycle until explained", flush=True)


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        root = Path(folder)
        f.init(root)
        f.science = f.observatory.Observatory(root)
        # Keep report generation and literature fetching out of this local UI test.
        with patch.object(f.desk.Desk, "schedule", lambda self: None):
            f.reports = f.desk.Desk(root)
        f.tools = f.workshop.Workshop(f.db, f.lock, root)
        f.history = f.historical.History(root)
        with f.ThreadingHTTPServer(("127.0.0.1", 0), f.Handler) as server:
            server.director = f.question_director.Director(root, f.question_slot)
            f.port = server.server_port
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with pw.chromium.launch() as browser:
                    first_studies(browser)
                    participation(browser)
                    physical(browser)
                    assistant(browser)
                    conflicted_cycle(browser, f.projects.journal.path.parent)
                    import_measurements(browser, 320, True)
                    import_measurements(browser, 1320, False)
                    for width in (1320, 768, 375, 320):
                        walkthrough(browser, width)
            finally:
                server.shutdown()
                f.db.close()


if __name__ == "__main__":
    main()
