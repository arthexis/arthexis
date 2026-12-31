# Transfer of the pinned browser compiler

## Delivery contract

The four large immutable members in Intercaller c68889f4 are already
DEFLATE streams. On systems with positional reads, serve each directly
from the descriptor retained after ZIP SHA-256 verification, with a
10-byte RFC 1952 header and the member's CRC32 and original length in an
8-byte trailer. No unzip/recompress step, extracted files, additional
release, or per-request copy of a whole asset. The offset uses the local
header lengths, including ZIP64 extras. Reads stop at the compressed
size from the verified central directory, before any data descriptor.
No seek on the shared file position. This depends on the existing
operational contract that the mounted release is immutable.

Only GET and HEAD on the four names participate. Responses vary on
Accept-Encoding, preserve the MIME type and revision URL, and retain
the ordinary identity stream for clients without gzip and platforms
without pread when identity is permitted. If the client excludes every
available representation, both methods return 406 with Vary on
Accept-Encoding and no-store. UI adapters, licenses, source archives, runtime, execution,
permissions and compiler flags are unchanged. No new fetches or workers.

| Member | Identity bytes | gzip bytes | Offline Brotli q6 bytes |
| --- | ---: | ---: | ---: |
| ick.wasm | 672424 | 137623 | 117774 |
| clang.wasm | 42254560 | 14981088 | 12582607 |
| lld.wasm | 23001485 | 8627677 | 7310399 |
| sysroot.tar | 28620800 | 5671935 | 4746973 |
| Total | 94549269 | 29418323 | 24757753 |

The public endpoint under /intercal/c68889f4d4f508620cafb597a6993f586877e202/site/
returned HTTP 200 to four HEAD requests advertising br and gzip.
Content-Length matched the identity column. There was no Content-Encoding.
All four reported public, max-age=31536000, immutable and Vary Cookie.
One GET of ick.wasm returned the original 672424 bytes with a matching
SHA-256. No large public GETs. Intermediaries can affect these observations.
The candidate was only run locally. All four candidate streams inflated
byte-for-byte to the corresponding pinned member under parallel reads.

## Browser comparison

Linux Chromium 131.0.6778.0 on loopback. Hold the editor fixed at
7f191f75213153f1b8ad84c37a495bb25dd332ca (PR #959) on both sides,
adding just the two Python delivery files on the candidate. Serve both
with the same verified release and run that revision's harness:

```sh
DISK_PROFILE=1 REPEATS=3 python scripts/measure_intercal_start.py 8182 8183
REPEATS=1 python scripts/measure_intercal_start.py 8182 8183
```

Each sample opens a fresh profile, runs Romanos through the UI, checks
XIV, verifies three artifact hits, then reloads and repeats immediately.
Order alternates by repeat. No request interception. Only the four large
worker Resource Timing entries are included below. Chromium adds an
estimated 300 bytes per network response to transferSize. Zero means
browser cache reuse. Smaller requests and the HTML page are excluded.

| Phase | Profiles per arm | Identity transferSize | gzip transferSize | Identity click p50 ms | gzip click p50 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fresh disk, immediate | 6 | 94550469 | 29419523 | 1349 | 1205 |
| Fresh disk, 2500 ms pause | 6 | 94550469 | 29419523 | 795 | 785 |
| Disk reload | 12 | 70875960 | 0 | 1381 | 1092 |
| Private reload | 4 | 93877745 | 23609365 | 1436 | 1257 |

Desktop and emulated mobile equally represented. Timings include worker
startup, compilation and execution. CPU load varied and ranges overlap.
These measurements establish a byte reduction, not a public latency SLA.

## Storage and further work

The browser owns quotas, eviction and HTTP fallback. A different revision
has different URLs. Disk profiles could keep all four compressed responses
across the tested reload. Private profiles still refetched Clang and LLD.
No Cache Storage copy of 94.55 MB of decoded objects, persistent storage
permission, service worker or additional origin quota competition with
local notebooks. If repeat traffic still warrants an application cache,
first measure across browser restarts. Restrict any future opt-in cache
to one revision and the four named assets, verify decoded member digests
before reuse, check quota headroom, evict only owned old keys and fall
back to HTTP on denial, eviction or corruption.

Brotli was measured with libbrotlienc generic mode, quality 6, window 22.
It would save another 4660570 bytes, but requires trusted precomputation
and verification of a separate representation. Avoid dynamic compression
on first request. Investigate the sysroot's libc++.a and libc++abi.a
(6970382 and 1269966 raw bytes) only in a separately built, reproducible
C-specific profile after driver, headers, licensing and link conformance
checks. Raw sizes do not predict compressed savings. A direct Wasm backend
could bypass Clang, LLD and the sysroot for a fully supported profile.
It needs shared lowering and parity for arrays, control flow, abstention,
runtime errors and I/O before any switch. No such switch is made here.
