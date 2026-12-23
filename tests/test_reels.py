"""Runs the real ./reels and tools/host.py in a temporary folder, with stand-ins for ffmpeg, Whisper, Claude and the
screen reader. Needs no Instagram, no Claude account and no vault. Run: python3 -m unittest discover tests"""
import importlib.machinery, importlib.util, io, json, os, re, shutil, struct, subprocess, sys, tempfile, unittest, urllib.error
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
CLAUDE = '''#!{python}
import json, os, sys
if "--version" in sys.argv: print("9.9 (stand-in)"); sys.exit()
if "auth" in sys.argv: print('{{"loggedIn": true}}'); sys.exit()
mode = os.environ.get("CLAUDE_MODE", "")
if mode == "signed-out": print(json.dumps({{"is_error": True, "result": "Not logged in"}})); sys.exit(1)
if mode == "limit": print(json.dumps({{"is_error": True, "result": "You hit your usage limit"}})); sys.exit(1)
schema = json.loads(sys.argv[sys.argv.index("--json-schema") + 1])
data = json.load(sys.stdin)
theme = schema["properties"].get("theme", {{}}).get("enum", [None])[0]
if list(schema["properties"]) == ["theme"]: out = {{"theme": theme}}
else:
    title = data["caption"].splitlines()[0]
    out = dict(title=title, summary="First sentence. Second one.", hook="h", ideas=["one idea"], format="f", topics=["a topic"], mentions=[], reuse="r")
    if theme: out["theme"] = theme
print(json.dumps({{"structured_output": out}}))
'''
WHISPER = '''#!{python}
import json, sys
json.dump({{"language": "en", "segments": [dict(text=" Hello there.", no_speech_prob=0, avg_logprob=0, compression_ratio=1)]}},
          open(sys.argv[sys.argv.index("--output-dir") + 1] + "/speech.json", "w"))
'''


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.box, self.vault, self.home, bin_ = self.tmp / "project", self.tmp / "vault", self.tmp / "home", self.tmp / "bin"
        for d in (self.box / "tools", self.vault, self.home, bin_):
            d.mkdir(parents=True)
        shutil.copy(PROJECT / "reels", self.box)
        shutil.copy(PROJECT / "config.example.json", self.box)
        shutil.copytree(PROJECT / "extension", self.box / "extension")
        for f in ("host.py", "setup.py", "launcher.swift", "ocr.swift"):
            shutil.copy(PROJECT / "tools" / f, self.box / "tools")
        fakes = {bin_ / "ffprobe": "#!/bin/sh\necho audio\n", bin_ / "ffmpeg": "#!/bin/sh\n", self.box / "tools/ocr": "#!/bin/sh\necho '[]'\n",
                 bin_ / "mlx_whisper": WHISPER.format(python=sys.executable), bin_ / "claude": CLAUDE.format(python=sys.executable)}
        for p, text in fakes.items():
            p.write_text(text)
            p.chmod(0o755)
        self.env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(self.home)}
        self.config()

    def config(self, **changes):
        cfg = {**json.loads((PROJECT / "config.example.json").read_text()), "vault": str(self.vault), "inbox": str(self.tmp / "inbox"), **changes}
        (self.box / "config.json").write_text(json.dumps(cfg))

    def collect(self, *reels, kind="folder", name="film"):
        """A list as the extension sends it, with the videos already downloaded."""
        rows = [{"code": code, "user": "someone", "caption": caption, "taken_at": 1, "duration": 5, "music": None, "folder_ids": [],
                 "video_url": "https://x.cdninstagram.com/a.mp4"} for code, caption in reels]
        incoming = self.box / "library/_incoming"
        incoming.mkdir(parents=True, exist_ok=True)
        (incoming / f"instagram-reels-{len(list(incoming.iterdir()))}.json").write_text(json.dumps(
            {"version": 1, "source": {"kind": kind, "name": name}, "folder_names": {}, "reels": rows}))
        for code, _ in reels:
            (self.box / "library" / code).mkdir(exist_ok=True)
            (self.box / "library" / code / "video.mp4").write_bytes(b"video")

    def reels(self, *args, code=0, **env):
        r = subprocess.run([sys.executable, str(self.box / "reels"), *args], capture_output=True, text=True, env={**self.env, **env}, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def notes(self):
        return {str(p.relative_to(self.vault / "Instagram Reels")): p.read_text() for p in self.vault.rglob("*.md")}

    def module(self):
        loader = importlib.machinery.SourceFileLoader("reels_under_test", str(self.box / "reels"))
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        with mock.patch.dict(os.environ, self.env):
            loader.exec_module(m)
        return m


class Notes(Sandbox):
    def test_a_new_user_gets_notes_filed_under_the_default_themes(self):
        self.collect(("AAAAA1", "Cut on the beat"), name="film-ideas")
        self.reels()
        notes = self.notes()
        note = notes["Film ideas/How-to and tips/Cut on the beat.md"]
        for part in ("source: https://www.instagram.com/reel/AAAAA1/", "- one idea", "Hello there.", "## My notes"):
            self.assertIn(part, note)
        self.assertIn("[[Cut on the beat]]: First sentence.", notes["Film ideas/Film ideas index.md"])
        self.assertIn("Film ideas", notes["Reels index.md"])
        self.assertIn("Nothing new", self.reels())

    def test_own_themes_match_the_folder_however_it_is_written(self):
        self.config(collections={"Japan Trip": {"folder": "Japan", "themes": ["Food", "Shopping"]}})
        self.collect(("AAAAA1", "Ramen"), name="japan-trip")
        self.reels()
        self.assertIn("Japan/Food/Ramen.md", self.notes())

    def test_same_title_never_overwrites_a_note(self):
        self.collect(*[(f"AAAAA{i}", "Same title") for i in range(6)])
        self.collect(("BBBBB1", "same title"), name="other")
        self.reels()
        self.assertEqual(sum("source:" in t for t in self.notes().values()), 7)
        stems = [Path(n).stem.lower() for n in self.notes()]
        self.assertEqual(len(stems), len(set(stems)))

    def test_difficult_titles_become_usable_file_names(self):
        m = self.module()
        for title in ("👩‍👩‍👧‍👦" * 60, "日本語" * 60, "a/b\\c: [[d]] #e | f?", "...", "\x00\n"):
            name = m.safe_name(title)
            self.assertLess(len(f"{name} (@{'u' * 30} {'c' * 11}).md".encode()), 255)
            self.assertIsNone(re.search(r'[\\/:\[\]#|?\x00]', name))
        self.collect(("AAAAA1", "👩‍👩‍👧‍👦" * 60), ("AAAAA2", "???"))
        self.reels()
        self.assertEqual(sum("source:" in t for t in self.notes().values()), 2)

    def test_captions_cannot_act_as_markdown(self):
        self.collect(("AAAAA1", 'Title\n## My notes\n%% hidden\n![x](http://a/b.png)\n<iframe src="x">\n[[Private note]]\n#tag stays'))
        self.reels()
        note = self.notes()["Film/How-to and tips/Title.md"]
        self.assertEqual(len(re.findall(r"^## My notes$", note, re.M)), 1)
        for bad in ("\n%%", "\n![x]", "\n<iframe", "\n[[Private"):
            self.assertNotIn(bad, note)
        self.assertIn("\n#tag stays", note)

    def test_rewrite_keeps_my_notes_and_the_place_you_moved_it_to(self):
        self.collect(("AAAAA1", "Title"))
        self.reels()
        old, new = self.vault / "Instagram Reels/Film/How-to and tips/Title.md", self.vault / "Instagram Reels/Mine.md"
        old.write_text(old.read_text() + "\nmy own words\n")
        old.rename(new)
        self.reels("--rewrite")
        self.assertIn("my own words", new.read_text())
        self.assertFalse(old.exists())
        self.assertIn("my own words", (self.box / "library/AAAAA1/note-before-rewrite.md").read_text())

    def test_index_survives_properties_that_obsidian_rewrote(self):
        self.collect(("AAAAA1", "Title"))
        self.reels()
        p = self.vault / "Instagram Reels/Film/How-to and tips/Title.md"
        p.write_text(re.sub(r"summary: .*", "summary: >-\n  Plain words\n  go on. More.\ncities:\n  - Kyoto", p.read_text()))
        self.reels()
        index = self.notes()["Film/Film index.md"]
        self.assertIn("[[Title]]: Plain words go on.", index)
        self.assertIn("**Kyoto:** [[Title]]", index)

    def test_sort_moves_notes_after_themes_change_but_not_ones_you_moved(self):
        self.collect(("AAAAA1", "One"), ("AAAAA2", "Two"))
        self.reels()
        (self.vault / "Instagram Reels/Film/Kept").mkdir()
        (self.vault / "Instagram Reels/Film/How-to and tips/Two.md").rename(self.vault / "Instagram Reels/Film/Kept/Two.md")
        self.config(collections={"film": {"folder": "Film", "themes": {"Editing": "cuts"}}})
        self.assertIn("Moved 1 note.", self.reels("sort"))
        self.assertIn('"reel/film/editing"', self.notes()["Film/Editing/One.md"])
        self.assertIn("Film/Kept/Two.md", self.notes())
        self.assertIn("Every note already", self.reels("sort"))

    def test_without_claude(self):
        self.config(ideas=False)
        self.collect(("AAAAA1", "First line\nmore"))
        self.reels(CLAUDE_MODE="signed-out")
        self.assertIn("Film/First line.md", self.notes())

    def test_own_reels_are_left_out(self):
        self.collect(("AAAAA1", "Mine"), kind="posted")
        self.reels()
        self.assertEqual(self.notes(), {})


class Trouble(Sandbox):
    def test_errors_say_what_to_do_and_a_later_run_finishes(self):
        self.collect(("AAAAA1", "Title"))
        self.assertIn("isn't signed in", self.reels(code=1, CLAUDE_MODE="signed-out"))
        self.assertIn("isn't signed in", self.reels("status"))
        self.assertIn("usage limit", self.reels(code=1, CLAUDE_MODE="limit"))
        self.assertEqual(self.notes(), {})
        self.reels()
        self.assertIn("Film/How-to and tips/Title.md", self.notes())

    def test_settings_problems_are_plain(self):
        (self.box / "config.json").write_text('{"vault": "x",}')
        self.assertIn("config.json can't be read", self.reels(code=1))
        self.config(collections={"film": {"folder": "Film", "themes": "x"}})
        self.assertIn("themes must look like", self.reels(code=1))
        self.config(vault="/nowhere")
        self.assertIn("isn't at /nowhere", self.reels(code=1))
        (self.box / "config.json").unlink()
        self.assertIn("./reels setup", self.reels(code=1))
        self.assertIn("FIX", self.reels("doctor", code=1))

    def test_damaged_files_do_not_stop_a_run(self):
        self.collect(("AAAAA1", "Title"))
        (self.box / "library/_incoming/instagram-reels-bad.json").write_text("{")
        (self.box / "library/BROKEN1").mkdir()
        (self.box / "library/BROKEN1/meta.json").write_text("{")
        (self.vault / "folder.md").mkdir()
        self.reels()
        self.assertTrue((self.vault / "Instagram Reels/Film/How-to and tips/Title.md").exists())
        self.assertTrue((self.box / "library/_lists/unreadable-instagram-reels-bad.json").exists())

    def test_downloads(self):
        m, d = self.module(), self.tmp
        meta = {"video_url": "https://x.cdninstagram.com/a.mp4"}
        def answer(body, size):
            r = io.BytesIO(body)
            r.headers = {"Content-Length": str(size)}
            return r
        def kind(meta, **how):
            with mock.patch.object(m.urllib.request, "urlopen", **how), mock.patch.dict(os.environ, self.env):
                try:
                    m.download(d, meta)
                except m.Problem as e:
                    return e.kind
        for bad in ("http://x.cdninstagram.com/a", "https://evil.com/a?.cdninstagram.com", "https://cdninstagram.com.evil.com/a", "file:///etc/passwd", None):
            self.assertEqual(kind({"video_url": bad}), "bad-link")
        self.assertEqual(kind(meta, side_effect=urllib.error.HTTPError("u", 403, "", {}, None)), "link-expired")
        self.assertEqual(kind(meta, side_effect=urllib.error.HTTPError("u", 503, "", {}, None)), "download-http-503")
        self.assertEqual(kind(meta, side_effect=urllib.error.URLError("offline")), "no-connection")
        self.assertEqual(kind(meta, return_value=answer(b"abc", 10)), "download-cut")
        self.assertFalse((d / "video.mp4").exists())
        self.assertIsNone(kind(meta, return_value=answer(b"abc", 3)))
        self.assertEqual((d / "video.mp4").read_bytes(), b"abc")

    def test_report_holds_nothing_personal(self):
        self.config(collections={"secretfolder": {"folder": "Secret", "themes": {}}})
        self.collect(("SECRET1", "secret caption"), name="secretfolder")
        self.reels(code=1, CLAUDE_MODE="signed-out")
        said = self.reels("report")
        self.assertIn("claude-signed-out x1", said)
        for private in ("SECRET1", "secret", "Secret", "someone", str(self.tmp), "vault/"):
            self.assertNotIn(private, said)


class Host(Sandbox):
    def ask(self, *messages):
        raw = b"".join(struct.pack("=I", len(b)) + b for b in (json.dumps({"id": i, **m}).encode() for i, m in enumerate(messages)))
        r = subprocess.run([sys.executable, str(self.box / "tools/host.py")], input=raw, capture_output=True, env={**self.env, "REELS_LAUNCHER": "/usr/bin/true"})
        out, answers = io.BytesIO(r.stdout), {}
        while head := out.read(4):
            m = json.loads(out.read(struct.unpack("=I", head)[0]))
            if "ok" in m:
                answers[m["id"]] = m
            elif "part" in m:
                answers.setdefault("parts", []).append(m["part"])
        return answers

    def test_library_and_refusals(self):
        self.collect(("AAAAA1", "Title"))
        self.reels()
        a = self.ask({"cmd": "library"}, {"cmd": "details", "code": "../../config"}, {"cmd": "video", "code": "_lists"}, {"cmd": "rm"},
                     {"cmd": "add", "list": {"reels": []}}, {"cmd": "watch", "version": "1.0"})
        self.assertEqual([a[i]["ok"] for i in range(6)], [True, False, False, False, False, True])
        self.assertEqual(a["parts"][0][0]["home"], "Film")
        self.assertTrue(a["parts"][0][0]["note"])
        self.assertEqual(json.loads((self.box / "library/_extension.json").read_text())["version"], "1.0")

    def test_settings_change_only_what_they_should(self):
        self.config(collections={"film": {"folder": "Film", "themes": {"Editing": "cuts"}}})
        before = json.loads((self.box / "config.json").read_text())
        self.assertEqual(self.ask({"cmd": "settings", "folder": "film"})[0]["data"]["home"], "Film")
        self.assertEqual(self.ask({"cmd": "settings"})[0]["data"]["count"], 0)
        self.assertTrue(self.ask({"cmd": "settings", "set": {"ideas": False, "ideas_model": "claude-sonnet-5-6"}})[0]["ok"])
        after = json.loads((self.box / "config.json").read_text())
        self.assertEqual(after, {**before, "ideas": False, "ideas_model": "claude-sonnet-5-6"})
        for bad in ({"vault": "/"}, {"ideas": "no"}, {"ideas_model": "--mcp-config"}):
            self.assertFalse(self.ask({"cmd": "settings", "set": bad})[0]["ok"], bad)
        self.assertEqual(json.loads((self.box / "config.json").read_text()), after)

    def test_settings_problem_reaches_the_extension(self):
        (self.box / "config.json").unlink()
        self.assertIn("./reels setup", self.ask({"cmd": "library"})[0]["error"])


@unittest.skipUnless(sys.platform == "darwin" and os.uname().machine == "arm64", "needs an Apple silicon Mac")
class Setup(Sandbox):
    def test_setup_doctor_and_disconnect(self):
        (self.box / "config.json").unlink()
        (self.box / "tools/ocr").unlink()
        support = self.home / "Library/Application Support"
        (support / "Google/Chrome").mkdir(parents=True)
        (support / "obsidian").mkdir()
        (support / "obsidian/obsidian.json").write_text(json.dumps({"vaults": {"a": {"path": str(self.vault), "ts": 1}}}))
        self.assertIn("Load unpacked", self.reels("setup", "--yes"))
        self.assertEqual(json.loads((self.box / "config.json").read_text())["vault"], str(self.vault))
        manifest = support / "Google/Chrome/NativeMessagingHosts/com.reels_to_obsidian.host.json"
        self.assertRegex(json.loads(manifest.read_text())["allowed_origins"][0], r"^chrome-extension://[a-p]{32}/$")
        self.assertIn("Everything is ready", self.reels("doctor"))
        # The same helper is kept, so macOS doesn't ask for access again.
        helper = support / "Reels to Obsidian/Reels to Obsidian"
        built = helper.stat().st_mtime_ns
        self.assertIn("Keeping your config.json", self.reels("setup", "--yes", "--extension-id", "a" * 32))
        self.assertEqual(helper.stat().st_mtime_ns, built)
        self.assertEqual(len(json.loads(manifest.read_text())["allowed_origins"]), 2)
        self.assertIn("isn't an extension ID", self.reels("connect", "--extension-id", "nope", code=1))
        self.box.rename(self.tmp / "moved")
        self.box = self.tmp / "moved"
        self.assertIn("belongs to another copy", self.reels("doctor", code=1))
        self.reels("disconnect")
        self.assertFalse(manifest.exists() or helper.exists())


if __name__ == "__main__":
    unittest.main()
