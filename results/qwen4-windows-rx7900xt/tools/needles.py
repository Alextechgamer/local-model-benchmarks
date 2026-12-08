#!/usr/bin/env python3
"""needles.py NAME [PORT] : Windows rebuild of the Linux gate's needle test (gate-needles: ctx 8192 + 95000 tokens, cold + warm,
--reps 2, temperature 1.0, 512-token cap; the Linux bench_ctx.py itself is Linux-only, so the document and codes here are new).
Each document hides 3 codes (at ~15%, ~50%, ~85%); the question asks for all three. "found" = codes present in the final answer
(content), as the Linux "needles_in_answer"; codes found only in the reasoning are reported separately. Results -> runs/NAME.needles.jsonl."""
import json, random, sys, time, urllib.request
from pathlib import Path

NAME = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 18082
OUT = Path(r"E:\qwen4-win\runs") / f"{NAME}.needles.jsonl"
VOCAB = ("river stone engine market window garden signal paper winter copper harbor ledger planet circuit valley lantern orchard "
         "bridge cotton thunder mirror falcon meadow anchor velvet summit canyon").split()
WORDS_PER_TOKEN = 32768 / 36474          # measured on this server with this vocabulary (probe read32768 = 36,474 prompt tokens)


def document(tokens, seed):
    rnd = random.Random(seed)
    n = int(tokens * WORDS_PER_TOKEN)
    words = [rnd.choice(VOCAB) for _ in range(n)]
    codes = [f"{rnd.choice('KMPRTVX')}{rnd.randint(1000, 9999)}-{rnd.choice('ABCDEFGH')}{rnd.randint(10, 99)}" for _ in range(3)]
    for frac, (k, c) in zip((0.15, 0.50, 0.85), enumerate(codes, 1)):
        words.insert(int(n * frac), f". The secret access code number {k} is {c} .")
    return " ".join(words), codes


def chat(text, label):
    q = ("\n\nQuestion: the text above contains three secret access codes. List all three codes exactly as written, "
         "one per line, and nothing else.")
    body = {"model": "qwen4-35b-a3b", "messages": [{"role": "user", "content": text + q}], "max_tokens": 512, "temperature": 1.0}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    r = json.load(urllib.request.urlopen(req, timeout=3600))
    m = r["choices"][0]["message"]
    return m.get("content") or "", m.get("reasoning_content") or m.get("reasoning") or "", r.get("usage", {}), \
        r["choices"][0].get("finish_reason"), round(time.monotonic() - t0, 1)


total = found_all = 0
for rep in (1, 2):
    for ctx in (8192, 95000):
        doc, codes = document(ctx, seed=ctx * 10 + rep)
        for phase in ("cold", "warm"):          # warm = the same document again (conversation cache)
            content, reasoning, usage, fin, wall = chat(doc, f"{ctx}-{phase}-r{rep}")
            hit = [c for c in codes if c in content]
            hit_r = [c for c in codes if c in reasoning and c not in content]
            total += 3; found_all += len(hit)
            rec = {"name": NAME, "ctx": ctx, "phase": phase, "rep": rep, "codes": codes, "found_in_answer": len(hit),
                   "found_only_in_reasoning": len(hit_r), "finish": fin, "usage": usage, "wall_s": wall, "answer": content[-400:]}
            with open(OUT, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"{ctx:>6} {phase} r{rep}: {len(hit)}/3 in answer (+{len(hit_r)} only in reasoning), prompt {usage.get('prompt_tokens')} "
                  f"tok, out {usage.get('completion_tokens')}, finish {fin}, {wall} s", flush=True)
print(f"NEEDLES_SUMMARY {NAME}: {found_all}/{total} codes in the answer", flush=True)
