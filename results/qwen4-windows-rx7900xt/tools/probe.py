#!/usr/bin/env python3
"""probe.py NAME [PORT] : Windows port of Linux official/tools/ab_probe.py (recovered from the 2026-12-05 03:00 session log).
Same workload: 3 warm-up chats (512 tokens, temp 0, not measured), then the same 6 fixed prompts twice (384 tokens, temp 0).
Difference: the Linux cold reads (4K/32K) used bench.document() from a Linux-only module; here read4096/read32768 use a fixed
synthetic document (seeded word list), so prompt speeds are indicative only, not comparable byte-for-byte.
Every answer -> E:\\qwen4-win\\runs\\NAME.jsonl; summary line printed at the end."""
import json, random, statistics, sys, time, urllib.request
from pathlib import Path

NAME = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 18082
OUT = Path(r"E:\qwen4-win\runs") / f"{NAME}.jsonl"
OUT.parent.mkdir(parents=True, exist_ok=True)
WARM = ["Write a haiku about a lighthouse.", "What is the capital of Australia, and why is it not Sydney?",
        "Give three tips for keeping a sourdough starter alive."]
P = ["Write a Python function that returns the n-th Fibonacci number iteratively, with a docstring.",
     "Explain in plain words how a hash table handles collisions.",
     "List the planets of the solar system in order, with one fact about each.",
     "Translate into French: 'The train leaves at seven, so we should be at the station by half past six.'",
     "A shop sells pens at 3 for 2 euros. How much do 14 pens cost? Show the steps.",
     "Write a short bash script that counts the lines in every .txt file of a folder and prints the total."]


def chat(prompt, mt, label):
    body = {"model": "qwen4-35b-a3b", "messages": [{"role": "user", "content": prompt}], "max_tokens": mt, "temperature": 0.0,
            "stream": True, "stream_options": {"include_usage": True}}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic(); tf = None; c, r, u, fin = [], [], {}, None
    with urllib.request.urlopen(req, timeout=1800) as resp:
        for raw in resp:
            l = raw.decode("utf-8", "replace").strip()
            if not l.startswith("data:"):
                continue
            d = l[5:].strip()
            if d == "[DONE]":
                break
            ev = json.loads(d); u = ev.get("usage") or u
            for ch in ev.get("choices") or []:
                fin = ch.get("finish_reason") or fin; dl = ch.get("delta") or {}
                x, y = dl.get("content") or "", dl.get("reasoning_content") or dl.get("reasoning") or ""
                if (x or y) and tf is None:
                    tf = time.monotonic()
                c.append(x); r.append(y)
    t1 = time.monotonic(); ct = u.get("completion_tokens")
    rec = {"name": NAME, "label": label, "max_tokens": mt, "content": "".join(c), "reasoning": "".join(r), "usage": u, "finish": fin,
           "ttft_s": round((tf or t1) - t0, 3), "wall_s": round(t1 - t0, 3),
           "client_decode": round((ct - 1) / (t1 - tf), 2) if ct and ct > 1 and tf and t1 > tf else None}
    with open(OUT, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(label, u.get("prompt_tokens"), ct, rec["client_decode"], rec["ttft_s"], flush=True)
    return rec


def doc(words, seed):
    rnd = random.Random(seed)
    vocab = ("river stone engine market window garden signal paper winter copper harbor ledger planet circuit valley "
             "lantern orchard bridge cotton thunder mirror falcon meadow anchor velvet summit canyon").split()
    body = " ".join(rnd.choice(vocab) for _ in range(words))
    return f"[doc {words}] Read this text and reply with one word.\n\n{body}"


for i, p in enumerate(WARM):
    chat(p, 512, f"warm{i}")
dec = []
for rep in (1, 2):
    for i, p in enumerate(P):
        dec.append(chat(p, 384, f"p{i}-r{rep}")["client_decode"])
reads = {}
for L in (4096, 32768):
    rec = chat(doc(L, L + 11), 1, f"read{L}")
    pt = rec["usage"].get("prompt_tokens") or 0
    reads[L] = round(pt / rec["ttft_s"], 1) if rec["ttft_s"] else None
d = [x for x in dec if x]
print(f"PROBE_SUMMARY {NAME}: short decode mean {statistics.mean(d):.1f} tok/s, median {statistics.median(d):.1f}, "
      f"min {min(d):.1f}, max {max(d):.1f} (n={len(d)}); prompt read tok/s {reads}", flush=True)
print("AB_PROBE_DONE", flush=True)
