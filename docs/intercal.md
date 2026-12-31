# INTERCAL in the browser

The anonymous GET/HEAD route /intercal needs no compiler service. Source,
standard input and outputs live in the tab. The editor keeps one private worker per tab.
Stop, the 60 second watchdog, errors, pagehide and two idle minutes discard it.
Every run instantiates the program with fresh WASI, input and output. Source, input and individual output streams are bounded at
64, 16 and 64 KiB. The 256 MiB linear memory ceiling applies to the linked
program. The browser and the LLVM compiler need additional memory. Use a
desktop for low-memory devices. Programs using chance are not deterministic.

## Release gate

In public mode both tools, UI files and engine routes return 404 until
the pinned pair is mounted and verified. Local development still supports
editing and downloads without an engine. Verify the public release and
test a real program in each tool before announcing availability.
When released, obtain the versioned ZIP, **not** GitHub's source snapshot.

```sh
rev=c68889f4d4f508620cafb597a6993f586877e202
zip="intercaller-$rev.zip"
curl --fail --location --proto '=https' --proto-redir '=https' --output "$zip" "https://github.com/arthexis/intercaller/releases/download/wasm-$rev/$zip"
echo "f4d446ff88c3ebffcd30a072f71109d1bb71b8db87b54b3f0987b8f551422d74  $zip" | sha256sum -c -
export ARTHEXIS_INTERCAL_ZIP="$PWD/$zip"
```

Mount read-only outside web roots. Never overwrite in place. Restart with
a new versioned path when updating the pin. Each process hashes the same
open descriptor it reads. No extraction, network fallback or private URL.
Keep the paired source archive, SBOM, license texts and notices available
for as long as any binary is distributed. Preserve exact URLs in proxies
including /intercal/REVISION/site/runtime and .mjs and .wasm MIME types.
Do not log request bodies. Do not add third-party scripts to these routes.

The unmodified worker remains in the pair. The sibling engine.mjs serves
the GPL source adapter directly. It selects traditional I/O and defines
HAVE_STDARG_H for the variadic ick_resize and ick_aref prototypes in the
shipped runtime. Otherwise the Wasm linker traps on array output. Neither
the compiler nor the matching archive is rewritten. Use the original
worker with the original manifest when following wasm/RECOVERY.md.

## Editor sessions

The separate session.mjs and vendor/browsercc/toolchain.mjs adapters are
served as inspectable JS with revalidation. The verified ZIP, legacy
engine.mjs and immutable member URLs remain unchanged. Uranus uses the
same session adapter in its own tab.
Adapters check pinned source anchors and fail closed on contract drift.

Each worker fixes the release, adapter code, plain profile, target, ABI
and flags for its lifetime. Within that namespace the stock single-slot
cache compares the entire source string. Changing A to B evicts A. Input
belongs to each run and the cache never retains output. A single driver
plan is keyed by filename and flags for the fixed dummy sysroot. Both
Clang instances use one compiled module, each with its own Emscripten
memory and filesystem. The linker also gets a fresh instance. The worker
holds only the current program, the tool modules, a sysroot and runtime
files between requests. This bounds retained entries, not browser RSS.

Load and coordination covers worker startup, parallel runtime and tool
preparation, message transit and scheduling. Compilation includes ick
startup, C generation, BrowserCC, linking and final module compilation.
Execution includes WASI setup and module instantiation. Total ends at
the result callback before paint. An unsupported timing is shown as a dash.

Keep JS adapters revalidated and versioned ZIP assets immutable. On the
verified pair, offline gzip level 6 reduces the combined clang.wasm,
lld.wasm and sysroot.tar from 93,876,845 to 29,280,700 bytes. This is a
size estimate only. Before enabling compression at the serving layer,
verify Content-Encoding, Vary: Accept-Encoding, representation lengths,
Wasm MIME type and decoded hashes. Do not recompress per request in Django.

## Local acceptance

With the pinned path exported, run python manage.py runserver 127.0.0.1:8000.
With Playwright and Chromium available, run python scripts/check_intercal.py
in another terminal. Set CHROMIUM to select a browser executable and
INTERCAL_PORT to override port 8000. The check blocks non-loopback requests.
A loopback server is required for modules. No public network is needed.

### Editor editions

Both /intercal and /intercal-67 open INTERCAL in 1972 (classic terminal).
Select 1967 to add the source-backed R80-F55/2 card view. Click, tap or press Space to toggle a bit. Right-click, hold on touch,
or use Shift+F10 or the Menu key for a whole field. Only values that preserve
the current row layout are offered. Edit the original text in 1972 for
changes of arity, probability presence or continuation structure. A source
that cannot be represented remains visible in full in 1967.
Unsupported lines remain executable through the ordinary compiler with its
original diagnostics. Printing uses the local browser. Both editions share
the same text, input, output and compiler.

2027 navigates to the existing /uranus notebook. The same selector returns
to /intercal (1972) or /intercal?edition=1967. When leaving the editor via the selector, the source is kept in tab-local
session storage and consumed on the next editor load. It is never passed in
the URL or imported into the notebook. Save notebook edits before leaving.
Standard input, output and runtime state are not transferred.
98472 is disabled pending a future design for agents with GitHub references
and line-by-line explanations.
