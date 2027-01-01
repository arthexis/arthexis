// SPDX-License-Identifier: GPL-2.0-or-later
// INTERCAL-72 introduction © 1973 Donald R. Woods and James M. Lyon.
// Translation, abridgment and new exercises by Arthexis, 2026-12-27.
import {available, execute} from "/intercal/ui/session.js";
import {programs,changes,choose,create,erase,find,rename,verify,save as saveProgram,saveBook,replaceBook,workspace} from "/intercal/ui/programs.js";
import {download} from "/intercal/ui/runtime.js";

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

const ordered = () => Array.from(get("cells").children, panel => cells.get(panel));
let batch = null;
const message = text => get("message").textContent = text;
let snapshot = null, initialized = false;
const known = new Set();
function dirty() {
  if (!batch) get("progress").textContent = "";
  if (!initialized) return;
  const items = ordered().map(c=>c.file ? {file:c.file} : {type:c.type,value:c.editor.value});
  const next = JSON.stringify({version:1,items,known:[...known]});
  if (snapshot===next) return;
  if (saveBook(snapshot,next)) snapshot=next;
}

// Keep only one detached cell. No serialization, worker restart or storage.
let deleted = null;
const undo = get("undo");
undo.onclick = () => {
  if (!deleted || running || cells.size >= 128) return;
  const {panel, cell, index} = deleted;
  deleted = null;
  const list = get("cells");
  list.insertBefore(panel, list.children[index] || null);
  cells.set(panel, cell);
  refresh();
  cell.focus();
  dirty();
  message("Celda recuperada");
};

function refresh() {
  undo.hidden = !deleted;
  undo.disabled = !!running || cells.size >= 128;
  undo.textContent = cells.size >= 128 ? "Deshacer eliminación (límite de 128)" : "Deshacer eliminación";
  const order = ordered();
  get("all").disabled = !ready || !!running || !order.some(c => c.run) || order.some(c=>c.raw);
  get("halt").disabled = !batch;
  for (const id of ["note", "code", "open", "erase"]) get(id).disabled = !!running;
  if (cells.size >= 128) get("code").disabled = get("note").disabled = true;
  order.forEach((cell, index) => {
    cell.up.disabled = !!running || !index;
    cell.down.disabled = !!running || index === order.length - 1;
    cell.remove.disabled = !!running;
    if (cell.run) {
      cell.input.readOnly = !!batch || running===cell;
      cell.editor.readOnly = cell.input.readOnly || cell.raw;
      cell.save.disabled = cell.raw;
    }
  });
  for (const cell of ordered()) {
    if (cell.run) cell.run.disabled = !ready || !!running || cell.raw;
  }
}

