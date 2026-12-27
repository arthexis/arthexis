// SPDX-License-Identifier: GPL-2.0-or-later
const base = "/intercal/__REVISION__/";
export const examples = {
  Hola: `DO ,1 <- #6
DO ,1 SUB #1 <- #238
PLEASE DO ,1 SUB #2 <- #28
DO ,1 SUB #3 <- #192
DO ,1 SUB #4 <- #176
PLEASE DO ,1 SUB #5 <- #2
DO ,1 SUB #6 <- #52
PLEASE READ OUT ,1
DO GIVE UP
`,
  Romanos: `DO .1 <- #14
PLEASE READ OUT .1
DO GIVE UP
`,
  Criba: `DO ABSTAIN FROM (4)
DO ABSTAIN FROM (6)
PLEASE ABSTAIN FROM (8)
DO ABSTAIN FROM (10)
DO ABSTAIN FROM (12)
PLEASE ABSTAIN FROM (9)
(2) DO READ OUT #2
(3) DO READ OUT #3
(4) PLEASE READ OUT #4
(5) DO READ OUT #5
(6) DO READ OUT #6
(7) PLEASE READ OUT #7
(8) DO READ OUT #8
(9) DO READ OUT #9
(10) PLEASE READ OUT #10
(11) DO READ OUT #11
(12) DO READ OUT #12
PLEASE GIVE UP
`
};

export function download(name, text) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], {type: "text/plain;charset=utf-8"}));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export async function available() {
  try {
    return typeof WebAssembly === "object" && typeof Worker === "function" &&
      (await fetch(base + "site/engine.mjs", {method: "HEAD", signal: AbortSignal.timeout(10000)})).ok;
  } catch {
    return false;
  }
}

// One fresh worker per invocation. Cancel and release compiler memory even on errors.
export function execute(source, stdin, done) {
  let worker, timer, ended = false;
  function finish(state, output = "") {
    if (ended) return;
    ended = true;
    clearTimeout(timer);
    worker?.terminate();
    done(state, output);
  }
  const stop = () => finish("Detenido");
  queueMicrotask(() => {
    if (ended) return;
    const size = s => new TextEncoder().encode(s).length;
    if (!source.trim() || size(source) > 65536 || size(stdin) > 16384 ||
        source.includes("\0") || stdin.includes("\0")) {
      finish("Entrada inválida", "Escribe un programa. Límites de 64 KiB de código y 16 KiB de entrada, sin bytes nulos.");
      return;
    }
    const failed = () => finish("Motor no disponible", "Comprueba la conexión y la compatibilidad con WebAssembly.");
    try {
      timer = setTimeout(() => finish("Tiempo agotado · 60 s"), 60000);
      worker = new Worker(base + "site/engine.mjs", {type: "module"});
      worker.onerror = worker.onmessageerror = failed;
      worker.onmessage = ({data: {result}}) => {
        const text = [result.compile?.stderr, result.run?.stdout, result.run?.stderr].filter(Boolean).join("\n");
        finish(({completed: "Completado", compile_failed: "Error de compilación",
          run_failed: "Error de ejecución"})[result.status] || "Error del motor", text);
      };
      worker.postMessage({id: 1, mode: "run", profile: "plain", source, stdin});
    } catch { failed(); }
  });
  return stop;
}
