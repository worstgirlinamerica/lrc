# lrc

[![Python](https://img.shields.io/badge/python-3.10+-000000?style=for-the-badge&logo=python&logoColor=3776AB&labelColor=000000)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-000000?style=for-the-badge&logo=opensourceinitiative&logoColor=3DA639&labelColor=000000)](LICENSE)
[![Apple Music](https://img.shields.io/badge/Apple%20Music-unofficial-000000?style=for-the-badge&logo=applemusic&logoColor=FA243C&labelColor=000000)](https://music.apple.com)
[![Interface](https://img.shields.io/badge/interface-CLI-000000?style=for-the-badge&logo=gnometerminal&logoColor=4D4D4D&labelColor=000000)](#usage)

[![Format](https://img.shields.io/badge/format-Enhanced%20LRC-000000?style=for-the-badge&labelColor=000000&color=00BFA6)](#features)
[![Format](https://img.shields.io/badge/format-Line%20LRC-000000?style=for-the-badge&labelColor=000000&color=0A84FF)](#features)
[![Format](https://img.shields.io/badge/format-Raw%20TTML-000000?style=for-the-badge&labelColor=000000&color=FF8C00)](#features)
[![Mode](https://img.shields.io/badge/batch-Album%20Mode-000000?style=for-the-badge&labelColor=000000&color=8E44AD)](#features)

A command-line tool that pulls word- or line-timed lyrics directly from Apple Music's catalog and exports them as standard lyric files.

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
