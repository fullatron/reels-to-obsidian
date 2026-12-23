"""The browser extension's link to this Mac.

The browser starts this program when the extension connects, and ends it when the extension disconnects.
Messages are JSON with a length prefix, on stdin and stdout. Runs are started separately, so they
continue after the pop-up or the browser closes.
"""
import base64, fcntl, json, os, signal, struct, subprocess, sys, threading, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
spec = spec_from_loader("reels", SourceFileLoader("reels", str(ROOT / "reels")))
reels = module_from_spec(spec)
spec.loader.exec_module(reels)
LIB, load = reels.LIB, reels.load

OUT, out_lock = sys.stdout.buffer, threading.Lock()
sys.stdout = sys.stderr  # a stray print must not corrupt the messages
CHUNK = 600_000  # the browser refuses messages over 1 MB


def send(msg):
    raw = json.dumps(msg).encode()
    with out_lock:
        OUT.write(struct.pack("=I", len(raw)) + raw)
        OUT.flush()


def receive():
    head = sys.stdin.buffer.read(4)
    if len(head) < 4:
        return None
    return json.loads(sys.stdin.buffer.read(struct.unpack("=I", head)[0]))


def running():
    """True while a run holds the lock, so a crashed run never looks alive."""
    with open(LIB / "_run.lock", "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def run_state():
    state = load(reels.RUN) if reels.RUN.exists() else {"state": "none"}
    if state["state"] == "running" and not running():
        state.update(state="interrupted", active={})
    return state


def folder(msg):
    code = str(msg.get("code", ""))
    d = LIB / code
    if not reels.CODE.match(code) or not (d / "meta.json").exists():
        raise ValueError("That reel isn't in the library.")
    return d


def start_run(_=None):
    log = LIB / "_run.log"
    with open(log, "w" if log.exists() and log.stat().st_size > 1_000_000 else "a") as log:
        subprocess.run([os.environ["REELS_LAUNCHER"], "detach"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, check=True)
    return {}


def add(msg):
    data = msg["list"]
    if not isinstance(data.get("reels"), list) or "kind" not in data.get("source", {}) or not isinstance(data.get("folder_names"), dict):
        raise ValueError("The extension sent a list this tool can't read.")
    notes = reels.index_notes()
    new = sum(r["code"] not in notes for r in data["reels"])
    reels.INCOMING.mkdir(parents=True, exist_ok=True)
    reels.save_json(reels.INCOMING / f"instagram-reels-{time.time_ns()}.json", data)
    start_run()
    return {"total": len(data["reels"]), "new": new}


def stop(_):
    if running():
        (LIB / "_stop").touch()  # also cancels runs waiting their turn
        os.kill(load(reels.RUN)["pid"], signal.SIGTERM)
    return {}


def library(msg):
    """Every reel, in parts small enough for one message each."""
    notes, rows = reels.index_notes(), []
    for m in reels.library():
        d = LIB / m["code"]
        i = load(d / "ideas.json") if (d / "ideas.json").exists() else {}
        rows.append({k: m.get(k) for k in ("code", "user", "kind", "folders", "taken_at", "duration", "plays", "likes")} |
                    {k: i.get(k) for k in ("title", "summary", "topics", "theme")} | {"home": reels.collection(m)["folder"]} |
                    {"first_line": next((l for l in m["caption"].splitlines() if l.strip()), "")[:120],
                     "search": " ".join([m["caption"], *i.get("ideas", []), *i.get("mentions", [])])[:3000],
                     "video": (d / "video.mp4").exists(), "note": m["code"] in notes, "added": d.stat().st_birthtime})
    rows.sort(key=lambda r: -r["added"])
    for n in range(0, len(rows), 60):
        yield rows[n:n + 60]


def details(msg):
    d = folder(msg)
    get = lambda f, empty: load(d / f) if (d / f).exists() else empty
    return {"ideas": get("ideas.json", None), "voice": get("speech.json", {}).get("lines", []), "caption": load(d / "meta.json")["caption"][:20000],
            "music": load(d / "meta.json").get("music"),
            "screen": reels.screen_only(d)[:200] if (d / "speech.json").exists() and (d / "screen.json").exists() else []}


def thumb(msg):
    d = folder(msg)
    out = d / "thumb.jpg"
    if not out.exists():
        if not (d / "video.mp4").exists():
            return None
        tmp = d / "thumb.part.jpg"
        for at in ("1", "0"):  # a reel can be shorter than a second
            reels.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", at, "-i", d / "video.mp4", "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "5", tmp])
            if tmp.exists():
                break
        tmp.replace(out)
    return base64.b64encode(out.read_bytes()).decode()


