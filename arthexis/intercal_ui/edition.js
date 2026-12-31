// SPDX-License-Identifier: GPL-2.0-or-later
// Keep the two runtimes on their own pages. Only the edition travels.
const notebook = location.pathname === "/uranus";
const label = document.createElement("label");
label.className = "edition-picker";
label.textContent = "Edición ";
const picker = document.createElement("select");
picker.id = "edition";
for (const year of ["1967","1972","2027","98472"]) {
  const option = new Option(year, year);
  option.disabled = year === "98472";
  if (option.disabled) option.title = "No disponible";
  picker.add(option);
}
label.append(picker);
document.querySelector(".headline").append(label);
let active = notebook ? "2027" :
  new URLSearchParams(location.search).get("edition") === "1967" ? "1967" : "1972";
picker.value = active;
// Only save source on an explicit switch. Never store standard input or output.
const draftKey = "intercal.return-source.v1";
const rawSlot = "intercal.return-raw.v1";
let edited = false;
if (!notebook) document.addEventListener("DOMContentLoaded", () => {
  try {
    const draft = sessionStorage.getItem(draftKey);
    if (draft === null) return;
    sessionStorage.removeItem(draftKey);
    const source = document.getElementById("source");
    const saved = sessionStorage.getItem(rawSlot);
    sessionStorage.removeItem(rawSlot);
    if (saved && draft==="") source.r80 = JSON.parse(saved);
    source.value = draft;
    source.dispatchEvent(new Event("input"));
  } catch {
    // Storage may be disabled. The editor remains usable without it.
  }
});
document.addEventListener("input", event => {
  if (event.target !== picker) edited = true;
});
picker.onchange = () => {
  const next = picker.value;
  if (next === "98472") { picker.value = active; return; }
  if (notebook || next === "2027") {
    picker.value = active;
    if (edited && !window.confirm(notebook
      ? "Al salir del cuaderno puedes perder cambios. ¿Continuar?"
      : "Se conservará el programa en esta pestaña, pero no la entrada ni la salida. ¿Continuar?")) return;
    if (!notebook) {
      try {
        const source = document.getElementById("source");
        sessionStorage.removeItem(rawSlot);
        if (source.r80) sessionStorage.setItem(rawSlot, JSON.stringify(source.r80));
        sessionStorage.setItem(draftKey, source.value);
      } catch {
        window.alert("No se pudo conservar el programa. Descárgalo antes de abrir Uranus desde /uranus.");
        return;
      }
    }
    location.assign(next === "2027" ? "/uranus" :
      next === "1967" ? "/intercal?edition=1967" : "/intercal");
    return;
  }
  active = next;
  document.dispatchEvent(new Event("editionchange"));
};
window.addEventListener("pageshow", event => {
  picker.value = active;
  if (!notebook && event.persisted) {
    try { sessionStorage.removeItem(draftKey); sessionStorage.removeItem(rawSlot); } catch { /* Storage disabled. */ }
  }
});
