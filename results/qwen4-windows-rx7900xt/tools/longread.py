#!/usr/bin/env python3
"""longread.py NAME [PORT] : long-context read + decode, shaped like the Linux 92K test (92,635-token prompt, answer ~100-130 tokens,
one cold read per request). The Linux document came from the Linux-only bench module, so this one is a synthetic text of the same size
with a free-text question (greedy). Speeds are taken from the engine log's per-request line afterwards (prefill tok/s, decode tok/s)."""
import json, random, sys, time, urllib.request
from pathlib import Path

NAME = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 18082
OUT = Path(r"E:\qwen4-win\runs") / f"{NAME}.longread.jsonl"
TOPICS = ["a harbor town", "a copper mine", "a mountain railway", "an orchard cooperative", "a lighthouse keeper's log", "a textile mill"]
WORDS_PER_TOKEN = 0.80          # prose with punctuation; checked against the server's prompt_tokens below


def document(tokens, seed):
    rnd = random.Random(seed)
    subj = ["the keeper", "the miller", "a clerk", "the engineer", "two traders", "the council", "a fisherman", "the foreman"]
    verb = ["recorded", "repaired", "argued about", "sold", "inspected", "delayed", "counted", "described"]
    obj = ["the winter stores", "a broken signal", "the copper ledger", "new nets", "the bridge tolls", "a late shipment", "the lamp oil",
           "the river crossing"]
    when = ["at dawn", "before the storm", "on market day", "after the flood", "in the evening", "during the fair"]
    parts, n = [], 0
    target = int(tokens * WORDS_PER_TOKEN)
    while n < target:
        s = f"{rnd.choice(when).capitalize()}, {rnd.choice(subj)} {rnd.choice(verb)} {rnd.choice(obj)} near {rnd.choice(TOPICS)}."
        parts.append(s); n += len(s.split())
    return " ".join(parts)


for i, tok in enumerate((92635, 92635)):
    doc = document(tok, seed=7000 + i)
    q = "\n\nIn about 100 words, describe what this record is about: the people, the places and the recurring events."
    body = {"model": "qwen4-35b-a3b", "messages": [{"role": "user", "content": doc + q}], "max_tokens": 600, "temperature": 0.0}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    r = json.load(urllib.request.urlopen(req, timeout=3600))
    u = r.get("usage", {}); m = r["choices"][0]["message"]
    rec = {"name": NAME, "i": i, "usage": u, "finish": r["choices"][0].get("finish_reason"), "wall_s": round(time.monotonic() - t0, 1),
           "content": m.get("content") or ""}
    with open(OUT, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"longread {i}: prompt {u.get('prompt_tokens')} tok, out {u.get('completion_tokens')}, finish {rec['finish']}, {rec['wall_s']} s",
          flush=True)
print("LONGREAD_DONE", flush=True)
