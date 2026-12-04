"""Waves program (packet/waves.py) and the DITM/Waves program selector."""
import datetime, json, os, re, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packet"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_packet as bp  # noqa: E402
import waves  # noqa: E402
import add_progsel  # noqa: E402


def story(i, title, date, url=None, en=3):
    return {"id": i, "title": title, "source": "Example", "published": date, "url": url or f"https://example.com/{i}",
            "tldr": "One. Two.", "riff": "Riff.", "hook": "Hook " + i, "energy": en}


def sample(date="2026-12-04"):
    return {"meta": {"date": date}, "lead": "a",
            "sections": {"wireless": [story("a", "Wi-Fi 8 sighting", date, en=5), story("b", "6 GHz rules", date)],
                         "networking": [story("c", "New switch", date)],
                         "tech": [story("d", "Quantum-safe crypto", date)],
                         "community": [story("e", "Listener mail", date)]}}


class TestWavesBasics(unittest.TestCase):
    def test_subject_and_recipient(self):
        self.assertEqual(waves.email_subject("2026-12-04"), "Waves: Daily tech briefing, Friday, December 4, 2026")
        self.assertEqual(waves.EMAIL_TO, "drew@drewlentz.com")
        d = waves.normalize(sample())
        self.assertEqual(d["meta"]["emailTo"], "drew@drewlentz.com")
        self.assertEqual(d["meta"]["fileStem"], "WAVES-briefing-2026-12-04")
        self.assertEqual(d["meta"]["program"], "waves")
        self.assertNotIn("jess", json.dumps(d).lower())

    def test_normalize_requires_date_and_flags_missing_links(self):
        with self.assertRaises(SystemExit):
            waves.normalize({"meta": {}})
        d = sample()
        d["sections"]["tech"].append({"id": "x", "title": "No link", "published": "2026-12-04"})
        n = waves.normalize(d)
        self.assertIn("CONFIRM BEFORE AIR", n["sections"]["tech"][-1]["confirm"])
        self.assertTrue(all(k in n["sections"] for k in ("wireless", "networking", "tech", "community")))
        self.assertTrue(n["rundown"][0]["letter"] == "A")

    def test_js_keys_rewritten(self):
        js = waves.waves_js(bp.REMOVE_JS + bp.SHOWDONE_JS)
        self.assertNotRegex(js, r"['\"]ditm-")
        self.assertRegex(js, r"['\"]waves-")


class TestMergeWeek(unittest.TestCase):
    def test_dedupe_newest_wins_and_window(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "packet", "data"))
            old = sample("2026-12-02")
            old["sections"]["wireless"][0]["title"] = "Old copy"
            old["sections"]["wireless"].append(story("ancient", "Too old", "2026-11-20", url="https://example.com/ancient"))
            old["sections"]["networking"].append(story("y", "Only yesterday-ish", "2026-12-02"))
            json.dump(old, open(os.path.join(root, "packet", "data", "waves-2026-12-02.json"), "w"))
            d = waves.normalize(sample())
            wk = waves.merge_week(d, root)
            wl = wk["stories"]["wireless"]
            heads = [s["title"] for s in wl]
            self.assertIn("Wi-Fi 8 sighting", heads)
            self.assertNotIn("Old copy", heads)          # same URL: newest copy wins
            self.assertNotIn("Too old", heads)           # before the 7-day window
            self.assertIn("Only yesterday-ish", [s["title"] for s in wk["stories"]["networking"]])
            self.assertIn(datetime.date(2026, 12, 2), wk["found"])
            self.assertEqual(waves.pick_lead(d, wk)["id"], "a")


class TestWavesPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as root:
            d = waves.normalize(sample())
            d["generatedAt"] = "2026-12-04T06:00:00-06:00"
            cls.week = waves.merge_week(d, root)
            cls.data = d
            cls.html = waves.studio_html(d, cls.week)

    def test_selector_under_logo_waves_active(self):
        h = self.html
        self.assertIn('class="progsel"', h)
        self.assertRegex(h, r'<a class="ps-waves" href="/waves/" aria-current="page">Waves</a>')
        self.assertRegex(h, r'<a class="ps-ditm" href="/">Drew in the Morning</a>')
        self.assertLess(h.index('class="mc-idw"'), h.index('class="progsel"'))

    def test_storage_keys_are_waves_only(self):
        self.assertNotRegex(self.html, r"['\"]ditm-[a-z]")
        for k in ("waves-removed", "waves-used", "waves-aired", "waves-expired"):
            self.assertIn(k, self.html)

    def test_no_ditm_only_blocks(self):
        low = re.sub(r"<(style|script)\b.*?</\1>", "", self.html, flags=re.S | re.I)
        low = re.sub(r"<meta\b[^>]*>", "", low).lower()   # markup only; CSP may name ntfy.sh
        for bad in ('id="obits"', 'id="chisme"', 'id="brk"', 'id="clockw"', "family calendar", "jess", "icloud"):
            self.assertNotIn(bad, low)
        # ntfy is only in the CSP and the control script, not in the visible page copy
        self.assertNotIn("ntfy", low)

    def test_sections_and_studio_controls(self):
        for sid in ("wireless", "networking", "tech", "community", "q", "showdone", "rm-restore", "usedbar", "aired-box", "expired-box",
                    "ssbtn", "chhold", "ssstop", "mc-guest", "mc-caller", "g-dlg", "c-dlg", "link-dlg"):
            self.assertIn(f'id="{sid}"', self.html)
        self.assertIn("https://ntfy.sh", self.html)
        self.assertIn("http://127.0.0.1:*", self.html)
        self.assertNotIn("connect-src 'none'", self.html)
        self.assertIn("?wctl=", self.html)
        self.assertNotIn("ditm-chyron-topic-v1", self.html)
        self.assertIn("waves-chyron-topic-v1", self.html)
        self.assertIn('class="chysend"', self.html)
        self.assertEqual(len(re.findall(r'class="item trn tc', self.html)) >= 5, True)

    def test_password_unlock_is_a_swappable_step(self):
        h = self.html
        for needle in ('id="ch-take"', 'id="ch-release"', 'id="auth-dlg"', 'id="auth-pw"', 'window.wavesAuth=', "adopt:function", "release:function"):
            self.assertIn(needle, h, needle)
        self.assertIn("id:'password'", h)
        self.assertIn("600000", h)
        self.assertIn("PBKDF2", h)
        self.assertIn("AES-GCM", h)
        # the control topic is ciphertext only; a live topic looks like waves-chyron- plus a long hex id
        self.assertIsNone(re.search(r"waves-chyron-[0-9a-f]{20,}", h))
        self.assertIn("?wctl=", h)

    def test_email_and_text(self):
        e = waves.email_html(self.data, False)
        self.assertIn("cid:waves-logo", e)
        self.assertIn(waves.DASH_URL, e)
        self.assertNotIn("jess", e.lower())
        self.assertIn("Wi-Fi 8 sighting", waves.txt(self.data))


