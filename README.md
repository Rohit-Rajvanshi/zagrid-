# Zagrid

A voice-first personal assistant for Windows. Press a hotkey, talk about what's on your screen, and Zagrid answers out loud, or adds a task to Notion for you.

## What it does

1. **`Ctrl+Alt+Z`** takes a screenshot of the window you're looking at.
2. A small panel appears in the **top-right corner** (like Siri on a Mac) with the mic **already listening** and a live waveform of your voice. It **never takes focus**: you stay in the app you were using, and you can keep typing there.
3. You speak. It stops recording when you pause, and your speech is turned into text **locally** with Whisper.
4. The screenshot and your words go to **Claude**. Zagrid **says** a short 2–3 sentence status out loud in a natural voice (Kokoro, running locally), and the full answer waits behind the **Reply** button. The reply is **streamed**: Zagrid starts talking at the first finished sentence, while Claude is still writing the rest.
5. It's a conversation, not a single command:
   - **Ask about the screen** ("what does this line mean?"). Zagrid explains, then keeps listening for follow-ups.
   - **Be vague.** Zagrid asks one short question at a time until it understands.
   - **"Add this to Notion"**: Zagrid creates a row in the Notion **Planner → Tasks** database, filling in Task, Due, Area, Priority and Notes when they're clear, then says *"Done, Rohit."*
6. Say "thanks" or "got it", or just stay quiet, and the panel closes itself.

### The panel

```
┌──────────────────────────────────────────────────────┐
│ [screenshot]  (◉)  ▁▂▅▇█▇▅▂▁▂▃▆█▇▄▂▁▃▅          ✕    │
│  thumbnail   orb   LISTENING     [You said] [Reply]  │
└──────────────────────────────────────────────────────┘
```

- **Orb:** the mic button. Its color and animation show the state: pink while **listening** (pulses with your voice), violet with a spinning ring while **thinking**, cyan while **speaking**, and a green check when **done**.
- **Bars:** your real voice while listening, a moving wave while Zagrid speaks, and a ripple while it thinks.
- **Thumbnail:** click it to see the screenshot full size.
- **You said / Reply:** open your full transcribed prompt or Zagrid's full answer in a viewer in the center of the screen. Press `Esc` or ✕ to close it.
- **Tap the orb** to stop recording early, to interrupt Zagrid, or to talk again. Click ✕ to close the panel.

## How it works

```
hotkey ─► screenshot ─► panel ─► mic ─► Whisper (local) ─► Claude (vision + tools, streamed)
                          ▲                                   │ "say" text, piece by piece
                          │                                   ▼
                          └── listen again ◄── Kokoro voice ◄── sentence splitter
                                                              │
                                              add_notion_task ─► Notion
```

| File | Job |
|---|---|
| `main.py` | Entry point: registers the hotkey and opens a panel for each capture |
| `zagrid/screenshot.py` | Finds the active window (Windows API via `ctypes`) and saves a PNG |
| `zagrid/ui.py` | The corner panel (borderless, always on top, never focused): the orb, waveform and buttons, plus the conversation states listening → transcribing → thinking → speaking |
| `zagrid/viewer.py` | The center viewer for the full prompt, the reply, or the screenshot |
| `zagrid/theme.py` | Colors per state, color blending, rounded thumbnail and rounded window corners |
| `zagrid/audio.py` | Records the mic, measures loudness for the waveform, and detects when you stop talking |
| `zagrid/transcribe.py` | Speech to text with `faster-whisper` (`base.en` model, runs on the CPU) |
| `zagrid/vision.py` | The conversation with Claude: screenshot, history, streamed structured replies, the Notion tool loop, and the model setup (see below) |
| `zagrid/notion.py` | Creates a task row in the Notion Tasks database |
| `zagrid/speech.py` | Natural text to speech with Kokoro (local). Makes the next sentence while the current one plays |
| `zagrid/sentences.py` | Cuts streaming text into whole sentences so each can be spoken right away |

## Setup

Requires Windows and Python 3.13 or newer.

```powershell
cd C:\Users\ryuga\zagrid
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env

mkdir models
curl -L -o models\kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
curl -L -o models\voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

The `models\` folder (about 350 MB, the Kokoro voice) is git-ignored.

Then fill in `.env`:

| Key | Where to get it |
|---|---|
| `ANTHROPIC_API_KEY` | console.anthropic.com → API keys |
| `NOTION_TOKEN` | notion.so/profile/integrations → New integration. Then open the **Planner** page → ••• → Connections → add the integration |
| `NOTION_TASKS_DATA_SOURCE_ID` | Already set to the Planner → Tasks database |

`.env` is git-ignored, so keys never get committed.

## Run

```powershell
.venv\Scripts\activate
python main.py
```

Click any window, press `Ctrl+Alt+Z`, and talk. Press `Ctrl+C` in the terminal to quit.

The first run downloads the Whisper model (about 140 MB). Screenshots are saved in `screenshots\`, which is also git-ignored.

## Which model answers

`USE_ADVISOR` at the top of `zagrid/vision.py` picks the setup:

- **`True` (default):** **Claude Sonnet 5.5** (faster, and half Opus's price) answers everything. When a question is genuinely hard (tricky code, math, a confusing screenshot), Sonnet decides by itself to consult **Claude Opus 5.5** through the API's *advisor tool*, then answers with that guidance. Zagrid says "Let me think about that one" while it does.
- **`False`:** **Claude Opus 5.5** at low effort answers everything (the setup from commit `e5af1a9`).

## Roadmap

- [ ] Wake word ("Zagrid") as a second trigger alongside the hotkey
- [ ] Start automatically with Windows
