"""Setup, the health check, the bug report and the browser connection. Started by ./reels, which passes itself in."""
import hashlib, json, os, platform, re, shutil, subprocess, sys, tempfile, time
from collections import Counter
from pathlib import Path

HOST = "com.reels_to_obsidian.host"
SUPPORT = Path.home() / "Library/Application Support"
APP = SUPPORT / "Reels to Obsidian"
LAUNCHER = APP / "Reels to Obsidian"
# Name: (its folder in Application Support, its extensions page). README says which ones have been tried.
BROWSERS = {"Google Chrome": ("Google/Chrome", "chrome://extensions"),
            "Microsoft Edge": ("Microsoft Edge", "edge://extensions"),
            "Brave": ("BraveSoftware/Brave-Browser", "brave://extensions"),
            "Vivaldi": ("Vivaldi", "vivaldi://extensions"),
            "Arc": ("Arc/User Data", "arc://extensions"),
            "Chromium": ("Chromium", "chrome://extensions")}
R = None  # the ./reels module

home_free = lambda s: str(s).replace(str(Path.home()), "~")
manifest_path = lambda folder: SUPPORT / folder / "NativeMessagingHosts" / f"{HOST}.json"
installed = lambda: {n: v for n, v in BROWSERS.items() if (SUPPORT / v[0]).is_dir()}


def extension_id():
    # The browser makes an unpacked extension's ID from the path of its folder.
    digest = hashlib.sha256(str(R.ROOT / "extension").encode()).hexdigest()[:32]
    return "".join(chr(97 + int(c, 16)) for c in digest)


def quiet(cmd, **kw):
    """Exit code and output, with None for a program that isn't there."""
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=60, **kw)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (FileNotFoundError, PermissionError):
        return None, ""
    except subprocess.TimeoutExpired:
        return 1, "took too long"


# --- checks -------------------------------------------------------------------------------------------------------
# Each gives (ok, name, detail, fix). ok is True, False, or None for "worth knowing, not a failure".

def check_requirements():
    mac = platform.mac_ver()[0]
    yield platform.machine() == "arm64", "Apple silicon Mac", f"macOS {mac or '?'}, {platform.machine()}", "The speech step (MLX Whisper) only runs on Macs with an M-series chip."
    yield sys.version_info >= (3, 9), "Python", platform.python_version(), "Install Python 3.9 or newer."
    # /usr/bin/swiftc exists even when the tools behind it don't.
    tools = quiet(["xcode-select", "-p"])[0] == 0
    yield tools, "Apple command line tools", "installed" if tools else "missing", "Run: xcode-select --install"
    for name in ("ffmpeg", "ffprobe"):
        found = shutil.which(name)
        yield bool(found), name, "installed" if found else "missing", "Run: brew install ffmpeg   (Homebrew itself is at https://brew.sh)"
    found = shutil.which("mlx_whisper")
    yield bool(found), "MLX Whisper", "installed" if found else "missing", "Run: brew install uv && uv tool install mlx-whisper   Then open a new Terminal window."
    if not R.CFG["ideas"]:
        yield None, "Claude Code", 'not used, because "ideas" is false in config.json', ""
        return
    code, version = quiet([R.CLAUDE, "--version"])
    yield code == 0, "Claude Code", version.splitlines()[0] if code == 0 else "missing", \
        'Install it from https://claude.com/claude-code, or set "ideas": false in config.json to do without titles, ideas and themes.'
    if code == 0:
        code, said = quiet([R.CLAUDE, "auth", "status"])
        signed_in = code == 0 and '"loggedIn": false' not in said
        yield signed_in, "Claude sign-in", "signed in" if signed_in else "not signed in", "Run claude in Terminal and sign in."


