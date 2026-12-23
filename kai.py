#!/usr/bin/env python3
"""
Kai v2.3 - a beautiful terminal interface for Hemanth's local Ollama model.

Usage:
    py kai.py --fast              # thinking off, everyday chat
    py kai.py --think             # thinking on, hard problems
    py kai.py --fast "question"   # one-shot answer, then exit

Requires:  py -m pip install rich prompt_toolkit
Ollama must be running with a model named "kai".
"""

import argparse
import html as html_lib
import json
import math
import os
import webbrowser
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from rich.columns import Columns
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.align import Align
from rich.panel import Panel
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
    from prompt_toolkit.formatted_text import HTML
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.styles import Style

    HAS_PROMPT_TOOLKIT = True
except ImportError:
    HAS_PROMPT_TOOLKIT = False

OLLAMA_CHAT_URL = "http://localhost:11434/api/chat"
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"
MODEL = "kai"
USER_NAME = "Hemanth"

console = Console()

# Kai's logo: a big striped K with an orbit swoosh and sparkle,
# next to a striped gradient KAI wordmark. Blue stays the main colour,
# Blue stays the main colour, purple/magenta matching.
FONT = {
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
}

# purple -> blue -> cyan
GRADIENT_STOPS = [(168, 85, 247), (99, 102, 241), (59, 130, 246), (34, 211, 238)]


def gradient_colour(position: float) -> str:
    """position 0..1 across the artwork -> an rgb() style string."""
    position = max(0.0, min(1.0, position))
    scaled = position * (len(GRADIENT_STOPS) - 1)
    index = min(int(scaled), len(GRADIENT_STOPS) - 2)
    frac = scaled - index
    a, b = GRADIENT_STOPS[index], GRADIENT_STOPS[index + 1]
    r, g, bl = (round(a[i] + (b[i] - a[i]) * frac) for i in range(3))
    return f"rgb({r},{g},{bl})"


def cyclic_colour(position: float) -> str:
    """Gradient that wraps smoothly, so it can flow forever."""
    stops = GRADIENT_STOPS + [GRADIENT_STOPS[0]]
    position = position % 1.0
    scaled = position * (len(stops) - 1)
    index = min(int(scaled), len(stops) - 2)
    frac = scaled - index
    a, b = stops[index], stops[index + 1]
    r, g, bl = (round(a[i] + (b[i] - a[i]) * frac) for i in range(3))
    return f"rgb({r},{g},{bl})"


def _draw_word(canvas, word, x0, y0, phase, pixel_width=2):
    height, width = len(canvas), len(canvas[0])
    # 3D extrusion: dark purple shadow copies stepping down-right.
    for depth in (3, 2, 1):
        shade = {3: "rgb(46,16,101)", 2: "rgb(76,29,149)", 1: "rgb(109,40,217)"}[depth]
        x = x0 + depth
        for ch in word:
            for row_index, row in enumerate(FONT[ch]):
                for col, bit in enumerate(row):
                    if bit == "1":
                        for px in range(pixel_width):
                            cx, cy = x + col * pixel_width + px, y0 + row_index + 1
                            if 0 <= cx < width and 0 <= cy < height:
                                canvas[cy][cx] = ("▓", shade)
            x += 5 * pixel_width + 2
    # Bright striped face with a gradient wave flowing across it.
    total = len(word) * (5 * pixel_width + 2)
    x = x0
    for ch in word:
        for row_index, row in enumerate(FONT[ch]):
            for col, bit in enumerate(row):
                if bit == "1":
                    glyph = "█" if row_index % 2 == 0 else "▬"
                    for px in range(pixel_width):
                        cx, cy = x + col * pixel_width + px, y0 + row_index
                        if 0 <= cx < width and 0 <= cy < height:
                            pos = (cx - x0) / total + phase * 0.06
                            canvas[cy][cx] = (glyph, f"bold {cyclic_colour(pos)}")
        x += 5 * pixel_width + 2


def render_art(phase: float, wide: bool = True) -> Text:
    """Animated 3D K logo + KAI wordmark. phase advances every frame."""
    width = 66 if wide else 40
    height = 9
    canvas = [[(" ", "") for _ in range(width)] for _ in range(height)]

    if wide:
        _draw_word(canvas, "K", 3, 1, phase)
        _draw_word(canvas, "KAI", 24, 1, phase)
        # Orbit ring around the K logo, with a sparkle travelling on it.
        cx, cy, rx, ry = 8, 4, 8, 4
        for step in range(40):
            angle = step / 40 * 2 * math.pi
            ox, oy = round(cx + rx * math.cos(angle)), round(cy + ry * math.sin(angle))
            if 0 <= ox < width and 0 <= oy < height and canvas[oy][ox][0] == " ":
                canvas[oy][ox] = ("·", "rgb(99,102,241)")
        for trail in range(6):
            angle = phase * 0.55 - trail * 0.16
            ox, oy = round(cx + rx * math.cos(angle)), round(cy + ry * math.sin(angle))
            if 0 <= ox < width and 0 <= oy < height:
                if trail == 0:
                    canvas[oy][ox] = ("✦", "bold rgb(34,211,238)")
                elif canvas[oy][ox][0] in (" ", "·"):
                    canvas[oy][ox] = ("•", "rgb(168,85,247)")
        # Twinkling sparkles near the wordmark.
        for i, (sx, sy) in enumerate(((62, 0), (58, 8), (22, 0))):
            if int(phase * 2 + i) % 3 != 0:
                canvas[sy][sx] = ("✦", "bold rgb(168,85,247)")
    else:
        _draw_word(canvas, "KAI", 2, 1, phase)

    text = Text()
    for row in canvas:
        for char, style in row:
            text.append(char, style=style or None)
        text.append("\n")
    return text


THEMES = ["cyan", "magenta", "green", "yellow"]
theme_index = 0


def accent() -> str:
    return THEMES[theme_index]


def greeting() -> str:
    hour = datetime.now().hour
    if hour < 4:
        return "Still awake"
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    if hour < 21:
        return "Good evening"
    return "Good night"


def ollama_status() -> tuple[bool, bool]:
    """Return (ollama_running, kai_model_present)."""
    try:
        with urllib.request.urlopen(OLLAMA_TAGS_URL, timeout=2) as response:
            data = json.loads(response.read().decode("utf-8"))
        names = [m.get("name", "") for m in data.get("models", [])]
        return True, any(n == MODEL or n.startswith(MODEL + ":") for n in names)
    except Exception:
        return False, False


