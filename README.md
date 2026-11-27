<div align="center">

# Zagrid

**A voice assistant for Windows that can see your screen.**

Say "Alexa" or press a hotkey, ask about whatever you're looking at, and hear the answer, without leaving the app you're in.

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-Sonnet%205.5%20%2B%20Opus%205.5-D97757?logo=anthropic&logoColor=white)
![Notion](https://img.shields.io/badge/Notion-API-000000?logo=notion&logoColor=white)
![Local voice](https://img.shields.io/badge/speech-local%20Whisper%20%2B%20Kokoro-6366f1)

</div>

---

## What it does

> **You** *(looking at a stack trace)*: "What's this error?"
> **Zagrid**: "Late one, Rohit. Your loop reads past the end of the list on the last pass. The fix is in your reply."

> **You**: "What's on today?"
> **Zagrid**: "Morning. Three overdue, nothing new today. The study centre call is the one that matters."

> **You**: "Remind me in 25 minutes to stretch."
> **Zagrid**: "Reminder set for 3:40."

- **Sees your screen, only when it needs to.** Most questions go to Claude as text. When the answer depends on your screen, Claude looks at the window you were using. Screenshots are sent only then.
- **Voice first, and quick.** The mic is listening as soon as the panel appears and stops when you pause. Replies are streamed, so Zagrid starts talking at the first finished sentence, in a natural voice that runs on your PC.
- **Holds a conversation.** It asks one short question when you're vague, answers follow-ups, and stops when you're done or go quiet.
- **Runs your Notion tasks.** "Add this to Notion, due Friday." "What's on today?" "What's left this week?" "Mark the Docker task done." If two tasks fit, it asks which one.
- **Does quick things.** "Open Spotify." "Search YouTube for lofi." "Next song." "Turn it down a bit." "Summarise what I copied." Reminders are spoken out loud when they're due, even with the panel closed, and survive a restart.
- **Feels like a friend, not a robot.** Its personality lives in `personality.md`: relaxed, warm, a light joke now and then, and honest when it doesn't know.
- **Remembers you.** Tell it something lasting ("I study DSA in the evenings"). It saves it to `memory.md` by itself and says "Noted." It never stores secrets.
- **Greets you like a person.** "Late one, Rohit." at 3am, "Morning." at 7, "Been a while." after a few days. Never the same greeting twice in a row.
- **Stays out of your way.** A small corner panel that never takes focus, so you keep typing while it talks.
- **Cheap to run.** About 0.1¢ for a quick question and around 1¢ when it looks at your screen. Sonnet answers, and consults Opus only on hard questions.

## The panel

```
╭───────────────────────────────────────────────╮
│  ◍◍◍   Speaking                       [img] ✕ │
│ ◍orb◍  …the study centre call is the big one  │
│  ◍◍◍   You said    Reply                      │
╰───────────────────────────────────────────────╯
```

The panel sits in the top-right corner. It's an HTML page drawn by Edge WebView2 (through pywebview) in a window that never takes focus. The caption shows what you said, then Zagrid's words as they're spoken.

| The orb | Means |
|---|---|
| Apricot, its edge moving with your voice | Listening |
| Lilac, with a thin arc circling it | Thinking |
| Amber, with a sweeping ring | Looking at your screen |
| Mint, moving with Zagrid's voice | Speaking |
| Sage, settling into a check | Done. The panel hides after 3 seconds. |
| Coral | Something went wrong. Details are under Reply. |

- **Tap the orb** to stop recording early, interrupt Zagrid, or talk again.
- **Spoken replies are 2–3 sentences.** The full answer is behind **Reply**.
- **Click the thumbnail, You said or Reply** to open it in the middle of the screen. `Esc` closes it.
- With **reduced motion** on in Windows, the orb only changes colour.

## How it works

```mermaid
flowchart LR
    A[&quot;Alexa&quot; or<br/>Ctrl+Alt+Z] --> C[Corner panel<br/>mic listening]
    C --> D[Whisper<br/><i>local</i>]
    D --> E[Claude Sonnet 5.5<br/><i>streamed</i>]
    E -. hard question .-> F[Opus 5.5<br/>advisor]
    F -.-> E
    E <-. tools .-> T[screen · Notion · memory<br/>apps · media · clipboard · reminders]
    E -- spoken part --> H[Sentence splitter]
    H --> I[Kokoro voice<br/><i>local</i>]
    I -- follow-up? --> C
```

1. **Wake.** openWakeWord hears "Alexa" on your PC, or you press `Ctrl+Alt+Z`. Zagrid notes the window you were using and takes a picture of it at once, before the panel can cover it. The picture stays on your PC unless Claude asks for it.
2. **Listen and transcribe.** `sounddevice` records until you pause, and `faster-whisper` turns your speech into text on your PC.
3. **Think.** Your words, the time and the window's title go to **Claude Sonnet 5.5**. The system prompt, your personality file and your memory are cached, so they're cheap to resend. Claude replies in a fixed JSON shape (`say`, `full_reply`, `keep_listening`) and can call these tools:

   | Tool | Does |
   |---|---|
   | `look_at_screen` | Screenshot of the window you were using, or its whole monitor, shrunk to 1568 px. If your words point at the screen ("this", "error", "look"), the screenshot goes along right away to save a round trip. |
   | `add_notion_task`, `list_tasks`, `complete_task` | Add a task, list today's / overdue / this week's tasks, or mark the closest match Done |
   | `remember` | Add or remove a line in `memory.md` (no duplicates, no secrets, 40 lines at most) |
   | `open_app`, `open_web` | Open an app (names from `apps.json`, then your Start menu) or a website or search |
   | `media_control` | Play/pause, next, previous, volume, mute |
   | `read_clipboard` | The text you last copied |
   | `reminder` | Set, list or cancel spoken reminders (`reminders.json`) |
   | advisor | An API feature: Sonnet asks Opus 5.5 for help on hard questions |

4. **Speak.** As the reply streams in, the `say` part is cut into sentences. **Kokoro** speaks each one while the next is being made, so there are no gaps.
5. **Repeat** if Claude asked a question or you might follow up. Otherwise the panel hides.

## Setup

**You need:** Windows 10 or 11 with the Edge WebView2 runtime (Windows 11 has it already), Python 3.13 or newer, a microphone, an [Anthropic API key](https://console.anthropic.com), and a Notion workspace for tasks.

```powershell
git clone https://github.com/Rohit-Rajvanshi/zagrid-.git zagrid
cd zagrid
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env

# The wake word's helper models (small, downloaded once)
.venv\Scripts\python.exe -c "import openwakeword.utils as u; u.download_models()"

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
| `NOTION_TASKS_DATA_SOURCE_ID` | The data source ID of your Tasks database. It needs the columns **Task** (title), **Due** (date), **Area** (select), **Priority** (select: 🔴 High / 🟡 Medium / 🟢 Low), **Status** (status: To do / Doing / Done) and **Notes** (text). |

`.env` is git-ignored, so your keys are never committed.

Also allow mic access: **Settings → Privacy & security → Microphone → Let desktop apps access your microphone.**

### Make it yours

- `USER_NAME` in `zagrid/vision.py` is what Zagrid calls you.
- `personality.md` is how it talks. Plain words, so edit freely.
- `apps.json` holds your names for apps and sites ("github" → your profile).
- `MIC` in `zagrid/audio.py` picks your microphone by part of its name. List your mics with `python -m sounddevice`.

## Run

```powershell
.venv\Scripts\python.exe main.py
```

Say **"Alexa"** or press **`Ctrl+Alt+Z`** in any window, and talk. Press `Ctrl+C` in the terminal to quit.

The first run downloads the Whisper model (~140 MB). After that, Whisper and the voice warm up in the background for a few seconds.

> **PowerShell blocks `activate`?** Call `.venv\Scripts\python.exe` directly as above, or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once. From WSL, use `./.venv/Scripts/python.exe`. Linux Python can't see Windows windows.

## Settings

| Setting | File | Default | What it does |
|---|---|---|---|
| `USE_ADVISOR` | `zagrid/vision.py` | `True` | `True`: Sonnet answers and consults Opus when needed. `False`: Opus answers everything. |
| `EFFORT` | `zagrid/vision.py` | `"low"` | How hard Claude thinks. Lower means the first word comes sooner. |
| `MAX_IMAGE_SIDE` | `zagrid/vision.py` | `1568` | Screenshot size sent to Claude. Raise it if small text is misread. |
| `USER_NAME` | `zagrid/vision.py` | `"Rohit"` | What Zagrid calls you |
| `LOG_SETUP` | `zagrid/vision.py` | `"v5-notion-tasks"` | Label in the cost log, to compare versions |
| `WAKE_WORD`, `THRESHOLD` | `zagrid/wakeword.py` | `"alexa"`, `0.5` | Which openWakeWord model to listen for, and how sure it must be |
| `MIC` | `zagrid/audio.py` | `"fifine MME"` | Which mic to use. `None` means the Windows default. |
| `SILENCE_AFTER_SPEECH` | `zagrid/audio.py` | `1.5` s | How long a pause ends your turn |
| `VOICE` | `zagrid/speech.py` | `"af_heart"` | Kokoro voice. Others include `am_michael`, `bf_emma` and `bm_george`. |
| Personality | `personality.md` | chill friend | Zagrid's tone, read each time it wakes up |
| Apps | `apps.json` | Spotify, GitHub, Gmail… | Names → a program, path, URL or app link like `spotify:` |
| Memory | `memory.md` | empty | What Zagrid knows about you. It edits this itself, and you can too (see `memory.example.md`). |

## Cost

Whisper, Kokoro, openWakeWord and the Notion API are free. Only Claude costs money. These were measured on Rohit's PC in November 2026:

| | Roughly |
|---|---|
| Quick question ("capital of Japan?") | 0.1¢ |
| Add a task | 0.6¢ |
| Question about your screen | 0.8–1.6¢ |
| Each follow-up | 0.3–0.5¢ |
| When Sonnet consults Opus | +5–6¢ |

The first conversation after 5 quiet minutes costs about 0.6¢ more, because the cached prompt has expired.

Every API call is logged to `logs/usage.jsonl` (git-ignored) with its tokens, a rough cost and the time until the first reply text. To see the averages:

```powershell
.venv\Scripts\python.exe -m zagrid.costlog
```

These are estimates. The real numbers are under **Usage** in the Anthropic console.

## Privacy

- **Stays on your PC:** your audio. The wake word, speech-to-text and the voice all run locally.
- **Sent to Anthropic:** your transcribed words, the title of the window you were using, and your memory (part of the system prompt). A screenshot is sent only when Claude needs to look. The clipboard is sent only when you ask about what you copied.
- **Saved locally, all git-ignored:** screenshots Claude looked at (`screenshots\`), the cost log (`logs\`), memory (`memory.md`), when you last talked (`state.json`) and reminders (`reminders.json`). Delete them whenever you like.

## Project structure

```
zagrid/
├── main.py             # startup: hotkey, wake word, reminders, the window loop
├── personality.md      # Zagrid's tone of voice (edit freely)
├── memory.example.md   # what memory.md looks like
├── apps.json           # your names for apps and sites
└── zagrid/
    ├── panel.py        # the corner panel and viewer: states, conversation loop
    ├── web/
    │   ├── panel.html  # how the panel looks: orb, captions, buttons
    │   └── viewer.html # full reply, what you said, screenshot
    ├── vision.py       # Claude: prompt, tools, streaming, advisor
    ├── screenshot.py   # window and monitor capture (Windows API)
    ├── audio.py        # mic recording and end-of-speech detection
    ├── transcribe.py   # speech → text (faster-whisper)
    ├── sentences.py    # cut streaming text into sentences
    ├── speech.py       # text → speech (Kokoro), gapless playback
    ├── wakeword.py     # "Alexa" (openWakeWord)
    ├── notion.py       # Tasks: add, list, mark done
    ├── memory.py       # memory.md and state.json
    ├── actions.py      # apps, websites, media keys, clipboard
    ├── reminders.py    # reminders.json and the thread that speaks them
    └── costlog.py      # tokens and cost per API call
```

## Roadmap

- [x] Wake word ("Alexa" for now)
- [x] Screenshots only when needed, with a cost log
- [x] Personality, memory and greetings
- [x] Quick tools: apps, websites, media, clipboard, reminders
- [x] Notion briefing, task lists, marking tasks done
- [x] Webview panel with an animated orb
- [ ] A custom "Zagrid" wake word
- [ ] Click and type on screen ("play the second video"), asking out loud before anything risky
- [ ] Tray icon, and start with Windows
- [ ] Calendar
- [ ] Automatic screenshot cleanup

## Built with

[Claude API](https://docs.claude.com) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) · [openWakeWord](https://github.com/dscripka/openWakeWord) · [pywebview](https://pywebview.flowrl.com) · [notion-client](https://github.com/ramnes/notion-sdk-py) · [pynput](https://github.com/moses-palmer/pynput) · [sounddevice](https://github.com/spatialaudio/python-sounddevice) · [Pillow](https://python-pillow.org)

<div align="center"><sub>Built step by step as a learning project, with Claude Code.</sub></div>
