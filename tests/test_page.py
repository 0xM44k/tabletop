"""Browser tests for the generated facilitator page (headless Chrome/Chromium via Playwright).

Skipped automatically when Playwright or a browser is not available, so the
rest of the suite still runs with the standard library only. Set
TABLETOP_CHROME to a browser executable to override discovery.
"""
import json, os, shutil, sys, tempfile, unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from tabletop.generate import build, load_catalog
from tabletop.model import load_model
from tabletop.output import to_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:               # pragma: no cover
    sync_playwright = None


def find_browser():
    env = os.environ.get("TABLETOP_CHROME")
    if env and os.path.exists(env):
        return env
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        path = shutil.which(name)
        if path:
            return path
    return None


REQUIRED = os.environ.get("TABLETOP_REQUIRE_BROWSER") == "1"   # set in CI so these cannot be skipped silently


@unittest.skipIf(sync_playwright is None and not REQUIRED, "playwright is not installed")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        exe = find_browser()
        try:
            cls.browser = cls.pw.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else cls.pw.chromium.launch()
        except Exception as e:                       # no usable browser
            cls.pw.stop()
            if REQUIRED:
                raise
            raise unittest.SkipTest(f"no usable browser: {str(e)[:80]}")
        cat = {s["id"]: s for s in load_catalog()}
        ex = build(load_model(os.path.join(ROOT, "examples", "acme.json")), cat["ransomware"], 1)
        cls.ex = ex
        cls.mapped = build(load_model(os.path.join(ROOT, "examples", "acme.json")), cat["ransomware"], 1, attack=True)
        cls.mapped_path = os.path.join(tempfile.mkdtemp(), "mapped.html")
        with open(cls.mapped_path, "w", encoding="utf-8") as fh:
            fh.write(to_html(cls.mapped))
        cls.path = os.path.join(tempfile.mkdtemp(), "ex.html")
        with open(cls.path, "w", encoding="utf-8") as fh:
            fh.write(to_html(ex))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def open(self, fake_clock=True, path=None):
        ctx = self.browser.new_context()
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("console", lambda m: self.errors.append(m.text) if m.type == "error" else None)
        if fake_clock:
            page.clock.install()
        self.fake_clock = fake_clock
        page.goto("file://" + (path or self.path))
        self.ready(page)
        return page

    def ready(self, page):
        """A page opened as a file starts shortly after it has loaded."""
        if self.fake_clock:
            page.clock.run_for(250)
        page.wait_for_function("() => window.__tabletop")

    def reload(self, page):
        page.reload()
        self.ready(page)

    def test_controls_wait_for_saved_state(self):
        ctx = self.browser.new_context()
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.clock.install()
        page.goto("file://" + self.path)
        ids = ("#start", "#next", "#floor", "#export", "#theme", "#clear", "#g-add")
        self.assertEqual([page.is_disabled(i) for i in ids], [True] * len(ids))
        page.fill("#g-title", "typed early")
        page.press("#g-title", "Enter")           # must not submit the form and reload the page
        self.assertEqual(page.input_value("#g-title"), "typed early")
        page.clock.run_for(250)
        self.assertEqual([page.is_disabled(i) for i in ids], [False] * len(ids))

    def add_gap(self, page, title, owner="", due=""):
        page.fill("#g-title", title)
        page.fill("#g-owner", owner)
        page.fill("#g-due", due)
        page.press("#g-title", "Enter")

    def test_summary_with_timing_decisions_and_gaps(self):
        page = self.open()
        page.click("#start")
        page.clock.run_for(65_000)
        page.click("#next")
        page.clock.run_for(125_000)
        page.click("#next")
        page.clock.run_for(30_000)
        page.fill("#n0", "Isolated the file server")
        page.fill("#d1", "Call outside counsel - Head of engineering - 10:15")
        self.add_gap(page, "No offline backup", "Alice", "2026-12-01")
        self.add_gap(page, "Nobody owns comms", "alice")
        self.add_gap(page, "Unclear authority")
        s = page.evaluate("window.__tabletop.summary()")
        self.assertEqual((s["elapsed"], s["revealed"], s["total"]), (220, 2, len(self.ex["injects"])))
        r0, r1 = s["rows"]
        self.assertEqual((r0["at"], r0["spent"], r0["notes"], r0["decision"]), (65, 125, True, False))
        self.assertEqual((r1["at"], r1["spent"], r1["notes"], r1["decision"]), (190, 30, False, True))
        self.assertEqual(s["noDecision"], [f"1. {self.ex['injects'][0]['title']}"])
        self.assertEqual((s["gaps"], s["unassigned"], s["noDue"]), (3, 1, 2))
        self.assertEqual(s["owners"], [{"name": "Alice", "count": 2}])            # case-insensitive grouping
        text = page.inner_text("#summary-body")
        self.assertIn("Injects revealed: 2 of", text)
        self.assertIn("01:05", text)
        self.assertIn("02:05", text)
        md = page.evaluate("window.__tabletop.md()")
        self.assertIn("## After-action summary", md)
        self.assertLess(md.index("## After-action summary"), md.index("## Injects"))
        self.assertIn("Gaps by owner: Alice 2", md)
        self.assertIn("| 1 |", md)
        self.assertEqual(self.errors, [])

    def test_visible_summary_updates_as_notes_and_decisions_are_typed(self):
        page = self.open()
        page.click("#next")
        cells = page.locator("#summary-body tbody tr").first.locator("td")
        self.assertEqual((cells.nth(4).inner_text(), cells.nth(5).inner_text()), ("none", "none"))
        page.fill("#n0", "something")
        self.assertEqual(cells.nth(4).inner_text(), "yes")
        page.fill("#d0", "a decision")
        self.assertEqual(cells.nth(5).inner_text(), "yes")
        self.assertIn("1 of 1", page.inner_text("#summary-body"))
        page.fill("#d0", "   ")
        self.assertEqual(cells.nth(5).inner_text(), "none")                     # whitespace is not a decision
        self.assertIn("(no decision recorded for: 1.", page.inner_text("#summary-body"))

    def test_untimed_when_the_clock_never_started(self):
        page = self.open()
        page.click("#next")
        s = page.evaluate("window.__tabletop.summary()")
        self.assertEqual((s["rows"][0]["at"], s["rows"][0]["spent"]), (None, None))
        self.assertIn("not timed", page.inner_text("#summary-body"))

    def test_empty_state(self):
        page = self.open()
        s = page.evaluate("window.__tabletop.summary()")
        self.assertEqual((s["revealed"], s["gaps"], s["rows"], s["noDecision"]), (0, 0, [], []))
        self.assertIn("Injects revealed: 0 of", page.inner_text("#summary-body"))
        self.assertEqual(self.errors, [])

    def test_reload_keeps_timing(self):
        page = self.open()
        page.click("#start")
        page.clock.run_for(20_000)
        page.click("#next")
        page.clock.run_for(10_000)
        page.click("#start")                      # pause: also saves
        self.reload(page)
        s = page.evaluate("window.__tabletop.summary()")
        self.assertEqual((s["revealed"], s["rows"][0]["at"]), (1, 20))
        self.assertEqual(self.errors, [])

    def test_state_saved_by_an_older_page_still_loads(self):
        page = self.open(fake_clock=False)
        key = f"tabletop:{self.ex['id']}:{self.ex['model']}"
        page.evaluate("([k]) => localStorage.setItem(k, JSON.stringify({revealed: 2, notes: {0: 'old note'}, decisions: {}, gaps: [{title: 'g', owner: '', due: ''}], elapsed: 300}))", [key])
        self.reload(page)
        s = page.evaluate("window.__tabletop.summary()")
        self.assertEqual((s["revealed"], s["rows"][0]["at"], s["gaps"]), (2, None, 1))
        self.assertTrue(s["rows"][0]["notes"])
        self.assertEqual(self.errors, [])
        # revealing one more inject now records its time
        page.click("#next")
        self.assertEqual(page.evaluate("window.__tabletop.summary().rows[2].at"), 300)

    def test_user_text_is_inert_and_pipes_do_not_break_markdown(self):
        page = self.open()
        self.add_gap(page, "x", "<img src=x onerror=window.__pwned=1>|bob", "soon")
        self.assertEqual(page.locator("#summary-body img").count(), 0)
        self.assertFalse(page.evaluate("!!window.__pwned"))
        self.assertIn("<img", page.inner_text("#summary-body"))
        md = page.evaluate("window.__tabletop.md()")
        line = [l for l in md.splitlines() if l.startswith("- Gaps by owner")][0]
        self.assertNotIn("|", line)
        self.assertEqual(self.errors, [])

    def test_clock_stays_correct_when_the_browser_slows_timers(self):
        page = self.open()
        page.click("#start")
        page.clock.fast_forward(600_000)          # ten minutes pass but the timer fires once, as in a background tab
        page.click("#next")
        self.assertEqual(page.evaluate("window.__tabletop.summary().rows[0].at"), 600)
        self.assertEqual(page.inner_text("#clock"), "10:00")

    def test_pausing_and_resuming_keeps_part_seconds_and_ignores_paused_time(self):
        page = self.open()
        for _ in range(4):
            page.click("#start"); page.clock.run_for(1_600); page.click("#start"); page.clock.run_for(60_000)
        self.assertEqual(page.evaluate("window.__tabletop.summary().elapsed"), 6)

    def test_reload_while_running_loses_no_time(self):
        page = self.open()
        page.click("#start")
        page.clock.fast_forward(37_500)
        self.reload(page)
        self.assertEqual(page.evaluate("window.__tabletop.summary().elapsed"), 37)
        self.assertEqual(page.inner_text("#start"), "Resume clock")

    def test_damaged_saved_state_does_not_break_the_page(self):
        page = self.open(fake_clock=False)
        key = f"tabletop:{self.ex['id']}:{self.ex['model']}"
        for bad in ('{"gaps": null, "notes": "x", "revealed": "2", "elapsed": -5}', '{"gaps": [null, 3, {"title": 7}], "notes": {"0": 9}, "revealed": 99}',
                    '[1, 2]', 'not json'):
            page.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, bad])
            self.reload(page)
            self.assertEqual(page.evaluate("typeof window.__tabletop.md()"), "string", bad)
        self.assertEqual(self.errors, [])

    def test_clear_while_the_clock_runs_leaves_nothing_saved(self):
        page = self.open(fake_clock=False)
        key = f"tabletop:{self.ex['id']}:{self.ex['model']}"
        page.once("dialog", lambda d: d.accept())
        page.click("#start")
        self.add_gap(page, "g")
        with page.expect_navigation():
            page.click("#clear")
        self.ready(page)
        self.assertIsNone(page.evaluate("([k]) => localStorage.getItem(k)", [key]))

    def test_closing_an_idle_second_tab_keeps_saved_notes(self):
        page = self.open(fake_clock=False)
        other = page.context.new_page(); other.goto("file://" + self.path); self.ready(other)
        page.click("#next"); page.fill("#n0", "kept")
        self.reload(other)
        self.reload(page)
        self.assertEqual(page.input_value("#n0"), "kept")

    def test_long_unbroken_text_does_not_widen_the_page(self):
        page = self.open()
        page.set_viewport_size({"width": 390, "height": 800})
        page.click("#next")
        self.add_gap(page, "https://example.com/" + "a" * 120, "b" * 60, "c" * 40)
        page.fill("#n0", "d" * 200)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)

    def speakers(self, page):
        return {s["name"]: (s["seconds"], s["where"]) for s in page.evaluate("window.__tabletop.summary().speakers")}

    def test_speaking_time_follows_the_clock_and_the_marked_person(self):
        page = self.open()
        first, second = self.ex["roles"][:2]
        page.select_option("#floor", "0")
        page.clock.run_for(30_000)                # clock not started: counts for nobody
        self.assertEqual(self.speakers(page), {})
        page.click("#start")
        page.clock.run_for(60_000)
        page.select_option("#floor", "1")
        page.clock.run_for(30_000)
        page.click("#next")
        page.clock.run_for(10_000)
        page.select_option("#floor", "-1")
        page.clock.run_for(20_000)
        page.select_option("#floor", "0")
        page.clock.run_for(5_000)
        page.click("#start")                      # pause
        page.clock.run_for(100_000)
        self.assertEqual(self.speakers(page), {first: (65, ["opening", "1"]), second: (40, ["opening", "1"])})
        s = page.evaluate("window.__tabletop.summary()")
        self.assertEqual((s["elapsed"], s["unmarked"]), (125, 20))
        self.assertEqual(s["silent"], self.ex["roles"][2:])
        text = page.inner_text("#summary-body")
        self.assertIn("Speaking time", page.inner_html("#summary-body"))
        self.assertIn("01:05", text)
        self.assertIn("00:20 of clock time had nobody marked", text)
        self.assertIn(f"| {second} | 00:40 | opening, 1 |", page.evaluate("window.__tabletop.md()"))
        self.assertEqual(self.errors, [])

    def test_speaking_time_survives_a_reload(self):
        page = self.open()
        page.click("#next")
        page.select_option("#floor", "1")
        page.click("#start")
        page.clock.run_for(40_000)
        page.click("#start")
        self.reload(page)
        self.assertEqual(self.speakers(page), {self.ex["roles"][1]: (40, ["1"])})
        self.assertEqual(page.input_value("#floor"), "1")
        page.click("#start")
        page.clock.run_for(10_000)
        self.assertEqual(self.speakers(page)[self.ex["roles"][1]][0], 50)
        self.assertEqual(self.errors, [])

    def test_no_speaking_table_when_nobody_was_marked(self):
        page = self.open()
        page.click("#start")
        page.clock.run_for(5_000)
        page.click("#next")
        self.assertNotIn("Speaking", page.inner_text("#summary-body"))
        self.assertNotIn("Participant", page.evaluate("window.__tabletop.md()"))

    def test_damaged_speaking_state_is_ignored(self):
        page = self.open(fake_clock=False)
        key = f"tabletop:{self.ex['id']}:{self.ex['model']}"
        for bad in ('{"floor": 99, "talk": [1]}', '{"floor": "0", "talk": {"99": {"0": 5}, "0": {"77": 5, "1": "x", "constructor": 3}}}', '{"talk": {"__proto__": {"0": 4}, "0": null}}'):
            page.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, bad])
            self.reload(page)
            self.assertEqual(self.speakers(page), {}, bad)
            self.assertEqual(page.input_value("#floor"), "-1", bad)
        self.assertEqual(self.errors, [])

    def test_technique_references_show_only_when_asked_for(self):
        page = self.open()
        self.assertEqual(page.locator(".refs").count(), 0)
        self.assertFalse(page.is_visible("#credit"))
        self.assertNotIn("ATT&CK", page.evaluate("window.__tabletop.md()"))
        page = self.open(path=self.mapped_path)
        page.click("#next")
        link = page.locator(".card:not(.hidden) .refs a").first
        self.assertEqual(link.get_attribute("href"), "https://attack.mitre.org/techniques/T1486/")
        self.assertEqual(link.inner_text(), "T1486 Data Encrypted for Impact")
        self.assertIn("The MITRE Corporation", page.inner_text("#credit"))
        md = page.evaluate("window.__tabletop.md()")
        self.assertIn("ATT&CK: [T1486](https://attack.mitre.org/techniques/T1486/)", md)
        self.assertIn("The MITRE Corporation", md)
        self.assertEqual(self.errors, [])

    def test_new_controls_do_not_widen_a_phone_screen(self):
        page = self.open(fake_clock=False, path=self.mapped_path)
        page.set_viewport_size({"width": 320, "height": 700})
        for _ in self.mapped["injects"]:
            page.click("#next")
        page.select_option("#floor", "0")
        page.click("#start")
        page.wait_for_timeout(1200)
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)

    def test_clear_resets_timing(self):
        page = self.open(fake_clock=False)
        page.once("dialog", lambda d: d.accept())
        page.click("#next")
        with page.expect_navigation():
            page.click("#clear")
        self.ready(page)
        self.assertEqual(page.evaluate("window.__tabletop.summary().revealed"), 0)
        self.assertEqual(page.evaluate("Object.keys(window.__tabletop.state().revealedAt).length"), 0)


if __name__ == "__main__":
    unittest.main()