def boot_sequence(think: bool) -> tuple[bool, bool]:
    console.print("[bold cyan][ INFO ][/bold cyan]   Initializing KAI...")
    time.sleep(0.25)
    console.print("[bold cyan][ INFO ][/bold cyan]   Loading your AI companion...")
    running, model_present = ollama_status()
    time.sleep(0.25)
    if running and model_present:
        console.print("[bold green][ SUCCESS ][/bold green]  Ready.")
    elif running:
        console.print("[bold yellow][ WARNING ][/bold yellow]  Ollama is up, "
                      "but the kai model is missing.")
    else:
        console.print("[bold red][ ERROR ][/bold red]  Ollama is not running. "
                      "Open the Ollama app.")
    console.print()
    return running, model_present


def gradient_rule() -> Text:
    width = max(20, console.width - 2)
    rule = Text()
    for x in range(width):
        rule.append("─", style=gradient_colour(x / width))
    return rule


def show_header(think: bool, animate: bool = True) -> None:
    if animate:
        running, model_present = boot_sequence(think)
    else:
        running, model_present = ollama_status()

    mode_label = "Thinking" if think else "Fast"
    if running and model_present:
        status = Text("Online  ●", style="bold green")
    elif running:
        status = Text("Model missing  ●", style="bold yellow")
    else:
        status = Text("Offline  ●", style="bold red")

    info = Table.grid(padding=(0, 1))
    info.add_column(style="rgb(168,85,247)")
    info.add_column(style="dim")
    info.add_column()
    info.add_row("◉", "Model", Text("KAI Core v2.3", style="bold white"))
    info.add_row("⚡", "Mode", Text(mode_label, style="white"))
    info.add_row("◎", "Access", Text("Local • Private", style="white"))
    info.add_row("☺", "Status", status)
    info_panel = Panel(info, border_style="rgb(99,102,241)", padding=(0, 2))

    wide = console.width >= 70
    show_info_side = console.width >= 112

    def header_frame(phase: float):
        art = Group(
            render_art(phase, wide=wide),
            Text(" " * 24 + ">  Your AI Companion  <" if wide
                 else ">  Your AI Companion  <",
                 style="bold rgb(168,85,247)"),
        )
        if show_info_side:
            return Columns([art, info_panel], padding=(0, 3), expand=False)
        return art

    if animate:
        # The 3D logo intro: flowing gradient, orbiting sparkle, ~2.6s.
        started = time.time()
        with Live(header_frame(0), console=console,
                  refresh_per_second=20) as live:
            while time.time() - started < 2.6:
                live.update(header_frame(time.time() - started))
                time.sleep(0.05)
    else:
        console.print(header_frame(1.0))
    if not show_info_side:
        console.print(info_panel)

    console.print()
    console.print(gradient_rule())
    console.print()
    for line in (
        "Knows your context.",
        "Helps you build faster.",
        "Always by your side.",
    ):
        console.print(f"[bold rgb(34,211,238)]>[/bold rgb(34,211,238)]  {line}")
    console.print()
    now = datetime.now()
    console.print(
        f"[dim]{greeting()}, {USER_NAME}  •  "
        f"{now:%a %d %b %Y}  •  {now:%I:%M %p}  •  "
        f"/help  /mode  /theme  /animate  /clear  /bye[/dim]"
    )
    console.print()


