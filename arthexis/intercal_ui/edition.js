// SPDX-License-Identifier: GPL-2.0-or-later
// Keep the two runtimes on their own pages. Only the edition travels.
const notebook = location.pathname === "/uranus";
const label = document.createElement("label");
label.className = "edition-picker";
label.textContent = "Edición ";
const revision = "__COMPILER__";
const picker = document.createElement("select");
picker.id = "edition";
for (const year of ["1967","1972","2027","98472"]) {
  const option = new Option(year, year);
  option.disabled = year === "98472";
  if (option.disabled) option.title = "No disponible";
  if (!option.disabled && revision) {
    option.text = year+" ("+revision.slice(0,8)+")";
    option.title = "C-INTERCAL · "+revision;
  }
  picker.add(option);
}
label.append(picker);
document.querySelector(".headline").append(label);
let active = notebook ? "2027" :
  new URLSearchParams(location.search).get("edition") === "1967" ? "1967" : "1972";
picker.value = active;
picker.onchange = () => {
  const next = picker.value;
  if (next === "98472") { picker.value = active; return; }
  if (notebook || next === "2027") {
    picker.value = active;
    if (!document.dispatchEvent(new Event("leavingedition",{cancelable:true}))) return;
    location.assign(next === "2027" ? "/uranus" :
      next === "1967" ? "/intercal?edition=1967" : "/intercal");
    return;
  }
  active = next;
  document.dispatchEvent(new Event("editionchange"));
};
window.addEventListener("pageshow", () => { picker.value = active; });
