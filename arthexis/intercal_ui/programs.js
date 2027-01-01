// SPDX-License-Identifier: GPL-2.0-or-later
// One versioned local document. Never store runtime state or stdin here.
// Only the current tab remembers which file it is editing.
import {examples} from "./runtime.js";
import {project,rawVersion,balancedVersion} from "./cards.js";

const library = "intercal.programs.v1", current = "intercal.active.v1";
const initial = Object.entries(examples).map(([name,text])=>({
  id:name.toLowerCase(), name:name+".i", text
}));
const clean = name=>name.normalize("NFC").trim().replace(/\.i$/i,"").trim().replace(/ +/g," ");
const folded = name=>clean(name).toLowerCase();
const valid = name=>/^[\p{L}\p{N}][\p{L}\p{M}\p{N} _-]{0,47}$/u.test(clean(name));
let files = initial, previous, book = null, blocked = false;
export const programs = ()=>files;
export const workspace = ()=>book;
export function saveBook(previousBook,next) {
  if (book!==previousBook) { warn(); return false; }
  return persist(files,next);
}
export function replaceBook(next,layout) {
  if (!persist(next,layout,true)) throw Error();
  choose(next[0]?.id || "");
}
export const find = id=>files.find(file=>file.id===id);
export const changes = new EventTarget();

const generation = "intercal.reset.v1";

let epoch = "", resetting = false;

function clearTab(value) {
  for (const slot of [current,"uranus.v1","intercal.return-source.v1","intercal.return-raw.v1"])
    sessionStorage.removeItem(slot);
  sessionStorage.setItem(generation,value);
}
function checkReset() {
  const live = localStorage.getItem(generation) || "";
  if (live===epoch && !resetting) return false;
  if (!resetting) {
    resetting = true;
    clearTab(live);
    // The selector can change without changing the URL. Restore this tab's
    // actual edition, even if another tab initiated the reset.
    const cards = document.getElementById("edition")?.value==="1967";
    location.replace(location.pathname+(cards ? "?edition=1967" : ""));
  }
  return true;
}
export function erase() {
  if (!confirm("¿Borrar los cambios locales de INTERCAL y Uranus, incluidos programas personalizados y cuadernos guardados en esta aplicación? Esta acción no se puede deshacer.")) return;
  try {
    const value = crypto.randomUUID();
    localStorage.setItem(generation,value);
    localStorage.removeItem(library);
    checkReset();
  } catch { warn(); }
}

function warn() {
  blocked = true;
  let message = document.getElementById("local-warning");
  if (!message) {
    message = document.createElement("p");
    message.id = "local-warning";
    message.role = "alert";
    document.querySelector("nav").after(message);
  }
  message.textContent = "No se pudo guardar en este navegador. Descarga tus cambios antes de salir.";
}

export function verify(list) {
  if (!Array.isArray(list) || list.length>128) throw Error();
  const names = new Set(), ids = new Set();
  for (const file of list) {
    if (typeof file.name!=="string" || !valid(file.name) || file.name!==clean(file.name)+".i" ||
        typeof file.id!=="string" || !/^[a-z0-9-]{1,64}$/.test(file.id) ||
        names.has(folded(file.name)) || ids.has(file.id) || typeof file.text!=="string") throw Error();
    if (file.raw) {
      const {base,rows} = file.raw;
      if (typeof base!=="string" || !Array.isArray(rows) || !rows.length || file.text) throw Error();
      file.raw = project(base,rows,file.raw.draft,rawVersion(file.raw)).raw;
      if (!file.raw) throw Error();
    }
    names.add(folded(file.name));
    ids.add(file.id);
  }
}
function read() {
  try {
    if (checkReset()) return;
    const raw = localStorage.getItem(library);
    if (raw===previous || blocked) return;
    if (raw!==null) {
      const data = JSON.parse(raw);
      if (![1,2].includes(data.version) || (data.book!==null && typeof data.book!=="string")) throw Error();
      verify(data.files);
      if (data.version===1 && data.files.some(file=>file.raw?.version===balancedVersion)) throw Error();
      book = data.book;
      files = data.files;
    }
    previous = raw;
    changes.dispatchEvent(new Event("change"));
  } catch { warn(); }
}

function persist(next,layout=book,atomic=false) {
  try {
    if (checkReset() || blocked || localStorage.getItem(library)!==previous) throw Error();
    const version = next.some(file=>file.raw && rawVersion(file.raw)===balancedVersion) ? 2 : 1;
    const raw = JSON.stringify({version,files:next,book:layout});
    localStorage.setItem(library,raw);
    previous = raw;
    files = next;
    book = layout;
    return true;
  } catch {
    if (!atomic) files = next;
    warn();
    return false;
  }
}
export function save(id,text,raw) {
  return persist(files.map(file=>file.id===id ? {...file,text,raw} : file));
}
export function choose(id) {
  try { sessionStorage.setItem(current,id); } catch { /* In-memory selection still works. */ }
}
export function selected() {
  try { return find(sessionStorage.getItem(current)) || files[0]; }
  catch { return files[0]; }
}
export function rename(id,name) {
  if (!valid(name)) throw Error("Usa de 1 a 48 letras, números, espacios o guiones.");
  if (files.some(file=>file.id!==id && folded(file.name)===folded(name))) throw Error("Ese nombre ya existe.");
  persist(files.map(file=>file.id===id ? {...file,name:clean(name)+".i"} : file));
}
export function create(text="",raw) {
  const layout = book && JSON.parse(book);
  const size = layout ? layout.items.length + files.filter(f=>!layout.known.includes(f.id)).length : files.length+4;
  if (size>=128 || files.length>=128) throw Error("No hay espacio para otra celda en Uranus.");
  let name = "Programa.i";
  for (let n=2;files.some(file=>folded(file.name)===folded(name));n++) name = "Programa "+n+".i";
  const file = {id:crypto.randomUUID(),name,text,raw};
  persist([...files,file]);
  choose(file.id);
  return file;
}
try {
  epoch = localStorage.getItem(generation) || "";
  if (epoch && sessionStorage.getItem(generation)!==epoch) clearTab(epoch);
} catch { warn(); }
read();
try {
  const draft = sessionStorage.getItem("intercal.return-source.v1");
  if (draft!==null && !blocked) {
    const legacy = sessionStorage.getItem("intercal.return-raw.v1");
    const old = legacy && !draft ? JSON.parse(legacy) : null;
    const match = !old && files.find(file=>!file.raw && file.text===draft);
    if (match) choose(match.id);
    else create(draft,old ? project(old.base,old.rows,old.draft,rawVersion(old)).raw : undefined);
    if (!blocked) {
      sessionStorage.removeItem("intercal.return-source.v1");
      sessionStorage.removeItem("intercal.return-raw.v1");
    }
  }
} catch { warn(); }
window.addEventListener("storage",event=>{ if (event.key===library || event.key===generation) read(); });
window.addEventListener("pageshow",read);
document.addEventListener("leavingedition",event=>{ if (blocked || resetting) event.preventDefault(); });