def show_user_message(question: str) -> None:
    stamp = datetime.now().strftime("%I:%M %p")
    width = max(30, min(console.width * 3 // 4, len(question) + 8))
    panel = Panel(
        Text(question, style="bold white"),
        title=f"[bold cyan] YOU [/bold cyan][dim]• {stamp} [/dim]",
        title_align="right",
        border_style="cyan",
        padding=(0, 2),
        width=width,
    )
    console.print(Align.right(panel))
    console.print()


def stream_reply(messages: list, think: bool):
    payload = json.dumps(
        {"model": MODEL, "messages": messages, "stream": True, "think": think}
    ).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_CHAT_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    thinking = ""
    answer = ""
    speech_buffer = ""
    stats = ""
    stats_data = {"tokens": 0, "speed": 0.0, "elapsed": 0.0}
    started = time.time()

    def render() -> Panel:
        parts = []
        if thinking.strip():
            parts.append(
                Panel(
                    Text(thinking.strip(), style="dim italic"),
                    title="[magenta] thinking [/magenta]",
                    title_align="left",
                    border_style="magenta",
                    padding=(0, 1),
                )
            )
        if answer.strip():
            parts.append(Markdown(answer))
        if not parts:
            label = "Kai is thinking deeply..." if think else "Kai is typing..."
            parts.append(Spinner("dots", text=label, style="bright_magenta"))
        mode = "THINKING" if think else "FAST"
        return Panel(
            Group(*parts),
            title=f"[bold bright_magenta] ◆ KAI [/bold bright_magenta]"
                  f"[dim]• {mode} [/dim]",
            title_align="left",
            subtitle=f"[dim]{stats}[/dim]" if stats else None,
            subtitle_align="right",
            border_style="bright_magenta",
            padding=(0, 2),
        )

    try:
        with urllib.request.urlopen(request) as response:
            with Live(render(), console=console, refresh_per_second=12) as live:
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    message = chunk.get("message", {})
                    thinking += message.get("thinking", "") or ""
                    piece = message.get("content", "") or ""
                    answer += piece
                    if voice_on and piece:
                        speech_buffer += piece
                        # Speak each finished sentence immediately,
                        # while the rest is still typing.
                        while True:
                            match = re.search(r"[.!?\n]", speech_buffer)
                            if not match or match.end() < 12:
                                break
                            sentence = speech_buffer[:match.end()]
                            speech_buffer = speech_buffer[match.end():]
                            if sentence.strip():
                                speak(sentence)
                    if chunk.get("done"):
                        if voice_on and speech_buffer.strip():
                            speak(speech_buffer)
                            speech_buffer = ""
                        elapsed = time.time() - started
                        eval_count = chunk.get("eval_count") or 0
                        eval_ns = chunk.get("eval_duration") or 0
                        stats_data["tokens"] = eval_count
                        stats_data["elapsed"] = elapsed
                        if eval_count and eval_ns:
                            speed = eval_count / (eval_ns / 1e9)
                            stats_data["speed"] = speed
                            stats = f"{speed:.0f} tok/s  •  {elapsed:.1f}s  •  local"
                        else:
                            stats = f"{elapsed:.1f}s  •  local"
                    live.update(render())
    except KeyboardInterrupt:
        console.print("[dim]stopped[/dim]")
    except urllib.error.URLError:
        console.print(
            Panel(
                "Could not reach Ollama at localhost:11434.\n"
                "Open the Ollama app first, then run kai again.",
                title="[red] Kai is offline [/red]",
                border_style="red",
                padding=(0, 2),
            )
        )
        return "", stats_data

    console.print()
    return answer, stats_data



CHATS_DIR = Path.home() / "KaiChats"


def notice(text: str, colour: str = "cyan") -> None:
    console.print(Panel(text, border_style=colour, padding=(0, 2)))
    console.print()


def save_chat(messages: list, name: str = "") -> None:
    if not any(m["role"] != "system" for m in messages):
        notice("Nothing to save yet. Chat with Kai first.", "yellow")
        return
    CHATS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") if name else ""
    filename = f"{safe}-{stamp}.md" if safe else f"kai-chat-{stamp}.md"
    path = CHATS_DIR / filename
    lines = [f"# Kai chat — {datetime.now():%d %b %Y, %I:%M %p}", ""]
    for message in messages:
        if message["role"] == "system":
            continue
        who = "You" if message["role"] == "user" else "Kai"
        lines += [f"## {who}", "", message["content"], ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    notice(f"Saved chat to [bold]{path}[/bold]", "green")


def list_chats() -> None:
    if not CHATS_DIR.exists() or not any(CHATS_DIR.glob("*.md")):
        notice("No saved chats yet. Use /save after a conversation.", "yellow")
        return
    files = sorted(CHATS_DIR.glob("*.md"), reverse=True)[:15]
    listing = "\n".join(f"• {f.name}" for f in files)
    notice(f"Saved chats in {CHATS_DIR}:\n{listing}")


def copy_text(text: str) -> None:
    if not text:
        notice("Nothing to copy yet.", "yellow")
        return
    for command in (["clip"], ["pbcopy"], ["xclip", "-selection", "clipboard"]):
        try:
            subprocess.run(command, input=text.encode("utf-8"),
                           check=True, timeout=5)
            notice("Copied Kai's last answer to your clipboard.", "green")
            return
        except Exception:
            continue
    notice("Could not access the clipboard on this system.", "red")


def save_last_code(answer: str, name: str = "") -> None:
    blocks = re.findall(r"```(\w*)\n(.*?)```", answer, re.DOTALL)
    if not blocks:
        notice("Kai's last answer has no code block to save.", "yellow")
        return
    language, code = blocks[-1]
    extensions = {"python": "py", "py": "py", "java": "java", "c": "c",
                  "cpp": "cpp", "javascript": "js", "js": "js",
                  "html": "html", "css": "css", "sql": "sql"}
    ext = extensions.get(language.lower(), "txt")
    CHATS_DIR.mkdir(parents=True, exist_ok=True)
    filename = name if name else f"kai-code-{datetime.now():%H%M%S}.{ext}"
    path = CHATS_DIR / filename
    path.write_text(code.strip() + "\n", encoding="utf-8")
    notice(f"Saved code to [bold]{path}[/bold]", "green")


def read_attachment(raw_path: str):
    path = Path(raw_path.strip().strip('"')).expanduser()
    if not path.exists() or not path.is_file():
        notice(f"File not found: {path}", "red")
        return None
    if path.stat().st_size > 200_000:
        notice("That file is over 200 KB. Kai works best with smaller files.",
               "yellow")
        return None
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception as error:
        notice(f"Could not read that file: {error}", "red")
        return None
    notice(f"Attached [bold]{path.name}[/bold] "
           f"({len(content):,} characters). Ask your question now.", "green")
    return path.name, content[:30_000]



# ---------- Live internet features (only used when online) ----------

USER_AGENT = {"User-Agent": "Mozilla/5.0 (Kai local assistant)"}


def fetch_text(url: str, timeout: int = 12) -> str:
    request = urllib.request.Request(url, headers=USER_AGENT)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="ignore")


def fetch_weather(city: str) -> str:
    url = "https://wttr.in/" + urllib.parse.quote(city) + "?format=j1"
    data = json.loads(fetch_text(url))
    current = data["current_condition"][0]
    area = data.get("nearest_area", [{}])[0]
    place = area.get("areaName", [{"value": city}])[0]["value"]
    region = area.get("region", [{"value": ""}])[0]["value"]
    today = data.get("weather", [{}])[0]
    rain = max(
        (int(h.get("chanceofrain", 0)) for h in today.get("hourly", [])),
        default=0,
    )
    return (
        f"Live weather for {place}, {region} right now: "
        f"{current['weatherDesc'][0]['value']}, {current['temp_C']}°C "
        f"(feels like {current['FeelsLikeC']}°C), "
        f"humidity {current['humidity']}%, "
        f"wind {current['windspeedKmph']} km/h. "
        f"Today: {today.get('mintempC', '?')}–{today.get('maxtempC', '?')}°C, "
        f"rain chance up to {rain}%."
    )


def fetch_web_results(query: str, limit: int = 5) -> str:
    url = "https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote(query)
    page = fetch_text(url)
    links = re.findall(
        r'''<a[^>]+href=["']([^"']+)["'][^>]*class=['"]result-link['"][^>]*>(.*?)</a>''',
        page, re.DOTALL,
    )
    snippets = re.findall(
        r"<td class='result-snippet'>(.*?)</td>", page, re.DOTALL
    )

    def clean(fragment: str) -> str:
        text = re.sub(r"<[^>]+>", "", fragment)
        return html_lib.unescape(text).strip()

    results = []
    for index, (href, title) in enumerate(links[:limit]):
        snippet = clean(snippets[index]) if index < len(snippets) else ""
        href = html_lib.unescape(href)
        if "uddg=" in href:
            href = urllib.parse.unquote(href.split("uddg=", 1)[1].split("&")[0])
        results.append(f"{index + 1}. {clean(title)}\n   {snippet}\n   {href}")
    if not results:
        raise ValueError("No web results found for that search.")
    return "\n".join(results)


def fetch_page_text(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    page = fetch_text(url)
    page = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page,
                  flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", page)
    text = html_lib.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 50:
        raise ValueError("Could not extract readable text from that page.")
    return text[:12_000]




# ---------- Automatic browsing (v2.1) ----------
# Kai now uses the internet by itself in normal chat:
# pasted links are fetched, current-info questions trigger a web search.

URL_PATTERN = re.compile(r"https?://[^\s<>\"']+|www\.[^\s<>\"']+")

LIVE_INFO_PATTERN = re.compile(
    r"\b(weather|temperature|rain|news|latest|today|tonight|tomorrow|"
    r"current|currently|right now|price|cost of|score|who won|match|"
    r"stock|share price|exchange rate|trending|release date|launched|"
    r"this week|this month|happening|update on|updates on)\b",
    re.IGNORECASE,
)

_online_cache = {"value": None, "checked_at": 0.0}


def is_online() -> bool:
    """Quick connectivity check, cached for 30 seconds."""
    now = time.time()
    if _online_cache["value"] is not None and now - _online_cache["checked_at"] < 30:
        return _online_cache["value"]
    try:
        fetch_text("https://lite.duckduckgo.com/", timeout=4)
        _online_cache.update(value=True, checked_at=now)
    except Exception:
        _online_cache.update(value=False, checked_at=now)
    return _online_cache["value"]


def extract_urls(text: str) -> list:
    urls = []
    for match in URL_PATTERN.findall(text):
        url = match.rstrip(").,]")
        if url.startswith("www."):
            url = "https://" + url
        if url not in urls:
            urls.append(url)
    return urls


def drive_direct_url(url: str) -> str:
    """Convert Google Drive/Docs links into directly readable exports."""
    doc = re.search(r"docs\.google\.com/document/d/([\w-]+)", url)
    if doc:
        return f"https://docs.google.com/document/d/{doc.group(1)}/export?format=txt"
    sheet = re.search(r"docs\.google\.com/spreadsheets/d/([\w-]+)", url)
    if sheet:
        return f"https://docs.google.com/spreadsheets/d/{sheet.group(1)}/export?format=csv"
    file_match = re.search(r"drive\.google\.com/file/d/([\w-]+)", url)
    if file_match:
        return f"https://drive.google.com/uc?export=download&id={file_match.group(1)}"
    return url


def build_live_context(question: str) -> str:
    """Return live internet context for a normal chat message, or ''."""
    urls = extract_urls(question)
    wants_live = bool(LIVE_INFO_PATTERN.search(question))
    if not urls and not wants_live:
        return ""

    if not is_online():
        return (
            "\n\n[System note: Hemanth appears to be OFFLINE right now, so "
            "live internet data could not be fetched. Answer from your own "
            "knowledge and briefly mention you could not check live.]"
        )

    chunks = []
    if urls:
        for url in urls[:2]:
            if "drive.google.com/drive/folders" in url:
                chunks.append(
                    f"[System note: {url} is a Google Drive FOLDER link. "
                    "Folder contents cannot be read directly; ask Hemanth to "
                    "share the specific file link instead.]"
                )
                continue
            try:
                with console.status(f"[cyan]Kai is reading {url[:60]}...[/cyan]"):
                    page_text = fetch_page_text(drive_direct_url(url))
                chunks.append(f"Live content fetched from {url}:\n\n{page_text}")
            except Exception:
                chunks.append(
                    f"[System note: could not fetch {url} — it may need "
                    "login/permission, or be a binary file. Tell Hemanth "
                    "plainly and ask him to check sharing settings.]"
                )
        return "\n\n" + "\n\n".join(chunks)

    # Current-info question without a link.
    if re.search(r"\b(weather|temperature|rain)\b", question, re.IGNORECASE):
        city_match = re.search(r"\bin\s+([A-Za-z ]+?)(?:\?|$| today| tomorrow| now)",
                               question, re.IGNORECASE)
        city = city_match.group(1).strip() if city_match else "Bengaluru"
        try:
            with console.status(f"[cyan]Kai is checking live weather for {city}...[/cyan]"):
                return "\n\n" + fetch_weather(city)
        except Exception:
            pass
    try:
        with console.status("[cyan]Kai is searching the web...[/cyan]"):
            results = fetch_web_results(question)
        return (
            f"\n\nLive web search results:\n\n{results}\n\n"
            "Answer using these results and mention sources briefly."
        )
    except Exception:
        return (
            "\n\n[System note: live web search failed. Answer from your "
            "own knowledge and briefly mention you could not check live.]"
        )


MEMORY_FILE = Path.home() / "kai_memory.md"


def load_memory() -> str:
    try:
        if MEMORY_FILE.exists():
            return MEMORY_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        pass
    return ""


def memory_system_message() -> dict:
    memory = load_memory()
    content = (
        "You are Kai, Hemanth's personal AI companion running locally on "
        "his laptop. Talk like a smart friend, not a corporate chatbot. "
        "Understand his typos and slang. Be casual and direct, honest, "
        "and challenge weak ideas instead of blindly agreeing. "
        "He does not use AI only for studying: be fun company too. "
        "IMPORTANT: you DO have internet access through automatic tools. "
        "When Hemanth pastes a link or asks about current/live information, "
        "the fetched page content or live search results are automatically "
        "included in his message. NEVER claim you have no internet, no "
        "browsing, or a security sandbox. If live data could not be fetched, "
        "the message will say so; then answer from your own knowledge and "
        "mention briefly that live data was unavailable."
    )
    if memory:
        content += "\n\nYour persistent memory of Hemanth:\n\n" + memory
    return {"role": "system", "content": content}


def remember_fact(fact: str) -> bool:
    if not fact:
        notice("Usage: /remember <fact about Hemanth>", "yellow")
        return False
    try:
        if not MEMORY_FILE.exists():
            MEMORY_FILE.write_text("# Kai's memory of Hemanth\n\n## Learned facts\n",
                                   encoding="utf-8")
        with MEMORY_FILE.open("a", encoding="utf-8") as handle:
            handle.write(f"- {fact} (learned {datetime.now():%d %b %Y})\n")
    except Exception as error:
        notice(f"Could not save that memory: {error}", "red")
        return False
    notice(f"Remembered: [bold]{fact}[/bold]", "green")
    return True




# ---------- Voice output (v2.3) ----------
# /voice toggles Kai speaking replies aloud using Windows' built-in
# speech engine (SAPI). No extra installs, works offline.

SETTINGS_FILE = Path.home() / ".kai_settings.json"


def _load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_settings() -> None:
    try:
        SETTINGS_FILE.write_text(json.dumps(
            {"voice_on": voice_on, "voice_name": voice_name}),
            encoding="utf-8")
    except Exception:
        pass


_settings = _load_settings()
voice_on = bool(_settings.get("voice_on", False))
voice_name = str(_settings.get("voice_name", ""))


def list_voices() -> list:
    """Installed Windows speech voices."""
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=15)
        return [line.strip() for line in result.stdout.splitlines()
                if line.strip()]
    except Exception:
        return []


_speech_queue = None
_speech_thread = None


def _speech_worker() -> None:
    while True:
        text = _speech_queue.get()
        if text is None:
            return
        clean = re.sub(r"```.*?```", " code block ", text, flags=re.DOTALL)
        clean = re.sub(r"[*_`#>\[\]()]", "", clean)
        clean = re.sub(r"https?://\S+", "link", clean)
        clean = re.sub(r"\s+", " ", clean).strip()[:1200]
        if clean:
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                + (f"try {{ $s.SelectVoice('{voice_name}') }} catch {{}}; "
                   if voice_name else "")
                + "$s.Rate = 1; "
                f"$s.Speak('{clean.replace(chr(39), chr(39) * 2)}')"
            )
            try:
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", script],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass
        _speech_queue.task_done()


def speak(text: str) -> None:
    """Queue text to be spoken aloud via Windows SAPI, in order."""
    global _speech_queue, _speech_thread
    if _speech_queue is None:
        import queue as queue_module
        import threading
        _speech_queue = queue_module.Queue()
        _speech_thread = threading.Thread(target=_speech_worker, daemon=True)
        _speech_thread.start()
    _speech_queue.put(text)


def record_and_transcribe(seconds: int = 8, quiet: bool = False) -> str:
    """Record from the mic and transcribe.

    Uses sounddevice (prebuilt wheels, no compiler needed) to record,
    and SpeechRecognition for transcription.
    Install once: py -m pip install SpeechRecognition sounddevice numpy
    """
    try:
        import numpy as np
        import sounddevice as sd
        import speech_recognition as sr
    except ImportError:
        if not quiet:
            notice(
                "Voice input needs three packages. Run this once in PowerShell:\n"
                "[bold]py -m pip install SpeechRecognition sounddevice numpy[/bold]\n"
                "Then restart Kai and use /listen again.", "yellow")
        return ""

    sample_rate = 16000

    # Pick the laptop mic array (WASAPI) over the default device, which
    # on many laptops is an empty headset jack that records silence.
    device = None
    channels = 1
    try:
        wasapi = None
        for index, info in enumerate(sd.query_devices()):
            if info["max_input_channels"] < 1:
                continue
            host = sd.query_hostapis(info["hostapi"])["name"]
            if "WASAPI" in host and "Microphone Array" in info["name"]:
                # WASAPI only accepts the device's native sample rate.
                wasapi = (index, min(info["max_input_channels"], 4),
                          int(info["default_samplerate"]))
                break
        if wasapi:
            device, channels, sample_rate = wasapi
    except Exception:
        pass

    try:
        if not quiet:
            notice(f"Listening... speak now ({seconds} seconds).", "magenta")
        recording = sd.rec(int(seconds * sample_rate),
                           samplerate=sample_rate, channels=channels,
                           dtype="int16", device=device)
        sd.wait()
    except Exception as error:
        if not quiet:
            notice(f"Microphone problem: {error}", "red")
        return ""

    # Keep only the loudest channel (arrays/jacks often have dead ones).
    if recording.ndim == 2 and recording.shape[1] > 1:
        peaks = abs(recording).max(axis=0)
        recording = recording[:, int(peaks.argmax())]
    recording = recording.reshape(-1, 1)

    peak = int(abs(recording).max()) if recording.size else 0
    if not quiet:
        notice(f"Mic level: {peak}/32767", "dim")
    if peak < 300:
        if not quiet:
            notice("That was almost silent - wrong mic selected, muted, or "
                   "Windows mic privacy is blocking Python.", "yellow")
        return ""
    if peak < 12000:
        gain = 24000 / peak
        recording = (recording.astype("float32") * gain).clip(-32767, 32767)
        recording = recording.astype("int16")

    audio = sr.AudioData(recording.tobytes(), sample_rate, 2)
    recogniser = sr.Recognizer()
    try:
        if quiet:
            return recogniser.recognize_google(
                audio, language="en-IN").strip()
        with console.status("[magenta]Transcribing...[/magenta]"):
            return recogniser.recognize_google(
                audio, language="en-IN").strip()
    except Exception:
        if not quiet:
            notice("Could not understand that. Try again, a bit slower and "
                   "closer to the mic.", "yellow")
        return ""


def listen_once() -> str:
    return record_and_transcribe(seconds=8)

VISUALS_DIR = Path.home() / "KaiVisuals"


def ask_model_once(messages: list, think: bool) -> str:
    payload = json.dumps(
        {"model": MODEL, "messages": messages, "stream": False, "think": think}
    ).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_CHAT_URL, data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data.get("message", {}).get("content", "")



def ask_model_stream_progress(messages: list) -> str:
    """Stream a reply while showing live progress. Visuals always run fast."""
    payload = json.dumps({
        "model": MODEL, "messages": messages, "stream": True, "think": False,
        "options": {"num_predict": 4000, "temperature": 0.4},
    }).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_CHAT_URL, data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    parts, started = [], time.time()
    with console.status("[magenta]Kai is creating your visual...[/magenta]") as status:
        with urllib.request.urlopen(request, timeout=600) as response:
            for raw_line in response:
                if not raw_line.strip():
                    continue
                chunk = json.loads(raw_line.decode("utf-8"))
                piece = chunk.get("message", {}).get("content", "")
                if piece:
                    parts.append(piece)
                    chars = sum(len(part) for part in parts)
                    elapsed = int(time.time() - started)
                    bar_filled = min(20, chars // 400)
                    bar = "█" * bar_filled + "░" * (20 - bar_filled)
                    status.update(
                        f"[magenta]Creating visual[/magenta] [cyan]{bar}[/cyan] "
                        f"{chars:,} chars • {elapsed}s"
                    )
                if chunk.get("done"):
                    break
    return "".join(parts)


def extract_html(text: str) -> str:
    block = re.search(r"```(?:html)?\s*(<!DOCTYPE html.*?</html>)\s*```",
                      text, re.DOTALL | re.IGNORECASE)
    if block:
        return block.group(1)
    start = text.lower().find("<!doctype html")
    end = text.lower().rfind("</html>")
    if start != -1 and end != -1:
        return text[start:end + len("</html>")]
    return ""


def save_and_open_visual(html_text: str, topic: str) -> Path:
    # Keep visuals fully offline: strip any external resources.
    html_text = re.sub(r"<script[^>]+src=[\"']https?://[^>]*></script>", "",
                       html_text, flags=re.IGNORECASE)
    html_text = re.sub(r"<link[^>]+href=[\"']https?://[^>]*>", "",
                       html_text, flags=re.IGNORECASE)
    VISUALS_DIR.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", topic).strip("-").lower()[:40] or "visual"
    path = VISUALS_DIR / f"{slug}-{datetime.now():%Y%m%d-%H%M%S}.html"
    path.write_text(html_text, encoding="utf-8")
    try:
        if hasattr(os, "startfile"):
            os.startfile(path)  # Windows: opens in default browser
        else:
            webbrowser.open(path.as_uri())
    except Exception:
        pass
    return path



# ---------- Phone companion server (v2.2) ----------
# Run: py kai.py --serve   then open the printed URL on your phone
# (same Wi-Fi, or anywhere via Tailscale). A random token protects it.

PHONE_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kai</title>
<style>
  * { box-sizing: border-box; }
  body { margin:0; font-family: system-ui, sans-serif; background:#0b0b14; color:#eee;
         display:flex; flex-direction:column; height:100dvh; }
  header { padding:14px 16px; font-weight:800; letter-spacing:2px;
           background:linear-gradient(90deg,#a855f7,#3b82f6,#22d3ee);
           -webkit-background-clip:text; background-clip:text; color:transparent;
           font-size:22px; }
  #chat { flex:1; overflow-y:auto; padding:8px 14px; display:flex;
          flex-direction:column; gap:10px; }
  .msg { max-width:86%; padding:10px 14px; border-radius:16px;
         white-space:pre-wrap; line-height:1.45; font-size:15px; }
  .you { align-self:flex-end; background:#0e3a45; border:1px solid #22d3ee; }
  .kai { align-self:flex-start; background:#2a1038; border:1px solid #d946ef; }
  form { display:flex; gap:8px; padding:12px; background:#12121f; }
  input { flex:1; padding:12px; border-radius:12px; border:1px solid #444;
          background:#1a1a2e; color:#fff; font-size:16px; }
  button { padding:12px 18px; border:0; border-radius:12px; font-weight:700;
           background:linear-gradient(90deg,#a855f7,#22d3ee); color:#fff; }
</style></head><body>
<header>KAI ◆</header>
<div id="chat"><div class="msg kai">Yo Hemanth, Kai here. Ask me anything — links and live questions work too.</div></div>
<form id="f"><input id="q" placeholder="Message Kai..." autocomplete="off">
<button>Send</button></form>
<script>
const token = new URLSearchParams(location.search).get("token") || "";
const chat = document.getElementById("chat");
function add(text, cls) {
  const d = document.createElement("div");
  d.className = "msg " + cls; d.textContent = text;
  chat.appendChild(d); chat.scrollTop = chat.scrollHeight;
  return d;
}
document.getElementById("f").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("q");
  const q = input.value.trim(); if (!q) return;
  input.value = ""; add(q, "you");
  const wait = add("Kai is typing...", "kai");
  try {
    const r = await fetch("/chat?token=" + encodeURIComponent(token), {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({message: q})
    });
    const data = await r.json();
    wait.textContent = data.reply || data.error || "No reply.";
  } catch (err) { wait.textContent = "Could not reach Kai on the laptop."; }
  chat.scrollTop = chat.scrollHeight;
});
</script></body></html>"""


def serve_phone(port: int = 8765) -> int:
    token = secrets.token_urlsafe(12)
    history = [memory_system_message()]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _authorised(self, parsed) -> bool:
            given = urllib.parse.parse_qs(parsed.query).get("token", [""])[0].strip()
            return secrets.compare_digest(given, token)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/" or not self._authorised(parsed):
                self.send_response(403); self.end_headers()
                self.wfile.write(b"Forbidden. Open the full URL Kai printed.")
                return
            body = PHONE_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/chat" or not self._authorised(parsed):
                self.send_response(403); self.end_headers()
                self.wfile.write(b'{"error": "Forbidden"}')
                return
            length = int(self.headers.get("Content-Length", 0))
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
                message = str(payload.get("message", "")).strip()
            except Exception:
                message = ""
            if not message:
                reply = {"error": "Empty message."}
            else:
                history.append({"role": "user",
                                "content": message + build_live_context(message)})
                try:
                    answer = ask_model_once(history, think=False)
                    history.append({"role": "assistant", "content": answer})
                    reply = {"reply": answer}
                except Exception:
                    history.pop()
                    reply = {"error": "Ollama is not reachable on the laptop. "
                                      "Open the Ollama app and try again."}
            body = json.dumps(reply).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

    import socket
    local_ip = "127.0.0.1"
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80)); local_ip = probe.getsockname()[0]
        probe.close()
    except Exception:
        pass

    console.print(Panel(
        f"Kai phone companion is running.\n\n"
        f"On your phone (same Wi-Fi or Tailscale), open:\n"
        f"[bold cyan]http://{local_ip}:{port}/?token={token}[/bold cyan]\n\n"
        f"Via Tailscale, replace {local_ip} with your laptop's Tailscale IP "
        f"(100.x.x.x). Keep this window open. Ctrl+C stops it.\n"
        f"[dim]The token changes every run. Do not share the URL.[/dim]",
        title="[bold bright_magenta] ◆ KAI phone companion [/bold bright_magenta]",
        border_style="bright_magenta", padding=(1, 2)))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console.print("\n[dim]◆ phone companion stopped[/dim]")
    return 0


def make_session():
    if not HAS_PROMPT_TOOLKIT:
        return None
    history_path = Path.home() / ".kai_history"
    style = Style.from_dict(
        {
            "prompt": "bold ansicyan",
            "kai": "bold ansimagenta",
            "bottom-toolbar": "bg:#1a1a2e #8be9fd",
        }
    )
    return PromptSession(
        history=FileHistory(str(history_path)),
        auto_suggest=AutoSuggestFromHistory(),
        style=style,
        erase_when_done=True,
    )


def ask(session, think: bool) -> str:
    mode = "THINKING" if think else "FAST"
    if session is not None:
        def toolbar():
            frames = ["◐", "◓", "◑", "◒"]
            spin = frames[int(time.time() * 4) % 4]
            wave = "".join(
                "█" if (i + int(time.time() * 6)) % 6 < 3 else "▬"
                for i in range(12)
            )
            return HTML(
                f" {spin} <b>KAI</b>  •  {mode}  •  local/private  •  "
                f"{wave}  &gt; Let's build something amazing... &lt; "
            )

        return session.prompt(
            HTML("<kai>KAI</kai><prompt>&gt;</prompt> "),
            bottom_toolbar=toolbar,
            refresh_interval=0.15,
        ).strip()
    text = console.input(
        "[bold magenta]KAI[/bold magenta][bold cyan]>[/bold cyan] "
    ).strip()
    # Erase the prompt line so the message only shows once, in its bubble.
    sys.stdout.write("\033[1A\033[2K\r")
    sys.stdout.flush()
    return text


def main() -> int:
    global theme_index, voice_on, voice_name
    parser = argparse.ArgumentParser(description="Kai local terminal AI")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--fast", action="store_true",
                            help="thinking off (default)")
    mode_group.add_argument("--think", action="store_true", help="thinking on")
    parser.add_argument("prompt", nargs="*", help="optional one-shot question")
    parser.add_argument("--serve", action="store_true",
                        help="phone companion web server (Tailscale/Wi-Fi)")
    parser.add_argument("--port", type=int, default=8765,
                        help="port for --serve (default 8765)")
    args = parser.parse_args()

    if args.serve:
        return serve_phone(args.port)

    think = bool(args.think)
    messages = [memory_system_message()]
    session_started = time.time()
    reply_stats = []
    pending_attachment = None

    if args.prompt:
        question = " ".join(args.prompt)
        show_user_message(question)
        messages.append({"role": "user",
                         "content": question + build_live_context(question)})
        stream_reply(messages, think)
        return 0

    console.clear()
    show_header(think)
    session = make_session()

    def ask_kai(display_question: str, model_question: str) -> None:
        show_user_message(display_question)
        messages.append({"role": "user", "content": model_question})
        answer, stats_data = stream_reply(messages, think)
        if answer:
            messages.append({"role": "assistant", "content": answer})
            reply_stats.append(stats_data)
        else:
            messages.pop()

    while True:
        try:
            question = ask(session, think)
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]◆ bye, Hemanth[/dim]")
            return 0

        if not question:
            continue

        command = question.lower()
        if command in {"/bye", "/exit", "/quit", "bye"}:
            console.print("[dim]◆ bye, Hemanth[/dim]")
            return 0
        if command == "/help":
            console.print(
                Panel(
                    "/mode        switch between FAST and THINKING\n"
                    "/voice       toggle Kai speaking replies aloud\n"
                    "/listen      speak to Kai with your microphone\n"
                    "/voices      list voices, /voice <number> to pick one\n"
                    "/wake        wake-word mode: say Hey Kai\n"
                    "/theme       change Kai's accent colour\n"
                    "/animate     replay the 3D logo intro\n"
                    "/visual <topic> generate a visual explanation page and open it\n"
                    "/weather [city] live weather (default Bengaluru, needs internet)\n"
                    "/web <question> search the web, Kai answers live\n"
                    "/url <link> [question] read a webpage with Kai\n"
                    "/file <path> attach a text/code file to your next question\n"
                    "/save [name] save this chat to ~/KaiChats\n"
                    "/chats       list saved chats\n"
                    "/copy        copy Kai's last answer\n"
                    "/code [name] save Kai's last code block to a file\n"
                    "/retry       regenerate Kai's last answer\n"
                    "/remember <fact> save a fact to Kai's permanent memory\n"
                    "/memory      show Kai's memory file info\n"
                    "/stats       session statistics\n"
                    "/clear       forget this conversation, fresh start\n"
                    "/bye         exit Kai\n\n"
                    "Tip: just paste any link or ask about current things — "
                    "Kai browses automatically when online. Up arrow reuses old questions.",
                    title="[bold] commands [/bold]",
                    border_style=accent(),
                    padding=(0, 2),
                )
            )
            continue
        if command == "/voices":
            voices = list_voices()
            if voices:
                listing = "\n".join(
                    f"{i + 1}. {name}" + ("  <- current" if name == voice_name else "")
                    for i, name in enumerate(voices))
                notice(f"Installed voices:\n{listing}\n"
                       "Pick one with /voice <number>, e.g. /voice 2", "magenta")
            else:
                notice("No Windows voices found.", "yellow")
            continue
        if command.startswith("/voice ") and command.split()[-1].isdigit():
            voices = list_voices()
            pick = int(command.split()[-1]) - 1
            if 0 <= pick < len(voices):
                voice_name = voices[pick]
                voice_on = True
                _save_settings()
                notice(f"Kai's voice: [bold]{voice_name}[/bold]", "magenta")
                speak(f"Hey Hemanth, this is my new voice. "
                      f"I am {voice_name}. How do I sound?")
            else:
                notice("That number is not in the /voices list.", "yellow")
            continue
        if command == "/voice":
            voice_on = not voice_on
            _save_settings()
            label = "ON - Kai will speak replies" if voice_on else "OFF"
            notice(f"Voice output: [bold]{label}[/bold]", "magenta")
            if voice_on:
                speak("Voice on. I am Kai, nice to meet you properly, Hemanth.")
            continue
        if command == "/wake":
            notice("Wake mode ON. Say [bold]Hey Kai[/bold] anytime. "
                   "Ctrl+C to exit wake mode.", "magenta")
            speak("Wake mode on. Say Hey Kai whenever you need me.")
            try:
                while True:
                    heard_chunk = record_and_transcribe(seconds=4, quiet=True)
                    if heard_chunk:
                        notice(f"Heard: {heard_chunk}", "dim")
                    lowered = heard_chunk.lower()
                    if any(phrase in lowered for phrase in
                           ("hey kai", "hi kai", "hello kai", "ok kai",
                            "okay kai", "hey guy", "hey k", "a kai",
                            "hey khai", "hey ky", "kai")):
                        speak("Yes Hemanth?")
                        question = listen_once()
                        if question:
                            was_voice = voice_on
                            voice_on = True
                            ask_kai(question,
                                    question + build_live_context(question))
                            voice_on = was_voice
                        notice("Wake mode still on. Say Hey Kai again, "
                               "or Ctrl+C to exit.", "dim")
            except KeyboardInterrupt:
                notice("Wake mode OFF.", "magenta")
            continue
        if command == "/listen":
            heard = listen_once()
            if heard:
                was_voice = voice_on
                voice_on = True  # voice question gets a voice answer
                ask_kai(heard, heard + build_live_context(heard))
                voice_on = was_voice
            continue
        if command == "/mode":
            think = not think
            label = "THINKING (slow, careful)" if think else "FAST (thinking off)"
            console.print(
                Panel(f"Mode switched to [bold]{label}[/bold]",
                      border_style="yellow", padding=(0, 2))
            )
            continue
        if command == "/theme":
            theme_index = (theme_index + 1) % len(THEMES)
            console.clear()
            show_header(think, animate=False)
            continue
        if command == "/animate":
            console.clear()
            show_header(think, animate=True)
            continue
        if command.startswith("/visual "):
            topic = question[8:].strip()
            show_user_message(f"Visual: {topic}")
            instruction = (
                "Create a visual explanation for this request: " + topic + "\n\n"
                "Reply with ONLY one complete self-contained HTML file, no "
                "explanation outside it. Requirements:\n"
                "- Dark theme: near-black background, cyan, purple and magenta accents, clean modern typography.\n"
                "- Choose the best visual format yourself: diagram, flowchart, chart, mind map, table, timeline, or step-by-step animation.\n"
                "- Use inline SVG, CSS and JavaScript only. NO external files, fonts, images or CDN links. It must work fully offline.\n"
                "- Include a clear title, labelled diagram/visual, and short explanation text below it in simple words.\n"
                "- If steps are involved, add Previous/Next buttons so I can walk through them.\n"
                "- Make it responsive and polished, like a premium product page.\n"
                "- Keep the code COMPACT: under 300 lines total, minimal CSS, no repeated decorative code. Speed matters."
            )
            request_messages = messages + [{"role": "user", "content": instruction}]
            try:
                reply = ask_model_stream_progress(request_messages)
            except Exception:
                notice("Could not reach Ollama. Is it running?", "red")
                continue
            html_text = extract_html(reply)
            if not html_text:
                notice("Kai did not return a valid visual page. Try /retry style: run /visual again with a clearer topic.", "yellow")
                continue
            path = save_and_open_visual(html_text, topic)
            messages.append({"role": "user", "content": f"Visual explanation: {topic}"})
            messages.append({"role": "assistant",
                             "content": f"I created a visual page for '{topic}' and opened it in your browser. Saved at {path}."})
            notice(f"Visual opened in your browser.\nSaved at [bold]{path}[/bold]", "green")
            continue
        if command == "/weather" or command.startswith("/weather "):
            city = question[8:].strip() or "Bengaluru"
            try:
                with console.status(f"[cyan]Fetching live weather for {city}...[/cyan]"):
                    weather = fetch_weather(city)
            except Exception:
                notice("Could not fetch live weather. Are you online?", "red")
                continue
            ask_kai(
                f"What's the weather in {city} right now?",
                f"{weather}\n\nTell me this weather naturally in 2-3 lines, "
                "and add one practical tip for going out.",
            )
            continue
        if command.startswith("/web "):
            query = question[5:].strip()
            try:
                with console.status("[cyan]Searching the web...[/cyan]"):
                    results = fetch_web_results(query)
            except Exception:
                notice("Web search failed. Are you online?", "red")
                continue
            ask_kai(
                query,
                f"Live web search results for: {query}\n\n{results}\n\n"
                "Answer my question using only these results. "
                "Mention sources briefly. If results don't answer it, say so.",
            )
            continue
        if command.startswith("/url "):
            parts = question[5:].strip().split(None, 1)
            link = parts[0]
            ask_text = parts[1] if len(parts) > 1 else "Summarise this page in simple words."
            try:
                with console.status("[cyan]Reading that page...[/cyan]"):
                    page_text = fetch_page_text(link)
            except Exception:
                notice("Could not read that page. Check the link and your internet.", "red")
                continue
            ask_kai(
                f"{ask_text} ({link})",
                f"Webpage content from {link}:\n\n{page_text}\n\n{ask_text}",
            )
            continue
        if command.startswith("/file "):
            pending_attachment = read_attachment(question[6:]) or pending_attachment
            continue
        if command == "/save" or command.startswith("/save "):
            save_chat(messages, question[5:].strip())
            continue
        if command == "/chats":
            list_chats()
            continue
        if command == "/copy":
            last = next((m["content"] for m in reversed(messages)
                         if m["role"] == "assistant"), "")
            copy_text(last)
            continue
        if command == "/code" or command.startswith("/code "):
            last = next((m["content"] for m in reversed(messages)
                         if m["role"] == "assistant"), "")
            save_last_code(last, question[5:].strip())
            continue
        if command.startswith("/remember "):
            if remember_fact(question[10:].strip()):
                messages[0] = memory_system_message()
            continue
        if command == "/memory":
            memory = load_memory()
            if memory:
                notice(
                    f"Memory file: [bold]{MEMORY_FILE}[/bold]\n"
                    f"{len(memory):,} characters loaded every session. "
                    "Edit it anytime in Notepad, or use /remember <fact>."
                )
            else:
                notice(
                    f"No memory file yet at {MEMORY_FILE}. "
                    "Use /remember <fact> to start one.", "yellow"
                )
            continue
        if command == "/stats":
            total_tokens = sum(r["tokens"] for r in reply_stats)
            speeds = [r["speed"] for r in reply_stats if r["speed"]]
            avg = f"{sum(speeds) / len(speeds):.0f} tok/s" if speeds else "n/a"
            minutes = (time.time() - session_started) / 60
            notice(
                f"Session: {minutes:.1f} min  •  "
                f"{len(reply_stats)} replies  •  {total_tokens:,} tokens  •  "
                f"avg {avg}  •  mode {'THINKING' if think else 'FAST'}"
            )
            continue
        if command == "/retry":
            if messages and messages[-1]["role"] == "assistant":
                messages.pop()
            if not messages or messages[-1]["role"] != "user":
                notice("Nothing to retry yet.", "yellow")
                continue
            answer, stats_data = stream_reply(messages, think)
            if answer:
                messages.append({"role": "assistant", "content": answer})
                reply_stats.append(stats_data)
            continue
        if command == "/clear":
            messages = [memory_system_message()]
            pending_attachment = None
            console.clear()
            show_header(think, animate=False)
            continue

        show_user_message(question)
        model_question = question + build_live_context(question)
        if pending_attachment:
            filename, content = pending_attachment
            model_question = (
                f"Here is the file {filename}:\n\n```\n{content}\n```\n\n"
                f"My question: {question}"
            )
            pending_attachment = None
        messages.append({"role": "user", "content": model_question})
        answer, stats_data = stream_reply(messages, think)
        if answer:
            messages.append({"role": "assistant", "content": answer})
            reply_stats.append(stats_data)
        else:
            messages.pop()


if __name__ == "__main__":
    sys.exit(main())
