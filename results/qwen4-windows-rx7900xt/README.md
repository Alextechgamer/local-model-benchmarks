# Qwen4-35B-A3B on Windows 11, RX 7900 XT (Strata q4-lite, HIP)

This page compares my Linux daily setup with the same setup running natively on Windows, on the same PC. It also covers three tuning tests run on 2026-12-07/08.

**In short:** with one setting changed (`--prefill auto:32768`), Windows writes answers faster than my Linux daily setup (~155 vs 142 tok/s). It also reads a ~92K-token prompt within about 2% of Linux (~3,060 vs 3,120-3,130 tok/s).

## Setup

| | |
|---|---|
| GPU | AMD Radeon RX 7900 XT, 20 GB (gfx1100). The desktop and other apps run on a second card (RX 6600), so the 7900 XT is empty before each load |
| CPU / RAM | 12 cores / 24 threads, about 46 GB of RAM free at load |
| OS / driver | Windows 11 Pro 26100, AMD Adrenalin 32.0.32029.2010 |
| Engine | Strata q4-lite `0.1.76-windows-x86_64-hip-rdna3`, build aa611eaf7274, ROCm (TheRock) 10.2.0, hipBLASLt 1.5.0 with the gfx1100 tuning table |
| Model | Qwen4-35B-A3B Q4_K_M as a Strata pack, plus its PLE table, an MTP draft layer (Q8_0) and a uniform 40x256 expert profile |
| Linux reference | the same PC under Linux, engine 0.1.74 `linux-hip-rx7900`, config `daily-v2` ([configs/daily-v2.linux-reference.json](configs/daily-v2.linux-reference.json)) |

The Windows config ([configs/daily-v2-win.json](configs/daily-v2-win.json)) mirrors Linux daily-v2:
- `--expert-cache 5900`, `--spec 3`, `--spec-min-p 0.2`, `--max-context 131072`, `--pcie-frac 0.30`, MTP, vision on the CPU;
- the same five `STRATA_*` switches.

The differences from Linux:
- **Engine version:** 0.1.76 on Windows, 0.1.74 on Linux.
- **PLE table:** Windows uses Strata's PLE-table file in place of the original second GGUF shard.
- **Reserved VRAM:** Strata's server raises `--vram-reserve-mib` to 1280 on Windows, to leave room for the display driver.
- **GPU selection:** the start script looks up which HIP device is the 7900 XT on every start, because Windows can renumber the cards after a reboot.
- **Prompt chunks:** `--prefill auto:32768` (test 1 below).

## Workloads ([tools/](tools/))

| Tool | What it does |
|---|---|
| `probe.py` | A port of the Linux `ab_probe.py`. 3 warm-up chats, then 6 fixed prompts twice: greedy, 384 tokens each. "Short decode" is the mean over those 12 answers. It also does one cold read of a synthetic 4K-token and 32K-token document |
| `longread.py` | Two ~91.3K-token synthetic documents (91,352 and 91,254 tokens), each followed by a question with a free-text answer. Greedy, up to 600 tokens. The prompt-read and decode speeds come from the engine's own log line |
| `needles.py` | ~8K- and ~95K-token documents with 3 hidden codes each, read cold and warm, 2 repeats, temperature 1.0 |
| `run_tests.ps1` | For each config: checks that the card is idle, starts the server, runs `probe.py` twice and `longread.py` once, pulls the speed lines from the engine log, then stops the server |

**Caveats:**
- The Linux long-context numbers come from a different (Linux-only) document of 92,635 tokens. The long-read comparison with Linux is therefore close but not like-for-like.
- Every number is from a single machine, with one server load per setting.

## Results

### Baseline (loads 5-7, `--prefill auto`)

| Load | Conditions | Short decode, tok/s (run 1 / run 2) | ~92K read, tok/s | Decode after 92K |
|---|---|---|---|---|
| 5 | after a restart, 7900 XT empty, power limit -10% | 140.8 / 153.0 | | |
| 6 | power limit -10% | 155.8 / 158.4 | 2,467 / 2,510 | 147.6 / 156.3 |
| 7 | power limit 0% | 154.2 / 157.7 | 2,592 / 2,556 | 148.1 / 158.2 |
| Linux daily-v2 | | 142 (same probe: 145-149) | 3,120-3,132 | 131-142 |

