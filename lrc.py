#!/usr/bin/env python3
"""Export timed lyrics from Apple Music."""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from rich.align import Align
from rich.console import Console
from rich.console import Group
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, MofNCompleteColumn
from rich.prompt import Confirm, Prompt
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

console = Console()
AMP_API = "https://amp-api.music.apple.com"
APPLE_HOME = "https://music.apple.com/"
TTML_NS = "{http://www.w3.org/ns/ttml}"
ITUNES_NS = "{http://music.apple.com/lyric-ttml-internal}"
TTM_NS = "{http://www.w3.org/ns/ttml#metadata}"
CONFIG_PATH = Path.home() / ".config" / "lrc" / "config.json"
LEGACY_CONFIG_PATH = Path.home() / ".config" / "mac-lrc-player" / "config.json"


def tagged(tag: str, message: str, *, tag_style: str = "white", message_style: str = "white") -> Text:
    line = Text(f"[{tag}] ", style=tag_style)
    line.append(message, style=message_style)
    return line


def configured_output() -> Path:
    return Path(os.environ.get("OUTPUT_DIR", str(Path.cwd()))).expanduser()


def config_token() -> str:
    for path in (CONFIG_PATH, LEGACY_CONFIG_PATH):
        try:
            value = json.loads(path.read_text(encoding="utf-8")).get("music_user_token", "")
            if str(value).strip():
                return str(value).strip()
        except (OSError, ValueError):
            continue
    return ""


def setup() -> int:
    print_header()
    console.print("\n[bold cyan]lrc setup[/]\n")
    token = Prompt.ask("[cyan]MUSIC_USER_TOKEN[/]", password=True).strip()
    if not token:
        console.print("[red]No token was saved.[/]")
        return 1
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps({"music_user_token": token}, indent=2) + "\n", encoding="utf-8")
    CONFIG_PATH.chmod(stat.S_IRUSR | stat.S_IWUSR)
    console.print(f"[green]✓[/] Saved token to {CONFIG_PATH}")
    return 0


def health() -> int:
    print_header()
    console.print()
    console.print("[bold cyan]lrc health[/]\n")
    checks = []
    try:
        import rich  # noqa: F401
        checks.append((True, "Rich installed"))
    except ImportError:
        checks.append((False, "Rich is missing"))
    try:
        from InquirerPy import inquirer  # noqa: F401
        checks.append((True, "InquirerPy installed"))
    except ImportError:
        checks.append((False, "InquirerPy is missing"))
    token = os.environ.get("MUSIC_USER_TOKEN", "").strip() or config_token()
    checks.append((bool(token), "MUSIC_USER_TOKEN available" if token else "MUSIC_USER_TOKEN not configured"))
    output = configured_output()
    try:
        output.mkdir(parents=True, exist_ok=True)
        checks.append((os.access(output, os.W_OK), f"Output directory writable: {output}"))
    except OSError:
        checks.append((False, f"Output directory unavailable: {output}"))
    for ok, message in checks:
        console.print(f"[green]✓[/] {message}" if ok else f"[red]✗[/] {message}")
    return 0 if all(ok for ok, _ in checks) else 1


def print_header() -> None:
    try:
        import pyfiglet
        title = pyfiglet.figlet_format("LRC", font="slant").rstrip()
    except ImportError:
        title = "LRC"
    console.print(
        Panel(
            Group(
                Align.center(f"[bold cyan]{title}[/]\n"),
                Align.center("[bold white]Apple Music |[/] [italic dim]TTML · Enhanced LRC · LRC[/]"),
            ),
            border_style="cyan",
            padding=(1, 2),
        )
    )
    console.print(Rule(style="cyan", characters="━"))


class LrcError(RuntimeError):
    pass


@dataclass(frozen=True)
class Track:
    id: str
    title: str
    artist: str
    disc: int = 1
    number: int = 1
    isrc: str = ""
    album: str = ""


def seconds(value: str | None) -> float:
    if not value:
        return 0.0
    try:
        values = value.strip().removesuffix("s").split(":")
        return sum(float(part) * 60 ** index for index, part in enumerate(reversed(values)))
    except ValueError:
        return 0.0


def stamp(value: float) -> str:
    centiseconds = max(0, int(round(value * 100)))
    minutes, rest = divmod(centiseconds, 6000)
    secs, hundredths = divmod(rest, 100)
    return f"{minutes:02d}:{secs:02d}.{hundredths:02d}"