def check_setup():
    problem = R.CONFIG_PROBLEM
    yield not problem, "Settings and vault", home_free(problem) if problem else "found", "Run: ./reels setup"
    if not problem:
        ok = os.access(R.VAULT, os.W_OK)
        yield ok, "Vault can be written to", "yes" if ok else "no", "Allow Terminal in System Settings > Privacy & Security > Files & Folders."
    free = shutil.disk_usage(R.ROOT).free / 1e9
    yield free > 3, "Free disk space", f"{free:.0f} GB", "Free up some space. The speech model alone takes about 1.5 GB."
    code, said = quiet([R.ROOT / "tools" / "ocr", R.ROOT / "extension" / "icon.png"])
    yield code == 0, "Screen text reader", "works" if code == 0 else "not built" if code is None else "doesn't run", \
        "Delete tools/ocr if it's there, then run: ./reels setup"
    app = {}
    try:
        app = R.load(APP / "config.json")
    except (OSError, ValueError):
        pass
    ok = LAUNCHER.exists() and app.get("project") == str(R.ROOT)
    yield ok, "Background helper", "ready" if ok else "belongs to another copy of this project" if app else "not built", "Run: ./reels connect"
    if ok:
        gone = [t for t in ["ffmpeg", "mlx_whisper"] + (["claude"] if R.CFG["ideas"] else []) if not shutil.which(t, path=app["path"])]
        gone += [] if Path(app["python"]).exists() else ["python"]
        yield not gone, "Helper can find the tools", "yes" if not gone else f"can't find {', '.join(gone)}", "They moved, often after an update. Run: ./reels connect"
    ready = []
    for name, (folder, _) in installed().items():
        try:
            m = R.load(manifest_path(folder))
            if m["path"] == str(LAUNCHER) and f"chrome-extension://{extension_id()}/" in m["allowed_origins"]:
                ready.append(name)
        except (OSError, ValueError, KeyError):
            pass
    yield bool(ready), "Browser connection", f"ready for {', '.join(ready)}" if ready else "missing", "Run: ./reels connect"
    ours = R.load(R.ROOT / "extension" / "manifest.json")["version"]
    try:
        seen = R.load(R.LIB / "_extension.json")
        same = seen["version"] == ours
        yield same or None, "Extension", f"version {seen['version']}, last used {time.strftime('%Y-%m-%d', time.localtime(seen['at']))}" + \
            ("" if same else f". The files here are {ours}: open your browser's extensions page and click Reload on Reels to Obsidian"), ""
    except (OSError, ValueError, KeyError):
        yield None, "Extension", "hasn't connected yet. If you loaded it, click its icon once", ""


