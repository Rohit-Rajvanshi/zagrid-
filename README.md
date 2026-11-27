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

- **Sees what you see, only when it needs to.** Wake it with `Ctrl+Alt+Z` or by saying "Alexa". Most questions go to Claude as text only. When the answer depends on your screen ("what's this error?"), Claude takes a look at the window you were using.
- **Voice first.** The mic is already listening when the panel appears, and it stops by itself when you pause.
- **Talks back naturally and quickly.** Replies are **streamed**: Zagrid starts speaking at the first finished sentence, in a natural local voice.
- **Holds a conversation.** It asks one question when you're vague, answers follow-ups, and ends when you say "got it" or just stay quiet.
- **Runs your Notion task list.** "Add this to Notion" creates a row with title, due date, area, priority and notes. "What's on today?" gives a quick briefing of today's and overdue tasks. "What's left this week?" lists them. "Mark the Docker task done" finds the closest match and ticks it off, asking first if two tasks fit.
- **Stays out of your way.** A small panel in the top-right corner that **never takes focus**. Keep typing in your app while it talks, with live subtitles of what it says.
- **A chill friend, not a robot.** Its personality lives in `personality.md`: relaxed, warm, light jokes, honest when it doesn't know. Edit it any time.
- **Remembers you.** Tell it something lasting ("I study DSA in the evenings") and it saves it to `memory.md` by itself and says "Noted." Secrets (passwords, keys, card numbers) are never stored.
- **Greets you like a person.** "Late one, Rohit." at 3am, "Morning." at 7. It depends on the time and how long since you last talked, and never repeats itself back to back.
- **Does quick things for you.** "Open Spotify", "search YouTube for lofi", "open my GitHub", "next song", "turn it down a bit", "summarise what I copied", "remind me in 25 minutes to stretch". Reminders are spoken out loud when they're due, even with the panel closed, and survive a restart.
- **Smart about cost.** Sonnet answers, and only consults Opus when a question is genuinely hard.

## The panel

```
╭───────────────────────────────────────────────╮
│  ◍◍◍   Speaking                       [img] ✕ │
│ ◍orb◍  …the study centre call is the big one  │
│  ◍◍◍   You said    Reply                      │
╰───────────────────────────────────────────────╯
```

A small window in the top-right corner, drawn with HTML and CSS in Edge WebView2 (pywebview). It **never takes focus**, so you keep typing in your app while Zagrid talks. The caption shows what you said, then Zagrid's words as they're spoken.

| The orb | Means |
|---|---|
| Apricot blob, its edge moving with your voice | **Listening** |
| Lilac, with a thin arc circling it | **Thinking** (or transcribing) |
| Amber, with a sweeping ring | **Looking at your screen** |
| Mint, moving with Zagrid's voice | **Speaking** |
| Sage, settling into a check | **Done**. The panel hides itself after 3 seconds. |
| Coral | **Something went wrong**. Details are under Reply. |

- **Tap the orb** to stop recording early, interrupt Zagrid, or talk again.
- **Spoken replies are 2–3 sentences.** The full answer sits behind **Reply**.
- **The thumbnail** appears once Claude has looked at your screen.
- **Click the thumbnail, You said, or Reply** to open it in a viewer in the centre of the screen. `Esc` closes it.
- With **reduced motion** turned on in Windows, the orb only changes colour and brightness: no wobbling or circling.

## How it works

```mermaid
flowchart LR
    A[Ctrl+Alt+Z<br/>or &quot;Alexa&quot;] --> C[Corner panel<br/>mic listening]
    C --> D[Whisper<br/><i>local</i>]
    D --> E[Claude Sonnet 5.5<br/><i>streamed, text only</i>]
    E -. hard question .-> F[Opus 5.5<br/>advisor]
    F -.-> E
    E -. needs to see .-> B[look_at_screen<br/>screenshot]
    B -.-> E
    E -- add task --> G[(Notion<br/>Tasks)]
    E -- spoken part --> H[Sentence splitter]
    H --> I[Kokoro voice<br/><i>local</i>]
    I -- follow-up? --> C
```

