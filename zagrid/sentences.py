"""Cut streaming text into whole sentences, so each can be spoken as soon
as it's complete."""
import re

# A sentence ends with . ! or ? (maybe followed by a quote or bracket) and
# then a space. "3.5" doesn't match: no space after the dot.
END = re.compile(r"[.!?]+[\"')\]]*\s+")

# Words that end with a dot but don't end the sentence.
ABBREVIATIONS = {"e.g.", "i.e.", "mr.", "mrs.", "ms.", "dr.", "vs.", "st."}


class SentenceSplitter:
    def __init__(self):
        self.buffer = ""

    def feed(self, text):
        """Add newly arrived text. Returns the sentences now complete."""
        self.buffer += text
        sentences, start = [], 0
        for match in END.finditer(self.buffer):
            candidate = self.buffer[start:match.end()].strip()
            last_word = candidate.split()[-1].lower()
            if last_word in ABBREVIATIONS:
                continue  # "e.g. " isn't the end; keep going
            sentences.append(candidate)
            start = match.end()
        self.buffer = self.buffer[start:]
        return sentences

    def flush(self):
        """The text is finished: return whatever is left as the last one."""
        rest, self.buffer = self.buffer.strip(), ""
        return [rest] if rest else []
