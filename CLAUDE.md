# Zagrid

A personal voice assistant for Windows, built step by step as a learning project.
Status (2026-11-28): **v2 finished and pushed. The project is wrapped up**; the open items below are ideas for later, not work in progress.

## What it does
1. "Alexa" (openWakeWord) or Ctrl+Alt+Z → the corner panel opens, mic listening. The active window is noted and pictured locally right away
2. Speech → text locally (Whisper) → Claude Sonnet 5.5, **text only** (time, window title, how long since the last talk)
3. Claude calls tools only when needed: look_at_screen, Notion (add / list / complete tasks), remember (memory.md), open_app / open_web, media_control, read_clipboard, reminder, plus the Opus advisor for hard questions
4. The reply streams back as JSON (say / full_reply / keep_listening); "say" is spoken sentence by sentence by Kokoro, with live captions in the panel
5. Follow-ups until Rohit is done or goes quiet. Notion tasks are added and completed with no confirmation step, by Rohit's choice

## Stack
- Python 3.13 on Windows. Project at C:\Users\ryuga\zagrid (venv in .venv). From WSL, run `.venv/Scripts/python.exe`
- UI: pywebview 6.2.1 (Edge WebView2), pages in zagrid/web/. The panel is shown with the WinForms `Show()` via `Invoke`, never pywebview's `show()` (that calls Activate() and steals focus), and has WS_EX_NOACTIVATE + WS_EX_TOOLWINDOW
- Mic: sounddevice + numpy, `MIC = "fifine MME"` in audio.py. STT: faster-whisper base.en. TTS: Kokoro (kokoro-onnx, models/ git-ignored). Wake word: openWakeWord "alexa" (ONNX)
- Claude API (`anthropic` SDK). USE_ADVISOR in vision.py: True = claude-sonnet-5-5 + claude-opus-5-5 advisor; False = claude-opus-5-5 at effort low. Two cache breakpoints in the system prompt (prompt + personality, then memory). Every call is logged to logs/usage.jsonl (`python -m zagrid.costlog`)
- Notion API (`notion-client`, API version 2025-09-03, Tasks *data source* ID). Status options: To do / Doing / Done
- Secrets live in `.env`, never in code, and `.env` is never committed. memory.md, state.json, reminders.json, logs/, screenshots/ and old_ui/ (the old tkinter panel, kept as .txt) are git-ignored

## Working rules (follow these every session)
- **One phase or step at a time.** After each one: stop, explain what was written and why in plain words, say how to test it, and wait for Rohit to confirm it works before moving on. Commit at the end of each, and keep README.md true.
- **Inside an approved phase, Claude may write the code** (Rohit's v2 brief). For small learning steps, the earlier rule still applies: if it's something Rohit could reasonably write, offer to let him try, then review.
- **Ask before** adding a library (say what and why), deleting or renaming modules, or changing `.env` keys.
- **Stay in scope.** No drive-by refactors.
- **If part of a request is a bad idea once you've read the code,** say why and propose an alternative instead of silently doing it.
- **When Rohit is stuck,** ask guiding questions one at a time instead of giving the answer.

## Progress
- [x] v1: hotkey → screenshot → Whisper → Claude → Kokoro, Notion add task, advisor (tests passed 2026-11-26)
- [x] Wake word "Alexa" (openWakeWord), paused while a conversation or a reminder is speaking
- [x] v2 phase 1: screenshot as a tool, plus cost log. First turns 1.31¢ → 0.81¢ on average; a text-only question costs ~0.1¢
- [x] v2 phase 2: personality.md, memory.md + remember tool, greetings (state.json)
- [x] v2 phase 3: signature sounds were built, then **removed at Rohit's request**. Don't add sounds back unless he asks
- [x] v2 phase 4: quick tools (apps.json + Start menu, web search, media keys, clipboard, reminders.json)
- [x] v2 phase 5: Notion briefing, list_tasks, complete_task
- [x] v2 phase 8: webview panel with animated orb (design: aubergine #1C1727, Bahnschrift + Segoe UI Variable, a colour per state)
- [x] Pushed to GitHub: github.com/Rohit-Rajvanshi/zagrid-
- [ ] Later, not started: v2 phase 6, click & type on screen. Plan: computer_toolset_20260801 (the only computer-use tool Sonnet 5.5 accepts), pynput to execute, scale coordinates from the shrunk screenshot (second monitor at x = -1920), panel click-through while acting, Ctrl+Alt+X / wake word to stop, a step limit, and ask out loud before send / post / delete / buy / submit / closing unsaved work. Check in the live docs whether the advisor and structured output work alongside the toolset
- [ ] Later: a custom "Zagrid" wake word. Colab training didn't work out; Porcupine needs a business email
- [ ] Rohit reviews every line of the code (written mostly by Claude)
