// SPDX-License-Identifier: GPL-2.0-or-later
// Source adapter for the verified BrowserCC entry point, served beside it.
import createClang from "./clang.js";
import createLLD from "./lld.js";

async function resource(name) {
  const response = await fetch(new URL(name, import.meta.url));
  if (!response.ok) throw new Error("Missing toolchain asset: " + name);
  return response;
}

async function loadModule(name) {
  const response = await resource(name);
  const module = await (WebAssembly.compileStreaming
    ? WebAssembly.compileStreaming(response)
    : WebAssembly.compile(await response.arrayBuffer()));
  performance.mark(name+"-compiled");
  return module;
}

let assets;
export async function prepare() {
  if (!assets) {
    const [clang, lld, sysroot] = await Promise.all([
      loadModule("clang.wasm"), loadModule("lld.wasm"),
      resource("sysroot.tar").then(r => r.arrayBuffer())
    ]);
    assets = {clang, lld, sysroot};
  }
}

// Share code, never Emscripten instances, mutable memory or filesystems.
function factory(create, name) {
  return options => create({...options, instantiateWasm(imports, receive) {
    const module = assets[name];
    const instance = new WebAssembly.Instance(module, imports);
    receive(instance, module);
    return instance.exports;
  }});
}
const Clang = factory(createClang, "clang");
const LLD = factory(createLLD, "lld");

// The pinned driver's -### plan depends on the fixed filename, target,
// flags and dummy sysroot. Never reuse driver state or generated objects.
let plan;
async function invocationFor(fileName, source, flags) {
  const key = JSON.stringify([fileName, flags]);
  if (plan?.key !== key) {
    plan = {key, value: await getCompilerInvocation(fileName, source, flags)};
  }
  return structuredClone(plan.value);
}
