<div align="center">

# Zagrid

**A voice assistant for Windows that can see your screen.**

Press a hotkey, ask about whatever you're looking at, and hear the answer, without leaving the app you're in.

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-Sonnet%205.5%20%2B%20Opus%205.5-D97757?logo=anthropic&logoColor=white)
![Notion](https://img.shields.io/badge/Notion-API-000000?logo=notion&logoColor=white)
![Local voice](https://img.shields.io/badge/speech-local%20Whisper%20%2B%20Kokoro-6366f1)

</div>

---

## What it does

> **You** *(looking at a stack trace)*: "What's wrong here?"
> **Zagrid**: "Your loop reads past the end of the list on the last pass. I've put the fix in your reply."

> **You** *(looking at an email)*: "Add this to Notion, due Friday."
> **Zagrid**: "On it. Done, Rohit. I added *reply to Sam* to your tasks, due Friday."

- **Sees what you see.** `Ctrl+Alt+Z` screenshots the active window, and Claude reads it along with your question.
- **Voice first.** The mic is already listening when the panel appears, and it stops by itself when you pause.
- **Talks back naturally and quickly.** Replies are **streamed**: Zagrid starts speaking at the first finished sentence, in a natural local voice.
- **Holds a conversation.** It asks one question when you're vague, answers follow-ups, and ends when you say "got it" or just stay quiet.
- **Adds tasks to Notion.** "Add this to Notion" creates a row with title, due date, area, priority and notes.
- **Stays out of your way.** A small panel in the top-right corner, like Siri on a Mac, that **never takes focus**. Keep typing in your app while it talks.
- **Smart about cost.** Sonnet answers, and only consults Opus when a question is genuinely hard.

## The panel

```
┌──────────────────────────────────────────────────────┐
│ [screenshot]  (◉)  ▁▂▅▇█▇▅▂▁▂▃▆█▇▄▂▁▃▅          ✕    │
│  thumbnail   orb   LISTENING     [You said] [Reply]  │
└──────────────────────────────────────────────────────┘
```

| The orb | Means |
|---|---|
| 🩷 Pink glow that pulses with your voice | **Listening** |
| 💜 Violet with a spinning ring | **Thinking** |
| 🩵 Cyan that moves with Zagrid's voice | **Speaking** |
| 💚 Green check | **Done**. The panel closes itself. |

- **Tap the orb** to stop recording early, interrupt Zagrid, or talk again.
- **Spoken replies are 2–3 sentences.** The full answer sits behind **Reply**.
- **Click the thumbnail, You said, or Reply** to open it in a viewer in the centre of the screen. `Esc` closes it.

## How it works

```mermaid
flowchart LR
    A[Ctrl+Alt+Z] --> B[Screenshot of<br/>active window]
    B --> C[Corner panel<br/>mic listening]
    C --> D[Whisper<br/><i>local</i>]
    D --> E[Claude Sonnet 5.5<br/><i>streamed</i>]
    E -. hard question .-> F[Opus 5.5<br/>advisor]
    F -.-> E
    E -- add task --> G[(Notion<br/>Tasks)]
    E -- spoken part --> H[Sentence splitter]
    H --> I[Kokoro voice<br/><i>local</i>]
    I -- follow-up? --> C
```

1. **Capture.** The active window's edges come from the Windows API (`ctypes`), and Pillow saves the screenshot.
2. **Listen.** `sounddevice` records the mic, measures loudness for the waveform, and detects when you stop talking.
3. **Transcribe.** `faster-whisper` turns speech into text **on your PC**.
4. **Think.** The screenshot (shrunk to 1568 px to save tokens) and your words go to **Claude Sonnet 5.5**. Claude replies in a fixed JSON shape (`say`, `full_reply`, `keep_listening`) and can call two tools:
   - `add_notion_task`, run by Zagrid's own code
   - the **advisor**, an API feature where Sonnet asks Opus 5.5 for help on hard questions
5. **Speak.** As the reply streams in, the `say` text is cut into sentences. **Kokoro** speaks each one while the next is being made, so there are no gaps.
6. **Repeat** if Claude asked a question or you might follow up. Otherwise the panel closes.

## Setup

**Requirements:** Windows 10/11, Python 3.13 or newer, a microphone, an [Anthropic API key](https://console.anthropic.com), and (for tasks) a Notion workspace.

```powershell
git clone https://github.com/Rohit-Rajvanshi/zagrid-.git zagrid
cd zagrid
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env

# The Kokoro voice (~350 MB, git-ignored)
mkdir models
curl -L -o models\kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -L -o models\voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

### Keys (`.env`)

| Variable | Where to get it |
|---|---|
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com) → API Keys. Setting a monthly spend limit there is a good idea. |
| `NOTION_TOKEN` | [notion.so/profile/integrations](https://www.notion.so/profile/integrations) → **New integration**. Then open the page holding your Tasks database → **•••** → **Connections** → add the integration. |
| `NOTION_TASKS_DATA_SOURCE_ID` | The data source ID of your Tasks database. It needs the columns **Task** (title), **Due** (date), **Area** (select), **Priority** (select: 🔴 High / 🟡 Medium / 🟢 Low), **Status** (status) and **Notes** (text). |

`.env` is git-ignored, so your keys never get committed.

Also allow mic access: **Settings → Privacy & security → Microphone → Let desktop apps access your microphone.**

## Run

```powershell
.venv\Scripts\python.exe main.py
```

Click any window, press **`Ctrl+Alt+Z`**, and talk. Press `Ctrl+C` in the terminal to quit.

The first run downloads the Whisper model (~140 MB). Whisper and the voice then warm up in the background, which takes a few seconds.

> **PowerShell blocks `activate`?** Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or just call `.venv\Scripts\python.exe` directly as above. If you run Zagrid from WSL, use `./.venv/Scripts/python.exe`. Linux Python can't see Windows windows.

## Configuration

| Setting | File | Default | What it does |
|---|---|---|---|
| `USE_ADVISOR` | `zagrid/vision.py` | `True` | `True`: Sonnet answers and consults Opus when needed. `False`: Opus answers everything. |
| `EFFORT` | `zagrid/vision.py` | `"low"` | How hard Claude thinks. Lower means the first word arrives sooner. |
| `MAX_IMAGE_SIDE` | `zagrid/vision.py` | `1568` | Screenshot size sent to Claude. Raise it if small text is misread. |
| `USER_NAME` | `zagrid/vision.py` | `"Rohit"` | What Zagrid calls you |
| `VOICE` | `zagrid/speech.py` | `"af_heart"` | Kokoro voice. Others include `am_michael`, `bf_emma` and `bm_george`. |
| `SILENCE_AFTER_SPEECH` | `zagrid/audio.py` | `1.5` s | How long a pause ends your turn |

## Cost

Whisper, Kokoro and the Notion API are **free**. Only Claude costs money:

| | Roughly |
|---|---|
| First question with a screenshot | ~1¢ |
| Each follow-up (screenshot cached) | < 1¢ |
| When Sonnet consults Opus | +3–5¢ |
| **20 conversations a day** | **≈ $12–14 / month** |

These are estimates. Check the real numbers under **Usage** in the Anthropic console.

## Privacy

- **On your PC:** speech-to-text and the voice run locally, and your audio never leaves your machine.
- **Sent to Anthropic:** only the screenshot and the transcribed text, to answer you.
- **Saved:** screenshots go to `screenshots\`, which is git-ignored. Clear it whenever you like.

## Project structure

```
zagrid/
├── main.py             # hotkey + startup (warms up Whisper and the voice)
└── zagrid/
    ├── screenshot.py   # active-window capture (Windows API via ctypes)
    ├── audio.py        # mic recording, loudness, end-of-speech detection
    ├── transcribe.py   # speech → text (faster-whisper, local)
    ├── vision.py       # Claude: streaming, tools, advisor, prompts
    ├── notion.py       # add a row to the Tasks database
    ├── sentences.py    # cut streaming text into sentences
    ├── speech.py       # text → speech (Kokoro, local), gapless playback
    ├── ui.py           # the corner panel: orb, waveform, states
    ├── viewer.py       # centre viewer for prompt, reply, screenshot
    └── theme.py        # colours and drawing helpers
```

## Roadmap

- [ ] Say **"Zagrid"** (wake word) instead of pressing the hotkey
- [ ] Tray icon, and start with Windows
- [ ] More tools: "what's on my plate today?", mark tasks done, calendar, copy to clipboard
- [ ] Log file and automatic screenshot cleanup

## Built with

[Claude API](https://docs.claude.com) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) · [notion-client](https://github.com/ramnes/notion-sdk-py) · [pynput](https://github.com/moses-palmer/pynput) · [sounddevice](https://github.com/spatialaudio/python-sounddevice) · [Pillow](https://python-pillow.org) · tkinter

<div align="center"><sub>Built step by step as a learning project, with Claude Code.</sub></div>