def safe_name(value: str, fallback: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", value).strip(" .") or fallback


def parse_url(value: str) -> tuple[str, str, str]:
    parsed = urllib.parse.urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() != "music.apple.com":
        raise LrcError("Paste an Apple Music song or album URL.")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 3 or parts[1] not in {"song", "album"}:
        raise LrcError("That URL does not contain an Apple Music song or album ID.")
    storefront = parts[0].lower() if len(parts[0]) == 2 else "us"
    kind, item_id = parts[1], parts[-1]
    linked_song = urllib.parse.parse_qs(parsed.query).get("i", [""])[0]
    if kind == "album" and linked_song.isdigit():
        kind, item_id = "song", linked_song
    if not item_id.isdigit():
        raise LrcError("The Apple Music catalog ID in that URL is invalid.")
    return storefront, kind, item_id


def load_mut(argument: str | None) -> str:
    if argument:
        return argument.strip()
    for key in ("MUSIC_USER_TOKEN", "APPLE_MUSIC_USER_TOKEN"):
        if os.environ.get(key, "").strip():
            return os.environ[key].strip()
    if value := config_token():
        return value
    token = Prompt.ask(
        "[bold pink]Apple Music user token[/] (input is hidden; stored only on this Mac)",
        password=True,
    ).strip()
    if not token:
        raise LrcError("An Apple Music user token is required.")
    if Confirm.ask("Remember it in ~/.config/lrc/config.json?", default=True):
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps({"music_user_token": token}, indent=2) + "\n", encoding="utf-8")
        CONFIG_PATH.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return token


def request_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def developer_token() -> str:
    pending, visited = [APPLE_HOME], set()
    token_pattern = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
    while pending and len(visited) < 25:
        url = pending.pop(0)
        if url in visited:
            continue
        visited.add(url)
        try:
            document = request_text(url)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError):
            continue
        for token in token_pattern.findall(document):
            try:
                payload = token.split(".")[1] + "=" * (-len(token.split(".")[1]) % 4)
                expiry = json.loads(__import__("base64").urlsafe_b64decode(payload)).get("exp", 0)
                if float(expiry) > time.time() + 60:
                    return token
            except (ValueError, KeyError):
                continue
        for source in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', document, re.I):
            candidate = urllib.parse.urljoin(url, source)
            if candidate not in visited and candidate not in pending:
                pending.append(candidate)
    raise LrcError("Could not discover Apple's current catalog token. Try again in a minute.")