function program(cell, panel, bar, number) {
  const editor = cell.editor;
  const naming = element(bar,"button","Renombrar");
  naming.onclick = () => {
    const name = prompt("Nombre de programa",find(cell.file).name);
    if (name===null) return;
    try {
      rename(cell.file,name);
      choose(cell.file);
      synchronize(cell);
      message("");
    } catch (error) { message(error.message); }
  };
  const run = cell.run = element(bar, "button", "▶ Ejecutar");
  run.className = "run";
  const stop = cell.stop = element(bar, "button", "Detener");
  stop.disabled = true;
  const save = cell.save = element(bar, "button", "↓ .i");
  save.setAttribute("aria-label", "Descargar programa " + number);
  save.onclick = () => download(find(cell.file)?.name || "uranus-" + number + ".i", editor.value);
  const details = element(panel, "details");
  element(details, "summary", "Entrada estándar");
  const input = cell.input = element(details, "textarea");
  input.rows = 2;
  input.setAttribute("aria-label", "Entrada " + number);
  const output = cell.output = element(panel, "pre");
  output.tabIndex = 0;
  const status = cell.status = element(bar, "span", "Sin ejecutar");
  status.setAttribute("role", "status");
  const timing = cell.timing = element(panel, "small");
  input.oninput = editor.oninput = event => {
    if (cell.raw) return;
    if (cell.file && event.target===editor) {
      choose(cell.file);
      saveProgram(cell.file,editor.value);
    }
    if (running === cell) stop.click();
    const stale = Boolean(output.textContent || cell.count);
    timing.textContent = "";
    output.textContent = "";
    cell.count = null;
    status.textContent = stale ? "Resultado desactualizado" : "Sin ejecutar";
  };
  run.onclick = () => {
    if (!batch) get("progress").textContent = "";
    timing.textContent = "";
    running = cell;
    refresh();
    editor.readOnly = input.readOnly = true;
    stop.disabled = false;
    output.textContent = "";
    cell.count = ++sequence;
    status.textContent = "Compilando y ejecutando…";
    const source = editor.value, stdin = input.value;
    stop.onclick = execute(source, stdin, (state, text, stats) => {
      stop.onclick = null;
      if (editor.value !== source || input.value !== stdin) {
        state = "Sin ejecutar";
        text = "";
        cell.count = null;
      } else if (stats && state === "Completado") {
        timing.textContent = stats.total.toFixed(1) + " ms · " +
          (stats.hit ? "Caché reutilizada" : "Sin reutilizar");
      }
      output.textContent = text;
      status.textContent = cell.count === null ? state : "[" + cell.count + "] " + state;
      running = null;
      stop.disabled = true;
      editor.readOnly = input.readOnly = false;
      if (batch) {
        if (state === "Completado") batch.done++;
        if (state === "Completado" && batch.done < batch.queue.length) {
          next();
          return;
        }
        get("progress").textContent = batch.done + " de " + batch.queue.length +
          (state === "Completado" ? " completadas" : " completadas · " + state);
        batch = null;
      }
      refresh();
    });
  };
  editor.onkeydown = event => {
    if (event.key === "Enter" && (event.shiftKey || event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      if (run.disabled) return;
      run.click();
      if (event.shiftKey) {
        const order = ordered();
        order[order.indexOf(cell) + 1]?.focus();
      }
    }
  };
}

function add(type, value = "", editing = false, file = null) {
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
  const cell = {editor, title, type, file, raw:false, count: null};
  cells.set(panel, cell);
  if (code) {
    program(cell, panel, bar, number);
    if (file) {
      known.add(file);
      synchronize(cell);
    }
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
  cell.focus = () => (editor.hidden ? bar.querySelector("button") : editor).focus();
  for (const [key, label, icon] of [["up", "Subir", "↑"], ["down", "Bajar", "↓"]]) {
    const button = cell[key] = element(bar, "button", icon);
    button.setAttribute("aria-label", label + " celda " + number);
    button.onclick = () => {
      if (key === "up") panel.previousElementSibling.before(panel);
      else panel.nextElementSibling.after(panel);
      refresh();
      cell.focus();
      dirty();
    };
  }
  const remove = cell.remove = element(bar, "button", "×");
  remove.setAttribute("aria-label", "Eliminar celda " + number);
  remove.onclick = () => {
    if (running !== cell && (!editor.value || confirm("¿Eliminar esta celda?"))) {
      const neighbor = cells.get(panel.nextElementSibling || panel.previousElementSibling);
      deleted = {panel, cell, index: ordered().indexOf(cell)};
      cells.delete(panel);
      panel.remove();
      refresh();
      if (neighbor) neighbor.focus();
      else get("note").focus();
      dirty();
      message("Celda eliminada · puedes deshacer la última eliminación en esta página");
    }
  };
  if (editing) { editor.focus(); dirty(); }
  refresh();
}

function next() {
  get("progress").textContent = "Ejecutando " + (batch.done + 1) + " de " + batch.queue.length;
  batch.queue[batch.done].run.onclick();
}

get("all").onclick = () => {
  const queue = ordered().filter(c => c.run);
  for (const c of queue) {
    c.timing.textContent = "";
    c.output.textContent = "";
    c.count = null;
    c.status.textContent = "Sin ejecutar";
  }
  batch = {queue, done: 0};
  next();
};
get("halt").onclick = () => running?.stop.click();
get("cells").addEventListener("input", event=>{
  const cell = cells.get(event.target.closest("section"));
  if (cell && !cell.file && event.target===cell.editor) dirty();
});
get("note").onclick = () => add("markdown", "", true);
get("code").onclick = () => {
  try { add("code","",true,create().id); }
  catch (error) { message(error.message); }
};
get("erase").onclick = erase;
function documentData() {
  const metadata = {
    language_info: {name: "INTERCAL"},
    credit: "INTERCAL-72 © 1973 Donald R. Woods and James M. Lyon. Adaptación Arthexis 2026-12-27. GPL-2.0-or-later. Sin garantía.",
    reference: "https://github.com/arthexis/c-intercal/blob/7b133f0c1918ff55163b91d327ccfc0d2398e60d/doc/intercal.mm"
  };
  const book = {format:"uranus", version:1, metadata, cells:[]};
  for (const cell of ordered()) {
    const item = {cell_type: cell.type, metadata: {}, source: cell.editor.value};
    if (cell.run) {
      const file = find(cell.file);
      item.id = file.id;
      item.name = file.name;
      if (file.raw) {
        item.r80 = {base:file.raw.base,rows:file.raw.rows,draft:file.raw.draft,version:file.raw.version};
        if (file.raw.version==="R80-F55/3") book.version = 2;
      }
      item.execution_count = running === cell ? null : cell.count;
      item.outputs = cell.output.textContent ? [{
        output_type: "stream", name: cell.status.textContent.includes("Error") ? "stderr" : "stdout",
        text: cell.output.textContent
      }] : [];
      item.metadata.uranus = {stdin: cell.input.value, state: cell.status.textContent};
    }
    book.cells.push(item);
  }
  return book;
}

const encoder = new TextEncoder();
const bytes = value => encoder.encode(value).byteLength;
const invalid = "Revisa los límites UTF-8: 4 MiB por cuaderno, 128 celdas, 64 KiB por fuente y 16 KiB por entrada.";

function portable(includeOutputs) {
  const book = documentData();
  validate(book);
  if (!book.cells.some(cell => cell.outputs?.length)) {
    const raw = JSON.stringify(book);
    if (bytes(raw) > limit) throw Error();
    return raw;
  }
  if (includeOutputs) {
    const full = JSON.stringify(book);
    if (bytes(full) <= limit) return full;
  }
  for (const cell of book.cells) {
    if (cell.cell_type === "code") {
      cell.outputs = [];
      cell.execution_count = null;
      delete cell.metadata.uranus.state;
    }
  }
  const raw = JSON.stringify(book);
  if (bytes(raw) > limit) throw Error();
  if (includeOutputs && !confirm("Con salidas supera 4 MiB. ¿Descargar solo fuentes, notas y entradas?")) return null;
  return raw;
}

get("export").onclick = () => {
  try {
    const raw = portable(true);
    if (raw !== null) download("cuaderno.uranus", raw);
  } catch { message("No se exportó. " + invalid); }
};
const limit = 4 * 1024 * 1024;

function validate(book) {
  const legacy = book.nbformat===4 && book.metadata?.language_info?.name==="INTERCAL";
  if ((!legacy && (book.format!=="uranus" || ![1,2].includes(book.version))) ||
      !Array.isArray(book.cells) || book.cells.length>128) throw Error();
  let number = 0;
  return book.cells.map(item=>{
    const value = item.source, type = item.cell_type, input = item.metadata?.uranus?.stdin ?? "";
    if (!["markdown","code"].includes(type) || typeof value!=="string" ||
        typeof input!=="string" || bytes(value)>65536 || bytes(input)>16384 ||
        value.includes("\0") || input.includes("\0")) throw Error();
    if (type==="markdown") return {type,value};
    number++;
    const id = !legacy && item.id!=null ? item.id : crypto.randomUUID();
    const name = !legacy && item.name!=null ? item.name : "Programa"+(number===1?"":" "+number)+".i";
    const file = {id,name,text:value};
    if (!legacy && item.r80!=null) {
      const {base,rows} = item.r80;
      if (typeof base!=="string" || bytes(base)>65536 || base.includes("\0") ||
          !Array.isArray(rows) || !rows.length || !rows.every(r=>typeof r==="string" && /^[01]{80}$/.test(r))) throw Error();
      const draft = item.r80.draft;
      if (draft!==undefined && (typeof draft?.text!=="string" || bytes(draft.text)>65536)) throw Error();
      const version = item.r80.version;
      if (version!==undefined && version!=="R80-F55/2" && version!=="R80-F55/3" ||
          version==="R80-F55/3" && book.version!==2) throw Error();
      file.raw = {base,rows,draft,version};
    }
    return {file,input};
  });
}

function replace(items,ask) {
  const files = items.filter(i=>i.file).map(i=>i.file);
  verify(files);
  const layout = JSON.stringify({version:1,known:files.map(f=>f.id),
    items:items.map(i=>i.file ? {file:i.file.id} : i)});
  if (ask && !confirm("¿Reemplazar el cuaderno y los programas locales en todas las pestañas? Se perderán los cambios actuales y se omitirán las salidas importadas.")) return;
  replaceBook(files,layout);
  snapshot = layout;
  resetCells();
  for (const item of items) {
    if (item.file) {
      add("code",item.file.text,false,item.file.id);
      ordered().at(-1).input.value = item.input;
    } else add(item.type,item.value);
  }
  refresh();
  message("Cuaderno abierto · sin ejecutar");
}
function resetCells() {
  known.clear();
  deleted = null;
  cells.clear();
  get("cells").replaceChildren();
  sequence = serial = 0;
  get("progress").textContent = "";
}
function load(raw) {
  if (running || !raw || bytes(raw)>limit) throw Error();
  replace(validate(JSON.parse(raw)),true);
}

get("open").onclick = () => get("file").click();
get("file").onchange = async event => {
  message("");
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    if (file.size > limit) throw Error();
    load(new TextDecoder("utf-8", {fatal: true}).decode(await file.arrayBuffer()));
  } catch { message("No se abrió el archivo. Usa un cuaderno compatible de Uranus de hasta 4 MiB con el motor en reposo."); }

};

function synchronize(cell) {
  const file = find(cell.file);
  cell.title.textContent = file.name;
  cell.editor.setAttribute("aria-label",file.name);
  const raw = Boolean(file.raw);
  if (cell.editor.value!==file.text || cell.raw!==raw) {
    if (running===cell || (batch && batch.queue.includes(cell))) running?.stop.click();
    const stale = Boolean(cell.output.textContent || cell.count);
    cell.editor.value = file.text;
    cell.raw = raw;
    cell.count = null;
    cell.output.textContent = cell.timing.textContent = "";
    cell.status.textContent = raw ? "R80 sin traducción · corregir en 1967" :
      stale ? "Resultado desactualizado" : "Sin ejecutar";
  }
}
function appendPrograms() {
  for (const file of programs()) {
    if (known.has(file.id)) continue;
    if (cells.size>=128) { message("Límite de 128 celdas. Hay archivos adicionales en el editor."); break; }
    add("code",file.text,false,file.id);
  }
}
function initialBook() {
add("markdown", `# Introducción
Los nombres que estás a punto de ignorar son verdaderos. La historia, en cambio, ha cambiado bastante. Cualquier parecido de este lenguaje de programación con otros lenguajes, vivos o muertos, es pura coincidencia.
## Origen y propósito
Donald R. Woods y James M. Lyon diseñaron INTERCAL la mañana del 26 de mayo de 1972 en la Universidad de Princeton. A qué hora de la mañana, exactamente, se irá haciendo evidente a lo largo del manual.
**Primer experimento.** Cambia el 14 por el año de tu elección. Pídele el resultado con PLEASE. Los romanos se encargarán de la tipografía.`);
add("code",find("romanos").text,false,"romanos");
add("markdown", `## Una ambición
El lenguaje nació con la ambición de no tener nada en común con ningún otro lenguaje importante. Por «importante» se entendía cualquiera que los autores conocieran.
**Saludos.** Para decir hola basta con invertir los bits de cada carácter y calcular diferencias módulo 256. Una vez hecho esto, saludar resulta casi inmediato.`);
add("code",find("hola").text,false,"hola");
add("markdown", `## Siglas
El nombre completo del compilador es «Compiler Language With No Pronounceable Acronym», que por razones obvias se abrevia INTERCAL.
**Criba hasta doce.** En lugar de borrar los múltiplos de dos y tres, les pedimos que se abstengan. Retira la abstención de (9) y observa qué intruso llega a la salida.`);
add("code",find("criba").text,false,"criba");
add("markdown", `## Agradecimientos
Los autores están profundamente agradecidos a Eric M. Van y Daniel J. Warmenhoven, sin cuya involuntaria ayuda este manual también habría sido posible.`);

}

function restoreBook() {
  snapshot = workspace();
  if (snapshot===null) {
    const old = sessionStorage.getItem("uranus.v1");
    if (!old) { initialBook(); return; }
    if (programs().some(f=>!["hola","romanos","criba"].includes(f.id)) ||
        localStorage.getItem("intercal.programs.v1")!==null) { initialBook(); return; }
    if (bytes(old)>limit) throw Error();
    replace(validate(JSON.parse(old)),false);
    sessionStorage.removeItem("uranus.v1");
    return;
  }
  const {version,items,known:ids} = JSON.parse(snapshot);
  if (version!==1 || !Array.isArray(items) || !Array.isArray(ids) || items.length>128 ||
      !items.every(item=>item.file ? find(item.file) :
        ["code","markdown"].includes(item.type) && typeof item.value==="string")) throw Error();
  ids.forEach(id=>known.add(id));
  for (const item of items) {
    if (item.file) add("code",find(item.file).text,false,item.file);
    else add(item.type,item.value);
  }
}
try {
  restoreBook();
  appendPrograms();
  initialized = true;
  dirty();
} catch {
  if (!cells.size) initialBook();
  message("No se pudo recuperar el cuaderno local. Exporta los cambios antes de salir.");
}
changes.addEventListener("change",()=>{
  if (snapshot!==workspace()) {
    running?.stop.click();
    resetCells();
    restoreBook();
  }
  for (const cell of ordered()) if (cell.file) synchronize(cell);
  if (deleted?.cell.file) synchronize(deleted.cell);
  appendPrograms();
  refresh();
});

available().then(ok => {
  ready = ok;
  get("engine").textContent = ok ? "● Wasm disponible" : "Motor no disponible · edición local";
  refresh();
});