def check_full():
    """Really use the two steps that depend on the most."""
    print("  Trying the speech step. The first time, this downloads the speech model (about 1.5 GB)...", flush=True)
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        code = quiet(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=2", d / "video.wav"])[0]
        (d / "video.wav").exists() and (d / "video.wav").rename(d / "video.mp4")
        try:
            if code != 0:
                raise R.Problem("ffmpeg-failed", "ffmpeg couldn't make a test sound.")
            R.transcribe(d, {})
            yield True, "Speech step", "works", ""
        except Exception as e:
            yield False, "Speech step", home_free(e), "Check your internet connection. If it still fails, run: uv tool upgrade mlx-whisper"
    if R.CFG["ideas"]:
        try:
            R.ask_claude("Answer with the word ok.", {}, {"type": "object", "required": ["answer"], "properties": {"answer": {"type": "string"}}})
            yield True, "Claude step", "works", ""
        except Exception as e:
            yield False, "Claude step", home_free(e), 'See "Claude" in docs/troubleshooting.md'


def show(checks):
    bad = 0
    for ok, name, detail, fix in checks:
        print(f"  {'ok ' if ok else 'FIX' if ok is False else ' - '}  {name}: {detail}", flush=True)
        if ok is False:
            bad += 1
            print(f"         {fix}")
    return bad


def doctor(full):
    print("What it needs")
    bad = show(check_requirements())
    print("\nThis project")
    bad += show(check_setup())
    if full:
        print("\nTrying it")
        bad += show(check_full())
    print(f"\n{bad} thing{'s' * (bad != 1)} to fix, listed above from first to last." if bad else
          "\nEverything is ready." + ("" if full else " To try the speech and Claude steps for real, run ./reels doctor --full"))
    return bad


def report():
    """For GitHub issues. Only versions, check results and counts: no captions, accounts, reel links, folder names or paths."""
    lines = ["### Reels to Obsidian report", f"- Extension files: {R.load(R.ROOT / 'extension' / 'manifest.json')['version']}"]
    for ok, name, detail, _ in [*check_requirements(), *check_setup()]:
        if name == "Settings and vault" and not ok:  # the full message can name a folder
            detail = "missing or not readable"
        lines.append(f"- {'ok' if ok else 'PROBLEM' if ok is False else 'note'}: {name}: {detail}")
    if not R.CONFIG_PROBLEM:
        reels = R.library()
        counts = {n: sum((R.LIB / m["code"] / f).exists() for m in reels) for n, f in
                  (("downloaded", "video.mp4"), ("transcribed", "speech.json"), ("screen text", "screen.json"), ("ideas", "ideas.json"))}
        lines.append(f"- Reels: {len(reels)} collected, " + ", ".join(f"{v} {k}" for k, v in counts.items()))
    if R.RUN.exists():
        last = R.load(R.RUN)
        kinds = Counter(f.get("kind") or "unknown" for f in last.get("failed", []))
        lines.append(f"- Last run: {last.get('state')}, {last.get('done')} of {last.get('total')} done")
        lines += [f"- Failed: {k} x{n}" for k, n in kinds.most_common()]
    print("\n".join(lines))


# --- setup --------------------------------------------------------------------------------------------------------

def connect(extra_id=None):
    """Let this extension, and no other, start the reels tool."""
    tools = ["ffmpeg", "ffprobe", "mlx_whisper"]
    found = [shutil.which(t) for t in tools] + ([shutil.which(R.CLAUDE)] if R.CFG["ideas"] else [])
    if not all(found):
        sys.exit("Something it needs is missing. Run ./reels doctor to see what.")
    # Browsers start programs with a bare PATH, so write down where the tools are.
    dirs = list(dict.fromkeys([str(Path(p).parent) for p in found] + ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]))
    APP.mkdir(parents=True, exist_ok=True)
    R.save_json(APP / "config.json", {"path": ":".join(dirs), "python": sys.executable, "project": str(R.ROOT)})
    # Rebuild only when the source changes: macOS asks for folder access again after each rebuild.
    source, built = R.ROOT / "tools" / "launcher.swift", APP / "built-from"
    version = hashlib.sha256(source.read_bytes()).hexdigest()
    if not LAUNCHER.exists() or not built.exists() or built.read_text() != version:
        R.run(["swiftc", "-O", source, "-o", LAUNCHER])
        built.write_text(version)
    ids = list(dict.fromkeys([extension_id()] + ([extra_id] if extra_id else [])))
    if bad := [i for i in ids if not re.fullmatch("[a-p]{32}", i)]:
        sys.exit(f"{bad[0]} isn't an extension ID. Copy the 32 letters shown on your browser's extensions page.")
    manifest = {"name": HOST, "description": "Reels to Obsidian", "path": str(LAUNCHER), "type": "stdio",
                "allowed_origins": [f"chrome-extension://{i}/" for i in ids]}
    for name, (folder, _) in installed().items():
        p = manifest_path(folder)
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps(manifest, indent=1))
        print(f"  Connected {name}")
    if not installed():
        print("  No supported browser found. Install Chrome, Edge, Brave, Vivaldi or Arc, then run ./reels connect")


def disconnect():
    for name, (folder, _) in BROWSERS.items():
        if manifest_path(folder).exists():
            manifest_path(folder).unlink()
            print(f"Disconnected {name}")
    for f in (LAUNCHER, APP / "config.json", APP / "built-from"):
        if f.exists():
            f.unlink()
    if APP.is_dir() and not any(APP.iterdir()):
        APP.rmdir()
    print("Removed the background helper. Your notes, videos and settings are untouched. Remove the extension on your browser's extensions page.")


