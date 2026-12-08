<p align="center">
  <h1 align="center">lrc</h1>
  <p align="center">Pull word-timed lyrics from Apple Music and export them as LRC files.</p>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Apple%20Music-Lyric%20Downloader-fa243c?style=flat-square&logo=applemusic&logoColor=ffffff&labelColor=555555" alt="Apple Music" />
  <img src="https://img.shields.io/badge/Python-3.10+-3776ab?style=flat-square&logo=python&logoColor=ffffff&labelColor=555555" alt="Python" />
  <img src="https://img.shields.io/badge/License-MIT-68ac08?style=flat-square&labelColor=555555" alt="License" />
  <img src="https://img.shields.io/badge/Word%20%26%20Line%20Timing-Supported-fa243c?style=flat-square&labelColor=555555" alt="Timing" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Enhanced%20LRC-Word%20Synced-fa243c?style=flat-square&labelColor=333333" alt="Enhanced LRC" />
  <img src="https://img.shields.io/badge/Line%20LRC-Standard-0a84ff?style=flat-square&labelColor=333333" alt="Line LRC" />
  <img src="https://img.shields.io/badge/Raw%20TTML-Apple%20Original-ff8c00?style=flat-square&labelColor=333333" alt="Raw TTML" />
  <img src="https://img.shields.io/badge/Album%20Mode-Batch%20Download-8e44ad?style=flat-square&labelColor=333333" alt="Album Mode" />
</p>

---

Not affiliated with Apple. Requires your own active Apple Music subscription (used only to authenticate your own requests — your token never leaves your machine). Intended for personal use.

## Features

- Accepts any `music.apple.com` song or album URL
- Auto-discovers Apple's current web catalog token — no manual digging required
- Authenticates with your own Apple Music user token, stored locally only
- Exports three formats:
  - **Enhanced LRC** — word-by-word timestamps (when Apple provides word/syllable sync)
  - **Line LRC** — standard line-by-line timestamps
  - **Raw TTML** — Apple's original timed-text markup, unmodified
- **Album mode** — batch-downloads every track with a live progress bar and a results summary (timing type, ISRC, per-track success/failure)
- **Single-track mode** — verbose breakdown: artist, ISRC, timing type, line/segment counts, export audit table
- `--for-audio <file>` — names the output to match an existing local audio file, so media players auto-pair it
- `--meta` — writes a JSON sidecar per track (ISRC, Apple catalog ID, artist/title/album, disc/track number, timing type) for library or database ingestion
- `setup` and `health` subcommands for one-time token setup and environment checks

## Install

```bash
pip install git+https://github.com/worstgirlinamerica/lrc.git
```

Or from a local clone:

```bash
git clone https://github.com/worstgirlinamerica/lrc.git
cd lrc
pip install .
```

This puts an `lrc` command on your PATH — no need to call `python lrc.py`.

## Usage

First-time token setup (stores to `~/.config/lrc/config.json`, permissions locked to your user):

```bash
lrc setup
```

Or supply a token per-run without saving it:

```bash
MUSIC_USER_TOKEN=xxxx lrc <url>
```

Download lyrics:

```bash
lrc https://music.apple.com/us/album/xxxx/123456
```

Skip the interactive format picker and write everything:

```bash
lrc --format all <url>
```

Name the output to match a local audio file:

```bash
lrc --for-audio "~/Music/01 Track Name.mp3" <url>
```

Write ISRC/metadata sidecars alongside the lyric files:

```bash
lrc --meta <url>
```

Check your setup:

```bash
lrc health
```

## Requirements

- Python 3.10+
- An active Apple Music subscription
- `rich`, `InquirerPy` (optional: `pyfiglet` for the banner)

## License

MIT — see [LICENSE](LICENSE).