1. **Wake.** Zagrid notes which window you were using (Windows API via `ctypes`) and grabs a picture of it right away, before the panel can cover anything. The picture stays on your PC unless Claude asks for it.
2. **Listen.** `sounddevice` records the mic, measures loudness for the waveform, and detects when you stop talking.
3. **Transcribe.** `faster-whisper` turns speech into text **on your PC**.
4. **Think.** Your words, the time and the window's title go to **Claude Sonnet 5.5** as text. Claude replies in a fixed JSON shape (`say`, `full_reply`, `keep_listening`) and can call these tools:
   - `look_at_screen`: the window you were using (or its whole monitor), shrunk to 1568 px. The first look reuses the wake-up picture; later looks are fresh, with the panel hidden for a moment.
     If your words clearly point at the screen ("this", "here", "error", "look"...), the screenshot goes along with the first message, which saves a round trip.
   - `add_notion_task`, `list_tasks` (today / overdue / this week / all open) and `complete_task` (closest title → Status **Done**), run by Zagrid's own code
   - `remember`: add or remove a line in `memory.md` (no duplicates, no secrets, at most 40 lines)
   - `open_app` (names from `apps.json`, then your Start menu), `open_web` (an address, or a Google / YouTube / GitHub / Wikipedia / Maps search)
   - `media_control`: play/pause, next, previous, volume, mute (the media keys, via pynput)
   - `read_clipboard`: the text you last copied (Windows API)
   - `reminder`: set, list or cancel. Saved in `reminders.json`; a background thread speaks each one when it's due (waiting until any conversation is over), with the wake word paused so Zagrid can't wake itself
   - the **advisor**, an API feature where Sonnet asks Opus 5.5 for help on hard questions
5. **Speak.** As the reply streams in, the `say` text is cut into sentences. **Kokoro** speaks each one while the next is being made, so there are no gaps.
6. **Repeat** if Claude asked a question or you might follow up. Otherwise the panel closes.

## Setup

