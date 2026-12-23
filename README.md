# Reels to Obsidian

Turn the Instagram Reels you save into notes you can search in Obsidian.

Open a saved folder on Instagram, click the extension, and choose **Get reels**. For each reel, your Mac downloads the video, writes down what is said, reads the text on screen, and asks Claude for the ideas in it. You get one note per reel, filed by folder and theme.

An example note, for a made-up reel:

```markdown
# Three ways to light a room with one lamp

A creator lights the same room three ways with a single lamp and shows what each does to the mood.

## Ideas
- Bounce the lamp off a white wall for soft, even light.
- Put the lamp behind the subject to separate them from the background.

## Hook and format
- Opens on the same room looking like three different places.
- Voiceover on before-and-after shots.

## Use it
Try all three setups in your own room and photograph each one.

## Caption
## Voice
## On-screen text
## My notes
```

The note's properties hold the link, creator, date, topics, tags and a summary.

## What you need

- A Mac with Apple silicon. It was built and tested on macOS 26. The speech step uses [MLX](https://github.com/ml-explore/mlx), whose current releases need macOS 15 or newer.
- [Obsidian](https://obsidian.md) with a vault.
- Microsoft Edge, Chrome, Brave, Vivaldi, Arc or Chromium. It has been used with Edge and tested with Chromium. The others use the same extension system but haven't been tried.
- [Claude Code](https://claude.com/claude-code), installed and signed in. Each new reel uses one short request to Claude Haiku from your own plan. You can [do without it](#settings).
- About 1.5 GB for the speech model, plus room for the videos.

Windows, Linux, Safari and Firefox aren't supported.

## Set it up

In Terminal:

```sh
xcode-select --install          # Apple's command line tools, if you don't have them
brew install ffmpeg uv          # Homebrew is at https://brew.sh
uv tool install mlx-whisper

git clone https://github.com/fullatron/reels-to-obsidian.git
cd reels-to-obsidian
./reels setup
```

Keep the folder somewhere permanent, because the extension runs from it. `./reels setup` checks everything, asks which vault to use, connects your browsers and tries each step. It installs nothing itself: if something is missing, it shows the command to run.

Then add the extension:

1. Open your browser's extensions page, such as `chrome://extensions` or `edge://extensions`.
2. Turn on **Developer mode**.
3. Click **Load unpacked** and choose the `extension` folder in this project.

The first time you use it, macOS may ask whether "Reels to Obsidian" can access a folder. Choose **Allow**.

## Use it

1. On Instagram, open a saved folder, your **Saved** page, someone else's **Reels** tab, or one reel.
2. Click the extension, choose how many, and click **Get reels**.
3. Keep that tab in front until it says how many it found. After that you can close it. The work continues in the background, and your Mac stays awake until it's done.

**See all** opens your library, where you can search, filter, watch a reel, read its ideas and open its note.

The sliders icon in the pop-up opens **Settings**: whether Claude finds the ideas, and which Claude model does it. Changes apply to the next run.

Good to know:

- A reel that already has a note is skipped. That includes any note of yours whose `source` property links to the reel.
- Collect folder by folder when you can. From the main Saved page, Instagram doesn't always say which folder a reel is in, and those go in **Unsorted**.
- Reels on your own profile are left out on purpose.
- Move or rename a note and it stays where you put it. Write under **My notes**: that part is kept if you rebuild the note.
- Index pages are rebuilt on every run, so don't write in them. If another plugin or AI tool reads your vault, exclude them there so nothing is read twice.

### In Terminal

| Command | What it does |
| --- | --- |
| `./reels` | Finish every reel that isn't done |
| `./reels --limit 5` | Do at most 5 this time |
| `./reels status` | Show progress and what went wrong last time |
| `./reels doctor` | Check every part and show how to fix it. Add `--full` to try the speech and Claude steps |
| `./reels report` | Print a check that is safe to paste in a bug report |
| `./reels sort` | File notes into themes you added or renamed |
| `./reels --rewrite` | Rebuild notes, keeping **My notes** |
| `./reels --no-ideas` | Skip the Claude step this time |
| `./reels setup` | Set up again, for example after moving the folder |
| `./reels disconnect` | Remove the background helper and browser connection |

## Folders and themes

Notes go in `Instagram Reels/<Instagram folder>/<theme>`. Claude picks the theme from a list. To start with, every folder uses the general list in `default_themes`.

To give a folder its own themes, add it to `collections` in `config.json`:

```json
"collections": {
  "japan-trip": {
    "folder": "Japan Trip",
    "themes": {
      "Food and drink": "restaurants, cafes, what to eat",
      "Places to see": "sights, neighbourhoods, nature",
      "Other": "only when none of the others fits"
    }
  }
}
```

`japan-trip` is the folder's name on Instagram. Capitals, spaces and dashes don't matter. The text after each theme tells Claude what belongs there. Then run `./reels sort` to move the notes you already have. It leaves alone any note you moved yourself.

## Settings

Setup creates `config.json`. After changing it, run `./reels doctor`.

| Setting | What it is |
| --- | --- |
| `vault` | Your Obsidian vault |
| `notes_folder` | The folder for notes inside the vault |
| `library` | Where videos and working files are kept |
| `inbox` | Where to look for lists saved as files, when the extension couldn't reach the tool |
| `whisper_model` | The speech model. A smaller MLX Whisper model is faster and less accurate |
| `ideas` | `false` leaves Claude out. Notes then have the caption, voice and screen text, with the caption's first line as title, and no themes |
| `ideas_model` | The Claude model |
| `collections`, `default_themes` | [Folders and themes](#folders-and-themes) |

## Privacy

- **Sent to Claude:** each reel's caption, creator name, song name, transcript and on-screen text. Set `ideas` to `false` to send nothing.
- **Never sent:** the videos. Speech and screen text are read on your Mac.
- **Your Instagram login:** the extension makes its requests inside your open Instagram tab. It never reads or stores your password or cookies.
- **Access:** the extension can only use the tab where you click it, and only this extension can start the tool.
- There is no server, account or tracking.

## Before you use it

- **Your Instagram account:** this uses Instagram's private web addresses. [Instagram's terms](https://help.instagram.com/581066165581870) restrict automated collection, so using it carries some risk to your account. Requests are spaced out. Start with the newest 25, and stop for the day if Instagram asks you to slow down.
- **Other people's work:** the videos belong to their creators. Keep them for your own reference and don't republish them.
- **It can break:** Instagram can change those addresses at any time. [How it works](docs/how-it-works.md) shows where to look.
- **It makes mistakes:** transcripts, screen text and Claude's ideas can be wrong. Song lyrics can end up under **Voice**; notes for reels with music say so. Only the first 5 minutes of a video are read for screen text.

## Help

Run `./reels doctor` first, then see [Troubleshooting](docs/troubleshooting.md). To change the code, see [How it works](docs/how-it-works.md) and [Contributing](CONTRIBUTING.md).

This project isn't affiliated with Instagram, Meta, Obsidian or Anthropic.
