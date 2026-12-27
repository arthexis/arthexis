# INTERCAL in the browser

The anonymous GET/HEAD route /intercal needs no compiler service. Source,
standard input and outputs live in the tab. Each run starts a new module
worker with no inherited program state. Stop and the 60 second watchdog
terminate it. Source, input and individual output streams are bounded at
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

## Local acceptance

With the pinned path exported, run python manage.py runserver 127.0.0.1:8000.
With Playwright and Chromium available, run python scripts/check_intercal.py
in another terminal. Set CHROMIUM to select a browser executable and
INTERCAL_PORT to override port 8000. The check blocks non-loopback requests.
A loopback server is required for modules. No public network is needed.