def api_request(path: str, token: str, mut: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    query = urllib.parse.urlencode(params or {})
    headers = {
        "authorization": f"Bearer {token}",
        "music-user-token": mut,
        "origin": APPLE_HOME.rstrip("/"),
        "referer": APPLE_HOME,
    }
    if cookie_header := os.environ.get("APPLE_MUSIC_COOKIE_HEADER", "").strip():
        headers["cookie"] = cookie_header
    request = urllib.request.Request(
        f"{AMP_API}{path}" + (f"?{query}" if query else ""),
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in {401, 403}:
            raise LrcError("Apple rejected the user token. Update it and try again.") from error
        if error.code == 404:
            raise LrcError("Apple has no lyrics endpoint for that item.") from error
        raise LrcError(f"Apple request failed (HTTP {error.code}).") from error


def tracks_for(url: str, token: str, mut: str) -> tuple[list[Track], str, str]:
    storefront, kind, item_id = parse_url(url)
    if kind == "song":
        item = (api_request(f"/v1/catalog/{storefront}/songs/{item_id}", token, mut, {"l": "en-US"}).get("data") or [{}])[0]
        attrs = item.get("attributes") or {}
        return [Track(
            id=item_id,
            title=str(attrs.get("name") or item_id),
            artist=str(attrs.get("artistName") or "Unknown Artist"),
            disc=int(attrs.get("discNumber") or 1),
            number=int(attrs.get("trackNumber") or 1),
            isrc=str(attrs.get("isrc") or ""),
            album=str(attrs.get("albumName") or ""),
        )], str(attrs.get("name") or item_id), storefront

    item = (api_request(f"/v1/catalog/{storefront}/albums/{item_id}", token, mut, {"include": "tracks", "l": "en-US"}).get("data") or [{}])[0]
    attrs = item.get("attributes") or {}
    album_name = str(attrs.get("name") or item_id)
    rows = ((item.get("relationships") or {}).get("tracks") or {}).get("data") or []

    disc_numbers = {int((row.get("attributes") or {}).get("discNumber") or 1) for row in rows if str(row.get("id") or "").isdigit()}
    multi_disc = len(disc_numbers) > 1

    tracks = []
    for index, row in enumerate(rows, 1):
        if not str(row.get("id") or "").isdigit():
            continue
        ra = row.get("attributes") or {}
        tracks.append(Track(
            id=str(row.get("id")),
            title=str(ra.get("name") or "Unknown Track"),
            artist=str(ra.get("artistName") or attrs.get("artistName") or "Unknown Artist"),
            disc=int(ra.get("discNumber") or 1),
            number=int(ra.get("trackNumber") or index),
            isrc=str(ra.get("isrc") or ""),
            album=album_name,
        ))

    if not tracks:
        raise LrcError("Apple returned an album without tracks.")
    return tracks, album_name, storefront, multi_disc  # type: ignore[return-value]


def ttml_for(track: Track, storefront: str, token: str, mut: str) -> str:
    errors: list[LrcError] = []
    for endpoint in ("syllable-lyrics", "lyrics"):
        try:
            item = (api_request(
                f"/v1/catalog/{storefront}/songs/{track.id}/{endpoint}",
                token, mut, {"l": "en-US"},
            ).get("data") or [{}])[0]
        except LrcError as error:
            errors.append(error)
            continue
        attrs = item.get("attributes") or {}
        ttml = attrs.get("ttml") or next(iter((attrs.get("ttmlLocalizations") or {}).values()), None)
        if ttml:
            return str(ttml)
    if errors and all("rejected the user token" in str(error) for error in errors):
        raise errors[0]
    raise LrcError("Apple did not expose timed TTML lyrics for this track.")


def ttml_timing(ttml: str) -> str:
    """Return 'Word' or 'Line' from the root itunes:timing attribute."""
    try:
        root = ET.fromstring(ttml)
        return str(root.attrib.get(ITUNES_NS + "timing") or "Line").strip()
    except ET.ParseError:
        return "Line"


def paragraphs(ttml: str) -> list[tuple[float, float | None, str, str, list[tuple[float, str, str, str]]]]:
    try:
        root = ET.fromstring(ttml)
    except ET.ParseError as error:
        raise LrcError(f"Apple returned malformed TTML: {error}") from error
    result = []
    for section in root.iter(TTML_NS + "div"):
        part = str(section.attrib.get(ITUNES_NS + "songPart") or "")
        for paragraph in section.findall(TTML_NS + "p"):
            spans: list[tuple[float, str, str, str]] = []
            def collect(node: ET.Element, inherited_role: str = "") -> None:
                for child in list(node):
                    if child.tag != TTML_NS + "span":
                        continue
                    role = str(child.attrib.get(TTM_NS + "role") or inherited_role)
                    if child.get("begin") is not None and child.text:
                        spans.append((seconds(child.get("begin")), child.text, role, child.tail or ""))
                    collect(child, role)
            collect(paragraph)
            text = "".join(paragraph.itertext()).strip()
            if text:
                result.append((seconds(paragraph.get("begin")), seconds(paragraph.get("end")) if paragraph.get("end") else None, part, text, spans))
    return result


def elrc(ttml: str) -> str:
    lines = []
    for begin, end, part, text, spans in paragraphs(ttml):
        if part:
            lines.append(f"# section: {part}")
        timed = "".join(f"<{stamp(word_time)}>{word}{tail}" for word_time, word, _, tail in spans)
        if timed:
            lines.append(f"[{stamp(begin)}]{timed}" + (f"<{stamp(end)}>" if end is not None else ""))
        else:
            lines.append(f"[{stamp(begin)}]{text}")
    return "\n".join(lines) + "\n"


def line_lrc(ttml: str) -> str:
    return "\n".join(f"[{stamp(begin)}]{text}" for begin, _, _, text, _ in paragraphs(ttml)) + "\n"


def audit_single(ttml: str, track: Track, formats: list[str]) -> None:
    """Print the per-track audit table — only used for single-track downloads."""
    rows = paragraphs(ttml)
    word_spans = [span for _, _, _, _, spans in rows for span in spans]
    backgrounds = [span for span in word_spans if span[2] == "x-bg"]
    ordered = sorted((begin, end) for begin, end, _, _, _ in rows if end is not None)
    overlaps = sum(1 for index, (begin, _) in enumerate(ordered[1:], 1) if begin < ordered[index - 1][1])
    root = ET.fromstring(ttml)
    labels = {("ttml",): "Lyric TTML Internal", ("enhanced",): "Enhanced LRC", ("line",): "Line LRC"}
    format_title = labels.get(tuple(formats), "All Formats")
    table = Table(title=f"{format_title} · {track.artist} — {track.title}", border_style="bright_magenta")
    table.add_column("Lyric TTML Internal", style="bold cyan")
    table.add_column("Export Details", style="white")
    table.add_row(f"itunes:timing = {root.attrib.get(ITUNES_NS + 'timing', 'unknown')}", "Enhanced LRC word tags + explicit paragraph end tags")
    table.add_row(f"{len(rows)} <p> lyric paragraphs", f"{len(rows)} independently timed lines")
    table.add_row(f"{len(word_spans)} timed leaf <span>s", f"{len(word_spans)} word timestamps")
    table.add_row(f"{len(backgrounds)} x-bg background-vocal spans", "Parentheses/text and their timings remain intact")
    table.add_row(f"{overlaps} overlapping paragraph starts", "Both lines stay active until their own Apple end time")
    console.print(table)


def write_track(
    track: Track,
    ttml: str,
    formats: list[str],
    output: Path,
    prefix: str = "",
    base_name: str | None = None,
    emit_meta: bool = False,
) -> list[Path]:
    base = output / (base_name or f"{prefix}{safe_name(track.title, track.id)}")
    written = []
    for fmt in formats:
        if fmt == "enhanced":
            path, body = base.with_suffix(".lrc"), elrc(ttml)
        elif fmt == "line":
            path, body = base.with_name(base.name + ".line.lrc"), line_lrc(ttml)
        elif fmt == "ttml":
            path, body = base.with_suffix(".ttml"), ttml
        else:
            continue
        path.write_text(body, encoding="utf-8")
        written.append(path)

    if emit_meta and track.isrc:
        meta_obj = {
            "isrc": track.isrc,
            "apple_id": track.id,
            "artist": track.artist,
            "title": track.title,
            "album": track.album,
            "disc": track.disc,
            "number": track.number,
            "timing": ttml_timing(ttml),
        }
        meta_dir = output / "meta"
        meta_dir.mkdir(exist_ok=True)
        stem = base_name or f"{prefix}{safe_name(track.title, track.id)}"
        json_path = meta_dir / (stem + ".json")
        json_path.write_text(json.dumps(meta_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(json_path)

    return written


def select_formats() -> list[str]:
    selected = inquirer.select(
        message="Select output format:",
        choices=[
            Choice(name="Raw TTML", value="ttml"),
            Choice(name="Enhanced LRC", value="enhanced"),
            Choice(name="Line LRC", value="line"),
            Choice(name="All Formats", value="all"),
        ],
    ).execute()
    console.print()
    return ["enhanced", "line", "ttml"] if selected == "all" else [selected]


def process(
    url: str,
    mut: str,
    output: Path,
    formats: list[str] | None,
    sidecar_for: Path | None,
    emit_meta: bool = False,
) -> None:
    console.print(tagged("Apple", "Extracting URL: " + url, message_style="italic dim"))
    with console.status("[cyan]Finding Apple's catalog token…[/]"):
        token = developer_token()
    console.print(tagged("Apple", "Reading catalog metadata"))
    with console.status("[cyan]Resolving Apple Music item…[/]"):
        result = tracks_for(url, token, mut)

    # tracks_for returns 3-tuple for songs, 4-tuple for albums
    if len(result) == 4:
        tracks, title, storefront, multi_disc = result
    else:
        tracks, title, storefront = result
        multi_disc = False

    count = len(tracks)
    is_album = count > 1
    console.print(tagged("Info", f"{title} · {count} track{'s' if count != 1 else ''}", message_style="white"))

    if sidecar_for and count != 1:
        raise LrcError("--for-audio is for one song. Use an album link without it to create an album lyric folder.")

    fetched = []
    failures = []

    if is_album:
        with Progress(
            SpinnerColumn(),
            TextColumn("[cyan]{task.description}[/]"),
            BarColumn(),
            MofNCompleteColumn(),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task("Fetching lyrics…", total=count)
            for track in tracks:
                progress.update(task, description=f"[cyan]{track.title}[/]")
                try:
                    raw = ttml_for(track, storefront, token, mut)
                    timing = ttml_timing(raw)
                    fetched.append((track, raw, timing))
                except LrcError as error:
                    failures.append((track, str(error)))
                progress.advance(task)

        word_tracks  = [(t, r) for t, r, tm in fetched if tm == "Word"]
        line_tracks  = [(t, r) for t, r, tm in fetched if tm != "Word"]
        table = Table(title=f"{title}", border_style="bright_magenta", show_header=True)
        table.add_column("#",      style="dim", width=4)
        table.add_column("Track",  style="bold white")
        table.add_column("Timing", style="cyan")
        table.add_column("ISRC",   style="dim")
        for track, raw, timing in fetched:
            color = "green" if timing == "Word" else "yellow"
            table.add_row(
                f"{track.disc}-{track.number}" if multi_disc else str(track.number),
                track.title,
                f"[{color}]{timing}[/{color}]",
                track.isrc or "—",
            )
        for track, err in failures:
            table.add_row(str(track.number), track.title, "[red]No lyrics[/red]", track.isrc or "—")
        console.print(table)
        console.print(tagged("Info", f"{len(word_tracks)} Word · {len(line_tracks)} Line · {len(failures)} no lyrics", message_style="dim"))

    else:
        track = tracks[0]
        try:
            with console.status("[cyan]Requesting Apple TTML…[/]"):
                raw = ttml_for(track, storefront, token, mut)
            timing = ttml_timing(raw)
            parsed = paragraphs(raw)
            segment_count = sum(len(spans) for *_, spans in parsed)
            timing_label = "Word-Synced" if timing == "Word" else "Line-Synced"
            available = ["Raw TTML", "Line LRC"]
            if timing == "Word":
                available.insert(1, "Enhanced LRC")
            console.print(tagged("Info", f"Artist: {track.artist}", message_style="white"))
            console.print(tagged("Info", f"ISRC: {track.isrc or '—'}", message_style="dim"))
            console.print(tagged("Info", f"Timing: {timing_label} · {len(parsed):,} lines · {segment_count:,} timed segments", message_style="italic dim"))
            console.print(tagged("Info", "Formats Available: " + " · ".join(available), message_style="italic dim"))
            fetched.append((track, raw, timing))
        except LrcError as error:
            failures.append((track, str(error)))
            console.print(tagged("Error", f"{error}", tag_style="red"))

    if not fetched:
        return

    selected = formats or select_formats()
    console.print()

    target = sidecar_for.parent if sidecar_for else (
        output if not is_album else output / safe_name(title, "Apple Music Lyrics")
    )
    target.mkdir(parents=True, exist_ok=True)

    saved = 0
    for track, raw, timing in fetched:
        try:
            if not is_album:
                audit_single(raw, track, selected)
                console.print(tagged("Download", "Writing output files"))

            if is_album:
                prefix = f"{track.disc:02d}-{track.number:02d} - " if multi_disc else f"{track.number:02d} - "
            else:
                prefix = ""

            paths = write_track(
                track, raw, selected, target, prefix,
                sidecar_for.stem if sidecar_for else None,
                emit_meta=emit_meta,
            )
            for path in paths:
                size = path.stat().st_size if path.exists() else 0
                console.print(tagged("Done", f"Saved {path} · {size:,} bytes", tag_style="green"))
            saved += 1
        except LrcError as error:
            failures.append((track, str(error)))
            console.print(tagged("Error", f"{track.title}: {error}", tag_style="red"))

    if is_album:
        console.print()
        console.print(tagged("Done", f"{saved}/{count} tracks saved to {target}", tag_style="green"))

    if failures:
        console.print(f"[yellow]{len(failures)} track(s) failed.[/]")
        for track, err in failures:
            console.print(f"  [dim]· {track.title}:[/] {err}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Apple internal TTML lyric workbench")
    parser.add_argument("url", nargs="?", help="Apple Music song or album URL")
    parser.add_argument("--mut", help="Apple Music user token (otherwise env/config is used)")
    parser.add_argument("--cookies", type=Path, help="Tab-delimited Apple Music browser-cookie export")
    parser.add_argument("-o", "--output", type=Path, default=configured_output(), help="Destination directory")
    parser.add_argument("--for-audio", type=Path, help="Write sidecars beside this local audio file using its exact filename")
    parser.add_argument("--format", choices=("enhanced", "line", "ttml", "all"), help="Skip the chooser; 'all' writes every format")
    parser.add_argument("--meta", action="store_true", help="Write ISRC sidecar JSON files into a meta/ subfolder (for DB ingestion)")
    args = parser.parse_args()
    if args.url == "health":
        return health()
    if args.url == "setup":
        return setup()
    print_header()
    try:
        mut = args.mut.strip() if args.mut else ""
        if not mut:
            mut = load_mut(None)
        formats = ["enhanced", "line", "ttml"] if args.format == "all" else ([args.format] if args.format else None)
        url = args.url
        if not url:
            url = Prompt.ask("[bold cyan]URL[/]").strip()
        if url.lower() in {"q", "quit", "exit"}:
            return 0
        try:
            audio = args.for_audio.expanduser() if args.for_audio else None
            if audio and not audio.is_file():
                raise LrcError(f"Audio file not found: {audio}")
            process(url, mut, args.output.expanduser(), formats, audio, emit_meta=args.meta)
        except LrcError as error:
            console.print(f"[bold red]Oops:[/] {error}")
        return 0
    except (KeyboardInterrupt, EOFError):
        console.print("\n[dim]Cancelled.[/]")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
