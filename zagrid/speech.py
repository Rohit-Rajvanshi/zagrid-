"""Speak text out loud with the voice built into Windows."""
import os
import subprocess

# Full path, so it works even if PowerShell isn't on the PATH.
POWERSHELL = os.path.join(
    os.environ.get("SystemRoot", r"C:\Windows"),
    r"System32\WindowsPowerShell\v1.0\powershell.exe",
)

# A tiny PowerShell script that uses Windows' own speech engine
# (System.Speech). The text arrives on stdin, not in the command itself,
# so quotes or symbols in Claude's reply can't break the command.
SCRIPT = (
    "[Console]::InputEncoding = [Text.Encoding]::UTF8;"
    "Add-Type -AssemblyName System.Speech;"
    "$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "$voice.Rate = 1;"  # -10 (slow) to 10 (fast); 0 is normal
    "$voice.Speak([Console]::In.ReadToEnd())"
)


class Speaker:
    def __init__(self):
        self._process = None

    def speak(self, text):
        """Blocks until speaking finishes (or stop() is called)."""
        self._process = subprocess.Popen(
            [POWERSHELL, "-NoProfile", "-Command", SCRIPT],
            stdin=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,  # no black console flash
        )
        self._process.communicate(text.encode("utf-8"))

    def stop(self):
        """Cut the voice off mid-sentence."""
        if self._process and self._process.poll() is None:
            self._process.kill()
