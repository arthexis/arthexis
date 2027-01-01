// SPDX-License-Identifier: GPL-2.0-or-later
// Embedded in the pinned worker adapter. No source, instance or WASI here.
let preparation;
function prepareCompiler() {
  if (!preparation) {
    performance.mark("compiler-load");
    runtime = loadRuntime();
    preparation = Promise.all([
      runtime.then(()=>performance.mark("runtime-ready")),
      prepare().then(()=>performance.mark("toolchain-ready")),
      loadModuleFromURL(new URL("./ick.wasm",import.meta.url))
    ]).then(([, , emitter])=>{
      performance.mark("compiler-ready");
      return emitter;
    });
  }
  return preparation;
}

async function loadModuleFromURL(url) {
  const response = await fetch(url);
  if (!response.ok) throw Error("Missing emitter");
  return WebAssembly.compileStreaming ? WebAssembly.compileStreaming(response)
    : WebAssembly.compile(await response.arrayBuffer());
}

async function warm() {
  try {
    await prepareCompiler();
    self.postMessage({warm:true});
  } catch {
    self.postMessage({warm:false});
  }
}
