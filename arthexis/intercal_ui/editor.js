// SPDX-License-Identifier: GPL-2.0-or-later
import {punches} from "./cards.js";
import {mountDeck} from "./deck.js";
import {available, execute} from "./session.js";
import {examples, download} from "./runtime.js";
const get = id => document.getElementById(id);
const source = get("source"), stdin = get("stdin"), run = get("run"), stop = get("stop");
const output = get("output"), state = get("state"), retry = get("retry");
const metrics = get("metrics");
let cancel, ready = false;
const refresh = mountDeck(source);
function select(button) {
  if (button && source.r80) {
    if (!confirm("¿Reemplazar el mazo R80 sin traducción por este ejemplo?")) return;
    source.r80 = undefined;
  }
  metrics.textContent = "";
  for (const item of document.querySelectorAll("nav button"))
    item.setAttribute("aria-pressed", item === button);
  if (button) source.value = examples[button.textContent];
  refresh();
  output.textContent = "";
  if (ready) state.textContent = "Listo";
}
for (const button of document.querySelectorAll("nav button"))
  button.onclick = () => select(button);
select(document.querySelector("nav button"));
source.oninput = () => { cancel?.(); select(null); };
stdin.oninput = () => {
  cancel?.();
  metrics.textContent = "";
  if (ready) { output.textContent = ""; state.textContent = "Listo"; }
};
function busy(value) {
  for (const b of document.querySelectorAll("nav button")) b.disabled = value;
  run.disabled = source.readOnly = stdin.readOnly = value;
  stop.disabled = !value;
}
run.onclick = () => {
  if (source.r80) {
    state.textContent = "R80 · Sin traducción";
    output.textContent = source.r80.reason;
    return;
  }
  metrics.textContent = "";
  busy(true);
  state.textContent = "Compilando y ejecutando…";
  output.textContent = "";
  cancel = execute(source.value, stdin.value, (status, text, stats) => {
    cancel = undefined;
    if (stats) {
      const ms = value => Number.isFinite(value) ? value.toFixed(1) + " ms" : "—";
      const cache = stats.hit ? "reutilizada" : "sin reutilizar";
      metrics.textContent = [
        "Carga y coordinación " + ms(stats.load),
        "Compilación " + ms(stats.compile),
        "Ejecución " + ms(stats.run),
        "Caché " + cache,
        "Total " + ms(stats.total)
      ].join(" · ");
    }
    busy(false);
    state.textContent = status;
    output.textContent = text;
  });
};
stop.onclick = () => cancel?.();
source.onkeydown = e => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); run.click(); }
};
get("save").onclick = () => {
  if (!source.r80) return download("programa.i",source.value);
  state.textContent = "R80 · Sin traducción .i";
  output.textContent = source.r80.reason;
  download("programa.r80",punches(source.r80.rows));
};
async function check() {
  retry.hidden = true;
  ready = await available();
  state.textContent = ready ? "Listo" : "Motor no disponible";
  if (!ready) output.textContent = "Puedes editar y descargar tu código mientras el compilador no esté disponible.";
  else output.textContent = "";
  retry.hidden = ready;
  run.disabled = !ready;
}
retry.onclick = check;
check();
