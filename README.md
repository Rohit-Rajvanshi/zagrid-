# Zagrid

A voice-first personal assistant for Windows. Press a hotkey, talk about what's on your screen, and Zagrid answers out loud, or adds a task to Notion for you.

## What it does

1. **`Ctrl+Alt+Z`** takes a screenshot of the window you're looking at.
2. A small popup opens with the screenshot and a mic that's **already listening**. You can see your voice as a live waveform.
3. You speak. It stops recording when you pause, and your speech is turned into text **locally** with Whisper.
4. The screenshot and your words go to **Claude**, which replies **out loud**.
5. It's a conversation, not a single command:
   - **Ask about the screen** ("what does this line mean?"). Zagrid explains, then keeps listening for follow-ups.
   - **Be vague.** Zagrid asks one short question at a time until it understands.
   - **"Add this to Notion"**: Zagrid creates a row in the Notion **Planner → Tasks** database, filling in Task, Due, Area, Priority and Notes when they're clear, then says *"Done, Rohit."*
6. Say "thanks" or "got it", or just stay quiet, and the popup closes.

Popup controls: click the mic to stop recording early or to interrupt Zagrid while it's speaking. `Esc` closes the popup.

## How it works

```
hotkey ─► screenshot ─► popup ─► mic ─► Whisper (local) ─► Claude (vision + tools)
                          ▲                                   │
                          └──── listen again ◄── speak reply ◄┘
                                                              │
                                              add_notion_task ─► Notion
```

| File | Job |
|---|---|
| `main.py` | Entry point: registers the hotkey and opens a popup for each capture |
| `zagrid/screenshot.py` | Finds the active window (Windows API via `ctypes`) and saves a PNG |
| `zagrid/ui.py` | The tkinter popup and the conversation states: listening → transcribing → thinking → speaking |
| `zagrid/audio.py` | Records the mic, measures loudness for the waveform, and detects when you stop talking |
| `zagrid/transcribe.py` | Speech to text with `faster-whisper` (`base.en` model, runs on the CPU) |
| `zagrid/vision.py` | The conversation with Claude: screenshot, history, structured replies, and the Notion tool loop |
| `zagrid/notion.py` | Creates a task row in the Notion Tasks database |
| `zagrid/speech.py` | Text to speech with the voice built into Windows (System.Speech via PowerShell) |

## Setup

Requires Windows and Python 3.13 or newer.

```powershell
cd C:\Users\ryuga\zagrid
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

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

## Roadmap

- [ ] Wake word ("Zagrid") as a second trigger alongside the hotkey
- [ ] Start automatically with Windows
