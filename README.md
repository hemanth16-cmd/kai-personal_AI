# Kai — Personal AI Companion 🪽

A fully local AI companion with a beautiful terminal interface, powered by [Ollama](https://ollama.com) and Qwen 3.5 9B. No cloud, no subscriptions — your model, your machine, your data.

![Kai boot screen](docs/screenshot.png)

## Features

- **Animated 3D logo boot screen** with system info panel
- **Chat-bubble terminal UI** — cyan YOU bubbles, magenta KAI panels, live tok/s stats
- **Fast / thinking modes** — toggle reasoning on or off per message
- **Persistent memory** — Kai loads `kai_memory.md` every session (`/remember`, `/memory`)
- **Automatic browsing** — paste any link and Kai reads it (Google Drive/Docs links included); current-info questions (weather, news, prices) auto-search the web when online, fall back gracefully offline
- **Phone companion** — `py kai.py --serve` gives a token-protected web chat for your phone, reachable anywhere via Tailscale
- **Voice** — `/voice` speaks replies aloud (Windows SAPI, offline), `/listen` takes mic input
- **Live info commands** — `/weather`, `/web <question>`, `/url <link>` manual overrides
- **Visual explanations** — `/visual <topic>` generates an offline HTML diagram/flowchart page
- **Session tools** — `/file`, `/save`, `/chats`, `/copy`, `/code`, `/retry`, `/stats`

## Requirements

- [Ollama](https://ollama.com/download) installed and running
- A GPU with 6 GB+ VRAM recommended (runs on CPU too, slower)
- Python 3.10+

## Setup

```powershell
# 1. Pull the model
ollama pull qwen3.5:9b

# 2. Create your Kai model (edit Modelfile.template first, rename to Modelfile)
ollama create kai -f Modelfile

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. Run
python kai.py
```

## Memory

Create a `kai_memory.md` next to `kai.py` with anything Kai should always know about you. It is loaded as a system message every session and is gitignored by default — your personal data never leaves your machine.

## Phone companion

```powershell
py kai.py --serve
```

Open the printed URL on your phone (same Wi-Fi/hotspot, or replace the IP with your laptop's Tailscale IP to use it anywhere). The token changes every run — do not share the URL.

## Voice

- `/voice` — Kai speaks replies aloud (Windows built-in speech, offline)
- `/listen` — speak to Kai (needs `py -m pip install SpeechRecognition sounddevice numpy`)

## Roadmap

- [x] Automatic browsing in normal chat (auto-detect links & current-info questions)
- [x] Phone companion via Tailscale (`py kai.py --serve`, token-protected web chat)
- [x] Voice input/output (`/voice` speaks replies via Windows SAPI, `/listen` records from the mic)

## License

MIT