**Requirements:** Windows 10/11 (with the Edge WebView2 runtime, which Windows 11 already has), Python 3.13 or newer, a microphone, an [Anthropic API key](https://console.anthropic.com), and (for tasks) a Notion workspace.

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
| `NOTION_TASKS_DATA_SOURCE_ID` | The data source ID of your Tasks database. It needs the columns **Task** (title), **Due** (date), **Area** (select), **Priority** (select: 🔴 High / 🟡 Medium / 🟢 Low), **Status** (status: To do / Doing / **Done**) and **Notes** (text). |

`.env` is git-ignored, so your keys never get committed.

Also allow mic access: **Settings → Privacy & security → Microphone → Let desktop apps access your microphone.**

## Run

```powershell
.venv\Scripts\python.exe main.py
```

Click any window, press **`Ctrl+Alt+Z`** (or say "Alexa"), and talk. Press `Ctrl+C` in the terminal to quit.

The first run downloads the Whisper model (~140 MB). Whisper and the voice then warm up in the background, which takes a few seconds.

> **PowerShell blocks `activate`?** Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or just call `.venv\Scripts\python.exe` directly as above. If you run Zagrid from WSL, use `./.venv/Scripts/python.exe`. Linux Python can't see Windows windows.

## Configuration

| Setting | File | Default | What it does |
|---|---|---|---|
| `USE_ADVISOR` | `zagrid/vision.py` | `True` | `True`: Sonnet answers and consults Opus when needed. `False`: Opus answers everything. |
| `EFFORT` | `zagrid/vision.py` | `"low"` | How hard Claude thinks. Lower means the first word arrives sooner. |
| `MAX_IMAGE_SIDE` | `zagrid/vision.py` | `1568` | Screenshot size sent to Claude. Raise it if small text is misread. |
| `USER_NAME` | `zagrid/vision.py` | `"Rohit"` | What Zagrid calls you |
| Personality | `personality.md` | chill friend | Zagrid's tone of voice, in plain words. Read every time it wakes up |
| Apps | `apps.json` | Spotify, GitHub, Gmail... | Your names for apps and sites → what to open (a program, path, URL or app link like `spotify:`) |
| `WAKE_WORD` / `THRESHOLD` | `zagrid/wakeword.py` | `"alexa"` / `0.5` | The openWakeWord model (swap in a custom one later) and how sure it must be |
| Memory | `memory.md` | empty | What Zagrid knows about you. It edits this itself; you can too. See `memory.example.md` |
| `LOG_SETUP` | `zagrid/vision.py` | `"v5-notion-tasks"` | Label written to the cost log, to compare versions |
| `VOICE` | `zagrid/speech.py` | `"af_heart"` | Kokoro voice. Others include `am_michael`, `bf_emma` and `bm_george`. |
| `SILENCE_AFTER_SPEECH` | `zagrid/audio.py` | `1.5` s | How long a pause ends your turn |
| `MIC` | `zagrid/audio.py` | `"fifine MME"` | Which mic to use (part of its name). `None` = Windows default |

## Cost

Whisper, Kokoro and the Notion API are **free**. Only Claude costs money:

| | Roughly |
|---|---|
| Quick question, no screenshot (e.g. "capital of Japan?") | ~0.1¢ |
| Add a task | ~0.6¢ |
| Question about your screen | ~0.8–1.6¢ |
| Each follow-up (history cached) | ~0.3–0.5¢ |
| When Sonnet consults Opus | +5–6¢ |

Measured on Rohit's PC (Nov 2026). The first conversation after 5 quiet minutes costs ~0.6¢ more, because the cached system prompt has expired.

Every API call is logged to `logs/usage.jsonl` (git-ignored) with its tokens, a rough cost and the time to the first reply text. See the averages with:

```powershell
.venv\Scripts\python.exe -m zagrid.costlog
```

These are estimates. Check the real numbers under **Usage** in the Anthropic console.

## Privacy

- **On your PC:** speech-to-text and the voice run locally, and your audio never leaves your machine.
- **Sent to Anthropic:** the transcribed text and the title of the window you were using. A screenshot is sent only when Claude decides it needs to look.
- **Saved:** screenshots Claude looked at go to `screenshots\`, the cost log to `logs\`, what Zagrid remembers about you to `memory.md`, when you last talked to `state.json`, and your reminders to `reminders.json`. All are git-ignored. Clear them whenever you like.
- **The clipboard is read only when you ask** ("what I copied"), and then sent to Claude.
- **Memory is sent to Anthropic** with every request, as part of the system prompt, so Claude knows it.

## Project structure

```
zagrid/
├── main.py             # hotkey + startup (warms up Whisper and the voice)
├── personality.md      # Zagrid's tone of voice (edit freely)
├── memory.example.md   # what memory.md looks like
├── apps.json           # your app / site names for "open ..."
└── zagrid/
    ├── screenshot.py   # window / monitor capture (Windows API via ctypes)
    ├── audio.py        # mic recording, loudness, end-of-speech detection
    ├── transcribe.py   # speech → text (faster-whisper, local)
    ├── vision.py       # Claude: streaming, tools, advisor, prompts
    ├── memory.py       # memory.md (facts about you) + state.json (last talk, greeting)
    ├── actions.py      # open apps/sites, media keys, clipboard
    ├── reminders.py    # reminders: reminders.json + a checker thread
    ├── costlog.py      # tokens + rough cost per API call → logs/usage.jsonl
    ├── wakeword.py     # "Alexa" wake word (openWakeWord, local)
    ├── notion.py       # Tasks database: add, list, mark done
    ├── sentences.py    # cut streaming text into sentences
    ├── speech.py       # text → speech (Kokoro, local), gapless playback
    ├── panel.py        # the corner panel + centre viewer: states, conversation loop
    └── web/
        ├── panel.html  # how the panel looks: the orb, captions, buttons
        └── viewer.html # the full reply / what you said / screenshot
```

## Roadmap

- [x] Wake word (**"Alexa"** for now; a custom "Zagrid" model later)
- [ ] Tray icon, and start with Windows
- [x] Quick tools: open apps/sites, media, clipboard, reminders
- [x] Notion: daily briefing, list and complete tasks
- [ ] Calendar
- [x] Cost log
- [ ] Automatic screenshot cleanup

## Built with

[Claude API](https://docs.claude.com) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) · [notion-client](https://github.com/ramnes/notion-sdk-py) · [openWakeWord](https://github.com/dscripka/openWakeWord) · [pynput](https://github.com/moses-palmer/pynput) · [sounddevice](https://github.com/spatialaudio/python-sounddevice) · [Pillow](https://python-pillow.org) · [pywebview](https://pywebview.flowrl.com)

<div align="center"><sub>Built step by step as a learning project, with Claude Code.</sub></div>
