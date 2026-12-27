// SPDX-License-Identifier: GPL-2.0-or-later
import {available, examples, execute, download} from "./runtime.js";
const get = id => document.getElementById(id);
const source = get("source"), stdin = get("stdin"), run = get("run"), stop = get("stop");
const output = get("output"), state = get("state"), retry = get("retry");
let cancel, ready = false;
function select(button) {
  for (const item of document.querySelectorAll("nav button"))
    item.setAttribute("aria-pressed", item === button);
  if (button) source.value = examples[button.textContent];
  output.textContent = "";
  if (ready) state.textContent = "Listo";
}
for (const button of document.querySelectorAll("nav button"))
  button.onclick = () => select(button);
select(document.querySelector("nav button"));
source.oninput = () => select(null);
stdin.oninput = () => { if (ready) { output.textContent = ""; state.textContent = "Listo"; } };
function busy(value) {
  for (const b of document.querySelectorAll("nav button")) b.disabled = value;
  run.disabled = source.readOnly = stdin.readOnly = value;
  stop.disabled = !value;
}
run.onclick = () => {
  busy(true);
  state.textContent = "Compilando y ejecutando…";
  output.textContent = "";
  cancel = execute(source.value, stdin.value, (status, text) => {
    busy(false);
    state.textContent = status;
    output.textContent = text;
  });
};
stop.onclick = () => cancel?.();
source.onkeydown = e => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); run.click(); }
};
get("save").onclick = () => download("programa.i", source.value);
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