def ask(question, default, yes):
    if yes:
        return default
    try:
        return input(f"{question} ").strip() or default
    except EOFError:
        return default


def choose_vault(given, yes):
    if given:
        p = Path(given).expanduser().resolve()
        if not p.is_dir():
            sys.exit(f"There is no folder at {p}")
        return p
    try:
        known = json.loads((SUPPORT / "obsidian" / "obsidian.json").read_text())["vaults"].values()
        vaults = [Path(v["path"]) for v in sorted(known, key=lambda v: -v.get("ts", 0)) if Path(v["path"]).is_dir()]
    except (OSError, ValueError, KeyError, TypeError):
        vaults = []
    if yes and len(vaults) != 1:
        sys.exit(f"Found {len(vaults)} vaults. Say which one: ./reels setup --vault /path/to/vault")
    print("Which Obsidian vault should the notes go in?")
    for i, v in enumerate(vaults, 1):
        print(f"  {i}. {home_free(v)}")
    while True:
        said = ask("Type a number, or the path of another folder:" + (" [1]" if vaults else ""), "1" if vaults else "", yes)
        if said.isdigit() and 1 <= int(said) <= len(vaults):
            return vaults[int(said) - 1]
        p = Path(said.replace("\\ ", " ").strip("'\"")).expanduser()  # a folder dragged into Terminal arrives escaped
        if said and p.is_dir():
            return p.resolve()
        if not said:
            sys.exit("No vault chosen.")
        print("  There is no folder there.")


def setup(a):
    print("1. Checking what it needs")
    if show(check_requirements()):
        sys.exit("\nNothing was installed or changed. Fix the lines marked FIX, then run ./reels setup again.")
    print("\n2. Settings")
    if "can't be read" in (R.CONFIG_PROBLEM or ""):
        sys.exit(f"  {R.CONFIG_PROBLEM}")
    if R.CONFIG_PROBLEM or a.vault:
        cfg = R.load(R.CONFIG if R.CONFIG.exists() else R.ROOT / "config.example.json")
        cfg["vault"] = home_free(choose_vault(a.vault, a.yes))
        R.CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        R.CFG, R.CONFIG_PROBLEM = R.read_config()
        print(f"  Saved in config.json. Notes will go in {cfg['vault']}/{R.CFG['notes_folder']}")
    else:
        print("  Keeping your config.json")
    R.LIB.mkdir(parents=True, exist_ok=True)
    print("\n3. Building the helpers and connecting your browsers")
    R.build_ocr()
    connect(a.extension_id)
    print("\n4. Trying it")
    if ask("Try the speech and Claude steps now? The first time, this downloads about 1.5 GB. [Y/n]", "n" if a.yes else "y", a.yes).lower().startswith("y"):
        if show(check_full()):
            sys.exit("\nFix the lines marked FIX, then run ./reels doctor --full")
    else:
        print("  Skipped. Run ./reels doctor --full any time.")
    pages = ", ".join(f"{page} ({name})" for name, (_, page) in installed().items())
    print(f"""
Now add the extension to the browser where you're logged in to Instagram:
  1. Open its extensions page: {pages or 'chrome://extensions'}
  2. Turn on Developer mode.
  3. Click Load unpacked and choose this folder:
     {R.ROOT / 'extension'}
  4. Open a saved folder on Instagram, click the extension and choose Get reels.
     If macOS asks whether "Reels to Obsidian" can access a folder, choose Allow.

The browser should show this ID for it: {extension_id()}
If it shows another one, run: ./reels connect --extension-id THE_ID_IT_SHOWS""")


def main(a, module):
    global R
    R = module
    try:
        if a.command == "doctor":
            sys.exit(1 if doctor(a.full) else 0)
        {"setup": lambda: setup(a), "report": report, "connect": lambda: connect(a.extension_id), "disconnect": disconnect}[a.command]()
    except R.Problem as e:
        sys.exit(str(e))
