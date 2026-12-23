# How it works

```text
Instagram tab ─ collector.js ─ background.js ─┐
Pop-up and library page ─ native.js ──────────┴─ launcher ─ host.py ─ ./reels ─ Obsidian vault
                                                                         │
                                                                      library/
```

| File | Job |
| --- | --- |
| `extension/collector.js` | Runs in the Instagram tab. Works out what page it is and lists the reels. |
| `extension/background.js` | Passes the finished list to the tool, even if the pop-up is closed. |
| `extension/native.js` | The connection, progress box and error messages shared by both pages. |
| `extension/popup.*`, `library.*` | The two pages. |
| `tools/launcher.swift` | The program the browser starts. It exists so macOS can ask for folder access under its own name, and so a run can outlive the browser. |
| `tools/host.py` | Answers the extension: library, videos, progress, start, stop. |
| `reels` | The pipeline and the commands. |
| `tools/setup.py` | `setup`, `doctor`, `report`, `connect` and `disconnect`. |
| `tools/ocr.swift` | Reads text from images with Apple's Vision framework. |

## What happens to a reel

Each step writes one file in `library/<code>/` and is skipped if that file exists. To redo a step, delete its file, then run `./reels --rewrite`.

| Step | Function in `reels` | File |
| --- | --- | --- |
| Collect | `import_lists` | `meta.json` |
| Download | `download` | `video.mp4` |
| Speech | `transcribe` | `speech.json` |
| Screen text | `read_screen` | `screen.json` |
| Ideas and theme | `find_ideas` | `ideas.json` |
| Note | `write_note` | in the vault |
| Index pages | `write_index` | in the vault |

All downloads happen first, because Instagram's links expire. Then two reels are worked on at a time, with only one speech model in memory.

Files starting with `_` in `library/` belong to the tool: `_run.json` is the progress the extension shows, `_run.log` is the log, `_incoming` holds lists waiting to be read, and `_lists` keeps the ones already read.

A reel counts as done when any note in the vault has a `source` property with its link. Nothing else is remembered, so you can move and rename notes freely.

## When Instagram changes

Everything that knows about Instagram is in `extension/collector.js`:

- **Page addresses:** `detect()` reads the page's path.
- **Where the data comes from:** `start()` and `fromCode()` have the addresses.

  | Page | Address |
  | --- | --- |
  | Saved folder | `/api/v1/feed/collection/<id>/posts/` |
  | All saved | `/api/v1/feed/saved/posts/` |
  | One reel | `/api/v1/media/<id>/info/` |

- **What each field is called:** `toReel()`.
- **Finding reels on a profile:** `fromProfile()` scrolls the page and reads its links.

To find what changed:

1. Open a saved folder on Instagram with the browser's developer tools on the **Network** tab, and filter by `api`.
2. Scroll, and look at the request that returns the reels.
3. Compare its address, the `x-ig-app-id` header and the answer's shape with `collector.js`.
4. Fix the code and raise `VERSION` at the top, so tabs that are already open get the new copy.
5. Add the new shape to `tests/collector.test.mjs`, with made-up names and links.

The download also checks that video links point to `cdninstagram.com` or `fbcdn.net`. That is in `download()` in `reels`.

## Safety rules worth keeping

- Captions, transcripts and screen text come from strangers. Claude gets them with no tools, settings or MCP servers. The extension only ever shows them as text. `plain()` keeps them from acting as Markdown in a note.
- `host.py` only accepts known commands and reel codes that are in the library.
- Changing `tools/launcher.swift` makes macOS ask everyone for folder access again, so avoid it when you can.
