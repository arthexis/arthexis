// SPDX-License-Identifier: GPL-2.0-or-later
// INTERCAL-72 introduction © 1973 Donald R. Woods and James M. Lyon.
// Translation, abridgment and new exercises by Arthexis, 2026-12-27.
import {available, download, examples, execute} from "/intercal/ui/runtime.js";

const get = id => document.getElementById(id);
const cells = new Map();
let running = null, ready = false, sequence = 0, serial = 0;

function element(parent, tag, text = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}

// A small Markdown subset. HTML and links remain inert text.
function render(parent, text) {
  parent.replaceChildren();
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    const heading = line.match(/^(#{1,2}) /);
    const block = element(parent, heading ? (heading[1] === "#" ? "h2" : "h3") : "p");
    const parts = line.slice(heading?.[0].length || 0).split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
    parts.forEach((part, i) => {
      if (i % 2 === 0) block.append(part);
      else if (part.startsWith("`")) element(block, "code", part.slice(1, -1));
      else element(block, "strong", part.slice(2, -2));
    });
  }
}

function refresh() {
  for (const cell of cells.values()) {
    if (cell.run) cell.run.disabled = !ready || !!running;
  }
}

function program(cell, panel, bar, number) {
  const editor = cell.editor;
  const run = cell.run = element(bar, "button", "▶ Ejecutar");
  run.className = "run";
  const stop = element(bar, "button", "Detener");
  stop.disabled = true;
  const save = element(bar, "button", "↓ .i");
  save.setAttribute("aria-label", "Descargar programa " + number);
  save.onclick = () => download("uranus-" + number + ".i", editor.value);
  const details = element(panel, "details");
  element(details, "summary", "Entrada estándar");
  const input = cell.input = element(details, "textarea");
  input.rows = 2;
  input.setAttribute("aria-label", "Entrada " + number);
  const output = cell.output = element(panel, "pre");
  output.tabIndex = 0;
  const status = cell.status = element(bar, "span", "Sin ejecutar");
  status.setAttribute("role", "status");
  input.oninput = editor.oninput = () => {
    output.textContent = "";
    cell.count = null;
    status.textContent = "Sin ejecutar";
  };
  run.onclick = () => {
    running = cell;
    refresh();
    editor.readOnly = input.readOnly = true;
    stop.disabled = false;
    output.textContent = "";
    cell.count = ++sequence;
    status.textContent = "Compilando y ejecutando…";
    stop.onclick = execute(editor.value, input.value, (state, text) => {
      output.textContent = text;
      status.textContent = "[" + cell.count + "] " + state;
      running = null;
      stop.disabled = true;
      editor.readOnly = input.readOnly = false;
      refresh();
    });
  };
  editor.onkeydown = event => {
    if (event.key === "Enter" && event.shiftKey) {
      event.preventDefault();
      run.click();
    }
  };
}

function add(type, value = "", editing = false) {
  const code = type === "code", number = ++serial;
  const panel = element(get("cells"), "section");
  panel.className = code ? "program" : "note";
  const bar = element(panel, "div");
  bar.className = "tools";
  const title = element(bar, "b", (code ? "INTERCAL" : "Markdown") + " · " + number);
  title.id = "title-" + number;
  panel.setAttribute("aria-labelledby", title.id);
  const editor = element(panel, "textarea");
  editor.setAttribute("aria-label", title.textContent);
  editor.spellcheck = false;
  editor.autocapitalize = "off";
  editor.rows = Math.min(12, Math.max(4, value.trim().split("\n").length));
  editor.value = value;
  const cell = {editor, type, count: null};
  cells.set(panel, cell);
  if (code) {
    program(cell, panel, bar, number);
  } else {
    const article = element(panel, "article");
    const toggle = element(bar, "button");
    function display(edit) {
      editor.hidden = !edit;
      article.hidden = edit;
      toggle.textContent = edit ? "Vista previa" : "Editar";
      if (edit) editor.focus();
      else render(article, editor.value);
    }
    toggle.onclick = () => display(editor.hidden);
    display(editing);
  }
  const remove = element(bar, "button", "×");
  remove.setAttribute("aria-label", "Eliminar celda " + number);
  remove.onclick = () => {
    if (running !== cell && (!editor.value || confirm("¿Eliminar esta celda?"))) {
      cells.delete(panel);
      panel.remove();
    }
  };
  if (editing) editor.focus();
  refresh();
}

get("note").onclick = () => add("markdown", "", true);
get("code").onclick = () => add("code", "", true);
get("export").onclick = () => {
  const metadata = {
    language_info: {name: "INTERCAL"},
    credit: "INTERCAL-72 © 1973 Donald R. Woods and James M. Lyon. Adaptación Arthexis 2026-12-27. GPL-2.0-or-later. Sin garantía.",
    reference: "https://github.com/arthexis/c-intercal/blob/7b133f0c1918ff55163b91d327ccfc0d2398e60d/doc/intercal.mm"
  };
  const book = {nbformat: 4, nbformat_minor: 4, metadata, cells: []};
  for (const cell of cells.values()) {
    const item = {cell_type: cell.type, metadata: {}, source: cell.editor.value};
    if (cell.run) {
      item.execution_count = running === cell ? null : cell.count;
      item.outputs = cell.output.textContent ? [{
        output_type: "stream", name: cell.status.textContent.includes("Error") ? "stderr" : "stdout",
        text: cell.output.textContent
      }] : [];
      item.metadata.uranus = {stdin: cell.input.value, state: cell.status.textContent};
    }
    book.cells.push(item);
  }
  download("uranus.ipynb", JSON.stringify(book, null, 2));
};

add("markdown", `# Introducción
Los nombres que estás a punto de ignorar son verdaderos. La historia, en cambio, ha cambiado bastante. Cualquier parecido de este lenguaje de programación con otros lenguajes, vivos o muertos, es pura coincidencia.
## Origen y propósito
Donald R. Woods y James M. Lyon diseñaron INTERCAL la mañana del 26 de mayo de 1972 en la Universidad de Princeton. A qué hora de la mañana, exactamente, se irá haciendo evidente a lo largo del manual.
**Primer experimento.** Cambia el 14 por el año de tu elección. Pídele el resultado con PLEASE. Los romanos se encargarán de la tipografía.`);
add("code", examples.Romanos);
add("markdown", `## Una ambición
El lenguaje nació con la ambición de no tener nada en común con ningún otro lenguaje importante. Por «importante» se entendía cualquiera que los autores conocieran.
**Saludos.** Para decir hola basta con invertir los bits de cada carácter y calcular diferencias módulo 256. Una vez hecho esto, saludar resulta casi inmediato.`);
add("code", examples.Hola);
add("markdown", `## Siglas
El nombre completo del compilador es «Compiler Language With No Pronounceable Acronym», que por razones obvias se abrevia INTERCAL.
**Criba hasta doce.** En lugar de borrar los múltiplos de dos y tres, les pedimos que se abstengan. Retira la abstención de (9) y observa qué intruso llega a la salida.`);
add("code", examples.Criba);
add("markdown", `## Agradecimientos
Los autores están profundamente agradecidos a Eric M. Van y Daniel J. Warmenhoven, sin cuya involuntaria ayuda este manual también habría sido posible.`);

available().then(ok => {
  ready = ok;
  get("engine").textContent = ok ? "● Wasm disponible" : "Motor no disponible · edición local";
  refresh();
});
