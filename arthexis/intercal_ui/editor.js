// SPDX-License-Identifier: GPL-2.0-or-later
import {punches} from "./cards.js";
import {mountDeck} from "./deck.js";
import {available, execute} from "./session.js";
import {changes,choose,create,erase,find,programs,rename,save,selected} from "./programs.js";
import {download} from "./runtime.js";
const get = id => document.getElementById(id);
const source = get("source"), stdin = get("stdin"), run = get("run"), stop = get("stop");
const output = get("output"), state = get("state"), retry = get("retry");
const metrics = get("metrics");
let cancel, ready = false;
const refresh = mountDeck(source);
let active = selected();
const add = get("newProgram");
get("erase").onclick = erase;
function buttons() {
  document.querySelectorAll("nav [data-file]").forEach(node=>node.remove());
  for (const file of programs()) {
    const button = document.createElement("button");
    button.dataset.file = file.id;
    button.textContent = file.name;
    button.disabled = source.readOnly;
    button.setAttribute("aria-pressed",file.id===active?.id);
    button.onclick = () => {
      if (file.id===active?.id) return;
      choose(file.id);
      load(find(file.id));
      document.querySelector("nav [aria-pressed=true]").focus({preventScroll:true});
    };
    add.before(button);
  }
  get("filename").textContent = active?.name || "Sin programas";
  get("rename").disabled = get("save").disabled = !active;
  run.disabled = !ready || !active || source.readOnly;
}
function changed() {
  cancel?.();
  metrics.textContent = "";
  refresh();
  output.textContent = "";
  if (ready) state.textContent = "Listo";
}
function load(file) {
  active = file;
  source.value = file?.text ?? "";
  source.r80 = file?.raw;
  source.disabled = !active;
  source.dispatchEvent(new Event("programchange"));
  buttons();
  changed();
}
changes.addEventListener("change",()=>{
  const file = find(active?.id) || selected();
  if (!file || !active || file.id!==active.id) { load(file); return; }
  if (file.text!==active.text || JSON.stringify(file.raw)!==JSON.stringify(active.raw)) load(file);
  else { active = file; buttons(); }
});
add.onclick = () => {
  try { load(create()); }
  catch (error) { state.textContent = error.message; return; }
  (source.hidden ? document.querySelector(".punch") : source)?.focus();
};
const naming = get("naming"), input = naming.querySelector("input");
get("rename").onclick = () => {
  naming.querySelector("p").textContent = "";
  input.value = active.name;
  naming.showModal();
  input.select();
};
naming.querySelector('[type="button"]').onclick = () => naming.close();
naming.querySelector("form").onsubmit = event => {
  event.preventDefault();
  try {
    rename(active.id,input.value);
    active = find(active.id);
    buttons();
    naming.close();
  } catch (error) { naming.querySelector("p").textContent = error.message; }
};
load(active);
source.oninput = () => {
  save(active.id,source.value,source.r80);
  active = find(active.id);
  changed();
};
stdin.oninput = () => {
  cancel?.();
  metrics.textContent = "";
  if (ready) { output.textContent = ""; state.textContent = "Listo"; }
};
function busy(value) {
  for (const b of document.querySelectorAll("nav button")) b.disabled = value;
  run.disabled = source.readOnly = stdin.readOnly = value;
  for (const field of document.querySelectorAll(".reading textarea")) field.disabled = value;
  stop.disabled = !value;
}
run.onclick = () => {
  if (!active) return;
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
  if (!source.r80) return download(active.name,source.value);
  state.textContent = "R80 · Sin traducción .i";
  output.textContent = source.r80.reason;
  download(active.name.slice(0,-2)+".r80",punches(source.r80.rows,source.r80.version));
};
async function check() {
  retry.hidden = true;
  ready = await available();
  state.textContent = ready ? "Listo" : "Motor no disponible";
  if (!ready) output.textContent = "Puedes editar y descargar tu código mientras el compilador no esté disponible.";
  else output.textContent = "";
  retry.hidden = ready;
  run.disabled = !ready || !active;
}
retry.onclick = check;
check();
