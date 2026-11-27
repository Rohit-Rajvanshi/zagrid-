# Zagrid

A personal assistant for Windows, built step by step as a learning project.

## Current feature: screen → voice conversation → Notion
1. Press Ctrl+Alt+Z (later: say "Zagrid") → screenshot of the active window
2. Popup shows the screenshot, mic already listening (live waveform)
3. Speech → text locally (Whisper) → Claude (vision) with the screenshot
4. Claude replies out loud (Windows TTS). It can answer questions about the
   screen, ask ONE clarifying question at a time, and keep listening for
   follow-ups; the conversation ends when Rohit is done (or stays silent)
5. "Add this to Notion" → Claude calls the add_notion_task tool directly (no
   confirmation step, by Rohit's choice) → row in Planner → Tasks database

## Stack
- Python 3.13, running on Windows. Project lives at C:\Users\ryuga\zagrid (venv in .venv)
- UI: tkinter. Mic: sounddevice + numpy. Speech-to-text: faster-whisper (local, base.en). Text-to-speech: Kokoro (kokoro-onnx, local, models/ git-ignored), streamed sentence by sentence from Claude's streaming reply
- Claude API (`anthropic` SDK). USE_ADVISOR in vision.py: True = claude-sonnet-5-5 executor + claude-opus-5-5 advisor tool (beta, being trialled); False = claude-opus-5-5 at effort low (fallback setup, commit e5af1a9). Notion API (`notion-client`, API version 2025-09-03, pages are created under the Tasks *data source* ID)
- Secrets live in a `.env` file, never in code. `.env` is never committed.

## Working rules (follow these every session)
- **One step at a time.** After each step: stop, explain what was written and why in plain words, say how to run/test it, and wait for the user to confirm it works before moving on.
- **Small steps.** Roughly under 50 lines per step.
- **Ask before adding libraries.** Say what the library is and why it's needed, then wait for an OK.
- **Let the user write it first.** If a part is something the user could reasonably write, say so and let them try. Then review their code instead of writing it.
- **Stay in scope.** Don't refactor or touch files outside the current step.
- **When the user is stuck,** ask guiding questions one at a time instead of giving the answer.

## Progress
- [x] Hotkey → active-window screenshot
- [x] Corner panel (never takes focus) → Whisper → streamed Claude reply spoken by Kokoro, follow-up questions, "You said"/"Reply" viewers
- [x] Notion tool → Planner → Tasks
- [x] Sonnet 5.5 + Opus 5.5 advisor (USE_ADVISOR); screenshots shrunk to 1568 px before sending
- All 7 manual tests passed with real keys on Rohit's PC (2026-11-26)
- [ ] Rohit reviews every line of the code (written mostly by Claude while he was away)
- [ ] Push to GitHub (Rohit creates the repo and runs `gh auth login` himself)
- [x] Wake word (openWakeWord, built-in "Alexa" model for now) in zagrid/wakeword.py; paused while a popup is open. Tested by Rohit 2026-11-27
- [ ] Real "Zagrid" word: Colab training didn't work out; Rohit may switch to Porcupine once he has a business email
