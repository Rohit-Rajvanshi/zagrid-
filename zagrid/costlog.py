"""Log tokens and a rough cost for every Claude API call, one JSON line each,
to logs/usage.jsonl. Run `python -m zagrid.costlog` for a summary."""
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).parent.parent / "logs" / "usage.jsonl"

# Dollars per million tokens. A cache write (5-minute) costs 1.25x input.
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20},
}


def log_usage(response, setup, conversation, turn, first_text_s):
    """setup: which version of Zagrid made the call (to compare before and
    after). first_text_s: seconds until the first reply text arrived."""
    u = response.usage
    written = u.cache_creation_input_tokens or 0
    read = u.cache_read_input_tokens or 0
    # "iterations" splits the call into parts, each with its own model (an
    # advisor consultation runs on Opus). model None = the request's model.
    parts = u.iterations or [u]
    cost = sum(_cost(p, getattr(p, "model", None) or response.model)
               for p in parts)
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "setup": setup, "conversation": conversation, "turn": turn,
        "model": response.model, "input": u.input_tokens,
        "cache_write": written, "cache_read": read,
        "output": u.output_tokens, "cost_usd": round(cost, 5),
        "first_text_s": first_text_s,
        # Everything the API reported (advisor calls show up in here).
        "usage": u.to_dict(),
    }
    LOG_FILE.parent.mkdir(exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def _cost(part, model):
    price = PRICES.get(model, PRICES["claude-opus-5-5"])
    tokens = lambda name: getattr(part, name, 0) or 0  # missing counts as 0
    return (tokens("input_tokens") * price["input"]
            + tokens("cache_creation_input_tokens") * price["input"] * 1.25
            + tokens("cache_read_input_tokens") * price["cache_read"]
            + tokens("output_tokens") * price["output"]) / 1_000_000


def summary():
    """Average cost per spoken turn, first turns vs follow-ups, per setup."""
    turns = defaultdict(float)  # (setup, conversation, turn) -> cost
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        turns[(e["setup"], e["conversation"], e["turn"])] += e["cost_usd"]
    groups = defaultdict(list)
    for (setup, _conv, turn), cost in turns.items():
        groups[(setup, "first turn" if turn == 1 else "follow-up")].append(cost)
    for (setup, kind), costs in sorted(groups.items()):
        avg = sum(costs) / len(costs)
        print(f"{setup:28} {kind:11} {len(costs):3} turns  avg ${avg:.4f}")


if __name__ == "__main__":
    summary()