class TestPublishLayout(unittest.TestCase):
    def test_build_and_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "waves-2026-12-04.json")
            json.dump(sample(), open(p, "w"))
            out, docs = os.path.join(tmp, "out"), os.path.join(tmp, "docs")
            os.makedirs(docs)
            waves.build(p, out, publish_docs=docs)
            w = os.path.join(docs, "waves")
            for f in ("index.html", "latest.json", "latest.txt", "packets/index.html", "packets/2026-12-04/index.html",
                      "packets/2026-12-04/meta.json", "packets/2026-12-04/WAVES-briefing-2026-12-04.txt",
                      "packets/2026-12-04/WAVES-briefing-2026-12-04-email-preview.html"):
                self.assertTrue(os.path.isfile(os.path.join(w, f)), f)
            self.assertEqual(json.load(open(os.path.join(w, "latest.json")))["date"], "2026-12-04")
            self.assertIn("2026-12-04", open(os.path.join(w, "packets", "index.html")).read())
            for name in ("chyron.html", "chyron.json", "chyron-items.json", "breaking.json", "CNAME"):
                sentinel = os.path.join(docs, name)
                open(sentinel, "w").write("SENTINEL-" + name)
            waves.build(p, out, publish_docs=docs)
            for name in ("chyron.html", "chyron.json", "chyron-items.json", "breaking.json", "CNAME"):
                self.assertEqual(open(os.path.join(docs, name)).read(), "SENTINEL-" + name, name)
            self.assertEqual(sorted(x for x in os.listdir(docs) if x != "waves"),
                             ["CNAME", "breaking.json", "chyron-items.json", "chyron.html", "chyron.json"])
            chy = open(os.path.join(w, "chyron.html"), encoding="utf-8").read()
            self.assertIn("window.WAVES_DATA=", chy)
            self.assertNotIn("window.DITM_DATA=", chy)
            self.assertIn("addEventListener('waves'", chy)
            self.assertNotIn("addEventListener('ditm'", chy)
            self.assertIn("waves-chyron-state-v1", chy)
            self.assertNotIn("ditm-chyron-", chy)
            data = json.load(open(os.path.join(w, "chyron.json")))
            self.assertEqual(data["total"], 25)
            self.assertEqual([b["letter"] for b in data["blocks"]], list("ABCDEF"))
            items = json.load(open(os.path.join(w, "chyron-items.json")))
            self.assertGreaterEqual(len(items["items"]), 5)
            self.assertTrue(os.path.isfile(os.path.join(w, "assets", "waves-bug.png")))


class TestDitmSelector(unittest.TestCase):
    def test_selector_html(self):
        h = bp.program_selector_html("ditm")
        self.assertIn('<a class="ps-ditm" href="/" aria-current="page">', h)
        self.assertNotIn('href="/waves/" aria-current', h)
        self.assertIn('role="navigation"', h)

    def test_injector_idempotent(self):
        page = ('<html><head><style>x{}</style></head><body><div id="mc"><div class="mc-id"><img src="x">'
                '<div class="mc-brand"><b>DREW IN THE MORNING</b><span id="mc-sub">d</span></div></div><div id="minibar"></div>')
        once = add_progsel.inject(page)
        self.assertIn('<div class="mc-idw"><div class="mc-id">', once)
        self.assertIn('class="progsel"', once)
        self.assertIn(".progsel", once.split("</style>")[0])
        self.assertEqual(add_progsel.inject(once), once)

    def test_published_ditm_page_has_selector(self):
        p = os.path.join(ROOT, "docs", "index.html")
        if not os.path.exists(p):
            self.skipTest("no docs/index.html")
        h = open(p, encoding="utf-8").read()
        self.assertIn('class="progsel"', h)
        self.assertIn('href="/waves/"', h)