- **Needles (2026-12-08 00:30, between loads 5 and 6):** 24 of 24 codes found. All answers finished normally, there were 0 non-finite values and the engine never restarted.
- **The ~20% prompt-read gap** was the open question at this point.

**Power-limit A/B (load 6 vs load 7):** -10% costs about 3% on long reads and nothing on decode. It does not explain the gap.

### Test 1: prompt chunk size (`--prefill`)

Under Windows, `--prefill auto` picks 6,144-token chunks, and the prompt path borrows only 1,192 expert-cache slots. Under Linux, the same model borrowed about 5,600-5,700 slots. A 7900 XTX report in Strata's AMD notes measured +23% at 74K with `auto:32768`.

| | `auto` (6,144-token chunks) | `auto:16384` | `auto:32768` (picks 28,672-token chunks) | Linux daily-v2 |
|---|---|---|---|---|
| prompt-path borrowed slots | 1,192 (2.11 GiB) | 2,900 (5.14 GiB) | 4,951 (8.78 GiB) | ~5,600-5,700 |
| short decode | 154.2 / 157.7 | 156.3 / 159.0 | 156.4 / 154.9 | 142 |
| 4K read | 2,371 / 2,492 | 2,431 / 2,514 | 2,411 / 2,514 | |
| 32K read | 2,737 / 2,750 | 2,989 / 2,978 | 3,088 / 3,084 | |
| ~92K read | 2,592 / 2,556 | 2,967 / 2,980 | **3,054 / 3,070** | 3,120-3,132 |
| decode after 92K | 148.1 / 158.2 | 148.3 / 161.7 | 147.5 / 156.2 | 131-142 |

**Result:**
- `auto:32768` reads a ~92K prompt 18-20% faster and a 32K prompt about 12% faster.
- Decode does not change.
- 864 MiB of VRAM stayed free with everything loaded, there were 0 non-finite values, and the long-read answers matched the baseline almost word for word.

This is now the daily setting.

### Test 2: draft-head confidence (`--spec-min-p`, with `auto:32768`)

| | 0.2 | 0.3 | 0.5 |
|---|---|---|---|
| short decode | **156.4 / 154.9** | 155.2 / 153.8 | 146.7 / 146.4 |
| drafts accepted (probe requests) | 67.1% | 70.2% | 80.3% |
| decode over all probe requests (engine log) | **151.0** | 148.3 | 140.7 |
| ~92K read | 3,054 / 3,070 | 3,066 / 3,082 | 3,038 / 3,045 |

**Result:**
- A stricter setting gets more draft guesses accepted, but each verify window is shorter, so it is slower overall.
- 0.2 stays best. The lower acceptance rate on Windows (versus 76-83% in older Linux runs) is this trade-off, not a fault.

### Already in place on Windows, so not a lever

| Checked | Engine log |
|---|---|
| hipBLASLt tuning table loads | `hipBLASLt tuning enabled (32 rows, gfx1100, version 100500)` |
| Matrix-core prompt attention (`STRATA_HIP_WMMA`) | already on |
| Expert arena pinned | 100% of the non-resident experts (7.18 GiB) |
| Shared-expert stream (`STRATA_SH_STREAM`) | off (the HIP default) |
| PLE table | locked in RAM. This needs about 40 GB of free RAM at start; with less, the engine reads it from the SSD and short decode drops to ~100-120 tok/s |

## Files

- `configs/`: the daily config (`daily-v2-win.json`), the config as it was before test 1 (`daily-v2-win.before-pf32768.json`), the test configs and the Linux reference.
- `raw/runs/`: every answer (JSONL).
- `raw/engine/`: the speed and setup lines from each engine log.

The model and pack paths (`D:\qwen4-strata\...`) and the install folder (`E:\qwen4-win`) are this PC's own; change them to your own folders.

## Rerun

```powershell
. tools\env.ps1                     # keeps Strata's data folders inside the install folder
powershell -ExecutionPolicy Bypass -File tools\run_tests.ps1 -Names "daily-v2-win,test-pf16384"
```