def video(msg):
    with open(folder(msg) / "video.mp4", "rb") as f:
        while part := f.read(CHUNK):
            yield base64.b64encode(part).decode()


def open_note(msg):
    note = reels.index_notes().get(folder(msg).name)
    if not note:
        raise ValueError("This reel has no note yet.")
    subprocess.run(["open", "obsidian://open?path=" + urllib.parse.quote(str(note), safe="")], check=True)
    return {}


def watch(msg):
    """Send the run's progress now and whenever it changes."""
    if msg.get("version"):
        reels.save_json(LIB / "_extension.json", {"version": str(msg["version"])[:20], "at": time.time()})  # for ./reels doctor

    def loop():
        last = None
        while True:
            try:
                now = run_state()
            except (OSError, ValueError):
                now = last
            if now != last:
                send({"run": now})
                last = now
            time.sleep(0.5)
    threading.Thread(target=loop, daemon=True).start()
    return {}


MODELS = [["claude-haiku-5-5", "Haiku (fastest)"], ["claude-sonnet-5-6", "Sonnet"], ["claude-opus-5-6", "Opus (uses the most)"]]


def settings(msg):
    """The settings the pop-up shows. It may change only these two. config.json keeps everything else as it was."""
    cfg = load(reels.CONFIG)
    new = msg.get("set") or {}
    if new:
        model = new.get("ideas_model", cfg.get("ideas_model", reels.DEFAULTS["ideas_model"]))
        if set(new) - {"ideas", "ideas_model"} or not isinstance(new.get("ideas", True), bool) or model not in [m for m, _ in MODELS] + [cfg.get("ideas_model")]:
            raise ValueError("That setting can't be changed here.")
        cfg.update(new)
        reels.CONFIG.with_suffix(".tmp").write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        reels.CONFIG.with_suffix(".tmp").replace(reels.CONFIG)
    model = cfg.get("ideas_model", reels.DEFAULTS["ideas_model"])
    known = [m for m, _ in MODELS]
    home = reels.collection({"folders": [str(msg["folder"])], "kind": "saved"})["folder"] if msg.get("folder") else ""
    return {"ideas": cfg.get("ideas", True), "ideas_model": model, "models": MODELS + ([] if model in known else [[model, model]]),
            "count": sum(1 for _ in LIB.glob("*/meta.json")), "notes": f"{reels.VAULT.name} / {reels.CFG['notes_folder']}", "home": home}


COMMANDS = {"settings": settings, "add": add, "run": start_run, "stop": stop, "library": library, "details": details, "thumb": thumb,
            "video": video, "open": open_note, "watch": watch}


def handle(msg):
    try:
        if reels.CONFIG_PROBLEM:
            raise ValueError(reels.CONFIG_PROBLEM)
        res = COMMANDS[msg["cmd"]](msg)
        if hasattr(res, "__next__"):
            for part in res:
                send({"id": msg.get("id"), "part": part})
            res = None
        send({"id": msg.get("id"), "ok": True, "data": res})
    except BrokenPipeError:
        os._exit(0)
    except Exception as e:
        send({"id": msg.get("id"), "ok": False, "error": str(e) or type(e).__name__})


if __name__ == "__main__":
    if not reels.CONFIG_PROBLEM:
        LIB.mkdir(parents=True, exist_ok=True)
    pool = ThreadPoolExecutor(4)
    while (msg := receive()) is not None:
        pool.submit(handle, msg)
    # Let one-off requests finish; the browser has already closed the other end.
    pool.shutdown(wait=True)
    os._exit(0)
