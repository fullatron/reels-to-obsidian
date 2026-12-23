# Troubleshooting

Start here, in the project folder:

```sh
./reels doctor          # checks every part and shows the fix
./reels doctor --full   # also tries the speech and Claude steps
./reels status          # shows which reels didn't finish, and why
```

A failed reel is never lost. Each step saves its result, so after a fix, click **Try again** or run `./reels`, and it continues from there.

## The extension says "Not connected to your Mac"

It shows the command to run. The browser's own message, at the bottom, tells you which case it is:

| Browser's message | Cause | Fix |
| --- | --- | --- |
| Specified native messaging host not found | Setup hasn't been done for this browser | `./reels setup` |
| Access to the specified native messaging host is forbidden | The extension has a different ID than expected | `./reels connect --extension-id` followed by the ID on the extensions page |
| Native host has exited, or an error talking to it | The tool stopped, often because the project folder moved | `./reels setup`, then load the extension again from the new folder |

If you moved or renamed the project folder, remove the extension and use **Load unpacked** again. Its ID comes from the folder's path. "Local video" links in old notes still point to the old place: `./reels --rewrite` updates them.

## It says "Waiting for your Mac"

macOS is asking whether "Reels to Obsidian" can access a folder. The question can be behind another window. If you chose Don't Allow, turn it on in **System Settings > Privacy & Security > Files & Folders**. A vault in iCloud Drive or on an external disk may need its own permission. Those haven't been tested.

## Instagram

| Message | What to do |
| --- | --- |
| Instagram asked us to slow down | Wait at least an hour, then collect fewer. The reels it already found are kept. |
| You're not logged in, or Instagram sent a page instead of data | Log in, reload the page and try again. |
| Instagram's video link has expired | Links only work for a while. Open the same Instagram page and click **Get reels** again. |
| Instagram changed how it sends reels | The tool needs an update. Look for a newer version, or see [How it works](how-it-works.md#when-instagram-changes). |
| No reels found here | The page only has photos, or it's empty. Photos and carousels aren't collected. |
| The list is in your Downloads | The extension couldn't reach the tool. Run `./reels` in Terminal to use that list. |

## Claude

| Message | What to do |
| --- | --- |
| Claude Code isn't signed in | Run `claude` in Terminal and sign in. If you use an API key that is only set in your shell, the background helper can't see it. Run `./reels` in Terminal instead. |
| Claude's usage limit is reached | Wait for it to reset, then choose **Try again**. Transcripts are already saved. |
| Too old | Run `claude update`. |
| Isn't installed, or it moved | Often after updating Node. Run `./reels connect`, which looks it up again. |

## Speech

- **The first run is slow.** It downloads a speech model of about 1.5 GB, once.
- **The transcript is nonsense.** With music and no speech, it can invent words or write down lyrics.

## Notes

- **A reel is skipped but I see no note.** Some note in the vault already has a `source` property with that reel's link. Search the vault for the reel's code.
- **I want a reel made again from scratch.** Delete its note and its folder in `library/`, then collect it again.
- **A broken reel keeps failing.** Delete its folder in `library/`.
- **I deleted a note and it came back.** The reel is still in `library/`. Delete its folder there too.
- **I rebuilt a note and lost an edit.** Only **My notes** is kept. The version from before the last rebuild is in `library/<code>/note-before-rewrite.md`.

## Still stuck?

Open an issue and paste the output of `./reels report`. It has versions, check results and counts, but no captions, accounts, reel links, folder names or file paths. The full log is `library/_run.log`. It names reels and accounts, so read it before sharing.

## Remove everything

Run `./reels disconnect`, remove the extension in your browser, and delete the project folder. That also deletes the downloaded videos. Your notes stay in the vault. The speech model is in `~/.cache/huggingface/hub`.
