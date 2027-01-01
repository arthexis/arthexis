# Browser compiler startup

## Scope

The editor and Uranus share one pinned plain WASI backend. After a successful
HEAD probe, two animation frames leave a paint opportunity before a visible
page starts its worker. Hidden pages wait for visibility. Data Saver skips
speculative preparation. A click can start the worker first. Both paths use
one worker-local promise to fetch the runtime, sysroot and compile the
emitter, Clang and LLD modules. The preparation message contains only a mode.
There is no dummy program. Every request still creates fresh mutable
instances and a new WASI context. The exact program cache holds one artifact.
Page exit, failures, stop, timeout and idle expiry discard the worker.
Failure during background preparation leaves the run button available.

The server checks the ZIP SHA-256 before retaining the archive descriptor.
This is server work on first access to the pair. There is no client ZIP
download or additional hash pass. Browser validation and compilation can
overlap the Wasm streams. The adapter measures their completion together.
The immutable asset URLs carry the Intercaller revision. JavaScript
adapters are served with no-cache. The pinned ZIP and flags are unchanged.

## Reproduction

Serve base 2cd9fd916c3dbef7a21c7d86a6fe767445a145a6 and the candidate
on 127.0.0.1 ports 8177 and 8178 with the same verified Intercaller
c68889f4 pair. Run the following with Playwright and CHROMIUM configured.

```sh
python scripts/measure_intercal_start.py 8177 8178 > samples.jsonl
REPEATS=1 DISK_PROFILE=1 python scripts/measure_intercal_start.py 8178 > disk.jsonl
INTERCAL_PORT=8178 python scripts/check_intercal_preload.py
```

Chromium 131.0.6778.0, headless Linux, 1366 × 900 desktop or 390 × 900
mobile viewport with touch emulation. No CPU or network throttle. Loopback
Django, no traffic to production. A fresh browser per cold sample, three
samples per configuration, alternating server order. After navigation the
script waits for readiness, selects Romanos and clicks immediately or after
2.5 seconds. Each trial verifies XIV, runs three exact-source repetitions,
reloads the same page and repeats without intentional delay. Worker messages
record only timing and hit flags. Resource timing is collected without
routing or disabling the HTTP cache.

## Observations

All times in ms. Click columns give median [minimum, maximum]. Navigation
includes the intentional pause, UI readiness and program selection.

| View | Pause | Base click | Prepared click | Base navigation median | Prepared navigation median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desktop | 0 | 1535 [1282,2120] | 1405 [1229,1583] | 1781 | 1621 |
| Desktop | 2500 | 1471 [1391,1693] | 674 [650,734] | 4270 | 3482 |
| Mobile | 0 | 1404 [1307,1435] | 1346 [1202,1483] | 1652 | 1580 |
| Mobile | 2500 | 1323 [1277,1364] | 725 [694,924] | 4115 | 3524 |

The immediate-click ranges overlap. With a pause, the prepared samples
spent zero measured time waiting on the preparation promise at click.
First compilation after that pause took a median 667 ms desktop and
720 ms mobile, including fresh instances, C emission, compilation and
linking. Execution including the final WASI instance took 1.8 and 2.0 ms.
The old load timer started after C emission, so compare end-to-end timings
across versions. The new timer also includes emitter preparation. Median
first contentful paint across cold samples was 119 ms base and 109 ms
candidate. The 36 candidate warm worker round trips had median 0.7 ms
[0.4, 2.7] against 0.9 ms [0.4, 2.5] on the base.

Across 12 candidate cold trials, the worker reached preparation at median
70 ms from its time origin. Runtime files took 52 ms, and the full parallel
preparation took 459 ms [417,636]. Resource timings overlap.

| Asset | Body bytes | Median request to response end |
| --- | ---: | ---: |
| clang.wasm | 42,254,560 | 441 |
| lld.wasm | 23,001,485 | 284 |
| sysroot.tar | 28,620,800 | 259 |
| ick.wasm | 672,424 | 60 |

The worker resource entries reported 94,702,182 transfer bytes cold.
Despite public, max-age=31536000, immutable responses, ordinary ephemeral
contexts refetched the three largest bodies on reload (93,877,745 transfer
bytes, median 1322 ms from click). Four additional temporary disk profiles
reused LLD and the emitter but refetched Clang and sysroot (70,875,960
transfer bytes, median 1249 ms). Cache residency depends on the browser.
No persistent application cache was added.

The reported public Romanos run of about 14.9 seconds remains a separate
observation. Loopback cannot estimate a public speedup. Opening an editor
now incurs the cold transfer even without a click unless speculation is
skipped. Further work should measure compression and transfer sizes on the
actual delivery path before adding another storage layer.