class TestWavesChyronIsolation(unittest.TestCase):
    def test_builder_accepts_a_short_rundown_and_ditm_stays_sixty(self):
        sys.path.insert(0, os.path.join(ROOT, "companion"))
        import chyron_build
        short = chyron_build.chyron_from_blocks([
            {"letter": "A", "color": "#B01010", "dur": 1, "headline": "Open", "kicker": "WAVES", "sub": "The Wireless Podcast"},
            {"letter": "B", "color": "#17544F", "dur": 6, "headline": "Lead", "kicker": "LEAD", "sub": "Source"},
        ], generated="t")
        self.assertEqual(short["total"], 7)
        self.assertEqual(short["blocks"][1]["offset"], 1)
        ditm = chyron_build.chyron_data(json.load(open(os.path.join(ROOT, "obs-data.json"))))
        self.assertEqual(ditm["total"], 60)
        committed = json.load(open(os.path.join(ROOT, "docs", "chyron.json")))
        self.assertEqual(ditm["blocks"], committed["blocks"])
        self.assertEqual(ditm["total"], committed["total"])

    def test_companion_page_import_and_scene_collection(self):
        import hashlib
        ditm_cfg = os.path.join(ROOT, "companion", "ditm-showblocks.companionconfig")
        before = hashlib.sha256(open(ditm_cfg, "rb").read()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "waves-2026-12-04.json")
            json.dump(sample(), open(p, "w"))
            comp = os.path.join(tmp, "companion")
            waves.build(p, os.path.join(tmp, "out"), companion_dir=comp)
            cfg = json.load(open(os.path.join(comp, "waves-showblocks.companionconfig")))
            self.assertEqual(cfg["type"], "page")
            self.assertEqual(cfg["version"], 6)
            self.assertEqual(cfg["oldPageNumber"], 1)
            self.assertEqual(cfg["page"]["name"], "Waves")
            self.assertNotIn("pages", cfg)
            self.assertEqual(cfg["instances"]["obs"]["config"]["password"], "")
            blob = json.dumps(cfg)
            self.assertNotIn("DITM Chyron", blob)
            self.assertNotIn("Drew in the Morning", blob)
            self.assertIn("WAVES Chyron", blob)
            saw_collection = False
            for row in cfg["page"]["controls"].values():
                for btn in row.values():
                    actions = btn["steps"]["0"]["action_sets"]["down"]
                    names = [a.get("action") for a in actions]
                    if "collection" in btn["style"]["text"]:
                        saw_collection = True
                        self.assertIn("set_scene_collection", names)
                        opt = next(a["options"]["scene_collection"] for a in actions if a.get("action") == "set_scene_collection")
                        self.assertEqual(opt, "waves")
                    else:
                        self.assertNotIn("set_scene_collection", names)
            self.assertTrue(saw_collection)
            req = json.load(open(os.path.join(comp, "waves-obs-websocket-requests.json")))
            self.assertEqual(req["sceneCollection"]["requestData"]["sceneCollectionName"], "waves")
            for block in req["blocks"]:
                kinds = [r["requestType"] for r in block["requests"]]
                self.assertNotIn("SetCurrentSceneCollection", kinds)
                self.assertIn("SetCurrentProgramScene", kinds)
                scenes = [r["requestData"].get("sceneName") for r in block["requests"] if r["requestType"] == "SetCurrentProgramScene"]
                self.assertEqual(scenes, ["Waves"])
        self.assertEqual(hashlib.sha256(open(ditm_cfg, "rb").read()).hexdigest(), before)

    def test_local_switcher_does_not_touch_ditm_current_files(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import live
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "packet", "data")
            os.makedirs(root)
            json.dump(sample(), open(os.path.join(root, "waves-2026-12-04.json"), "w"))
            planted = os.path.join(tmp, "current", "chyron-primary.txt")
            os.makedirs(os.path.dirname(planted))
            open(planted, "w").write("DITM LINE\n")
            self.assertEqual(live.main(["--root", tmp, "--show", "waves", "reset"]), 0)
            self.assertEqual(open(planted).read(), "DITM LINE\n")
            primary = open(os.path.join(tmp, "current", "waves", "chyron-primary.txt")).read()
            self.assertTrue(primary.strip())
            self.assertNotIn("DITM LINE", primary)
            self.assertEqual(open(os.path.join(tmp, "current", "waves", "scene-hint.txt")).read().strip(), "waves")
            self.assertEqual(live.main(["--root", tmp, "--show", "waves", "goto", "C"]), 0)
            self.assertIn("Wireless", open(os.path.join(tmp, "current", "waves", "segment-title.txt")).read())


if __name__ == "__main__":
    unittest.main()
