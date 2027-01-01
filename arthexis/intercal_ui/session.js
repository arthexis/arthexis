// SPDX-License-Identifier: GPL-2.0-or-later
const base = "/intercal/__REVISION__/";
export async function available() {
  try {
    const ok = typeof WebAssembly === "object" && typeof Worker === "function" &&
      (await fetch(base + "site/session.mjs", {method: "HEAD", signal: AbortSignal.timeout(10000)})).ok;
    if (ok && !navigator.connection?.saveData) {
      const schedule = () => requestAnimationFrame(()=>requestAnimationFrame(preload));
      if (document.hidden) document.addEventListener("visibilitychange",schedule,{once:true});
      else schedule();
    }
    return ok;
  } catch {
    return false;
  }
}

// One pinned engine per tab. Its only profile has fixed flags and a single
// exact-source module slot. Every request creates a new WASI and instance.
let engine, active, idle, resetNote, sequence = 0;
const worker = () => new Worker(base+"site/session.mjs",{type:"module"});

function preload() {
  if (document.hidden || active || engine) return;
  const status = document.getElementById("engine") || document.getElementById("state");
  const note = "Preparando Wasm…";
  const previous = status.textContent;
  resetNote = () => {
    if (status.textContent===note) status.textContent = previous;
    resetNote = undefined;
  };
  function finish(ok) {
    if (status.textContent===note) status.textContent = ok ? previous : "Wasm · reintentar al ejecutar";
    if (ok) {
      clearTimeout(idle);
      idle = setTimeout(discard,120000);
    } else discard();
  }
  try {
    const current = engine = worker();
    if (["Listo","● Wasm disponible"].includes(previous)) status.textContent = note;
    current.onmessage = ({data})=>{
      if (engine===current && !active) finish(data?.warm===true);
    };
    current.onerror = current.onmessageerror = () => {
      if (engine===current && !active) finish(false);
    };
    idle = setTimeout(()=>finish(false),60000);
    current.postMessage({mode:"prepare"});
  } catch { finish(false); }
}

function discard() {
  resetNote?.();
  clearTimeout(idle);
  engine?.terminate();
  engine = undefined;
}

addEventListener("pagehide", () => {
  active?.();
  discard();
});

export function execute(source, stdin, done) {
  active?.();
  resetNote?.();
  clearTimeout(idle);
  const id = ++sequence;
  const start = performance.now();
  let timer;
  function finish(state, output = "", result) {
    if (active !== stop) return;
    active = undefined;
    clearTimeout(timer);
    if (result?.status === "completed") {
      engine.onmessage = engine.onerror = engine.onmessageerror = null;
      idle = setTimeout(discard, 120000);
    } else discard();
    const total = performance.now() - start;
    const compile = result?.compile?.elapsed_ms - (result?.load_ms ?? 0);
    done(state, output, result && {
      total,
      load: result.run ? Math.max(0, total - compile - result.run.elapsed_ms) : undefined,
      compile,
      run: result.run?.elapsed_ms,
      hit: result.artifact_cache_hit
    });
  }
  const stop = () => finish("Detenido");
  active = stop;
  queueMicrotask(() => {
    if (active !== stop) return;
    const size = s => new TextEncoder().encode(s).length;
    if (!source.trim() || size(source) > 65536 || size(stdin) > 16384 ||
        source.includes("\0") || stdin.includes("\0")) {
      finish("Entrada inválida", "Escribe un programa. Límites de 64 KiB de código y 16 KiB de entrada, sin bytes nulos.");
      return;
    }
    const failed = () => finish("Motor no disponible", "Comprueba la conexión y la compatibilidad con WebAssembly.");
    try {
      timer = setTimeout(() => finish("Tiempo agotado · 60 s"), 60000);
      engine ??= worker();
      engine.onerror = engine.onmessageerror = failed;
      engine.onmessage = ({data}) => {
        if (active !== stop || data?.id !== id) return;
        const result = data.result;
        if (!result || result.status === "unavailable") return failed();
        const text = [result.compile?.stderr, result.run?.stdout, result.run?.stderr].filter(Boolean).join("\n");
        finish(({completed: "Completado", compile_failed: "Error de compilación",
          run_failed: "Error de ejecución"})[result.status] || "Error del motor", text, result);
      };
      engine.postMessage({id, mode: "run", profile: "plain", source, stdin});
    } catch { failed(); }
  });
  return stop;
}
