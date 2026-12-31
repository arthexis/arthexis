// SPDX-License-Identifier: GPL-2.0-or-later
import {encode,blockAt,editField,structure} from "./cards.js";

export function mountDeck(source) {
  const get = id => document.getElementById(id);
  const edition = get("edition"), container = get("deck"), warning = get("warning");
  const print = get("printDeck");
  document.addEventListener("editionchange", refresh);
  get("editText").onclick = () => {
    edition.value = "1972";
    edition.dispatchEvent(new Event("change"));
    source.focus();
  };
  print.onclick = () => window.print();
  const positions = new Map();
  let active = 0, undo;
  function restore(index) {
    const page = Math.floor(index/12);
    const card = container.querySelectorAll(".punch")[page];
    card?.focus();
    card?.scrollIntoView({block:"nearest"});
  }
  function apply(text,index) {
    active = index;
    positions.clear();
    positions.set(Math.floor(index/12),(index%12)*80);
    source.value = text;
    source.dispatchEvent(new Event("input"));
    restore(index);
  }
  source.addEventListener("blur", () => {
    if (edition.value === "1967" && !source.hidden) refresh();
  });
  function refresh(event) {
    get("cards").hidden = edition.value !== "1967";
    print.hidden = get("format").hidden = get("cards").hidden;
    source.hidden = false;
    get("editText").hidden = true;
    if (undo && source.value !== undo.after) undo = null;
    container.replaceChildren();
    warning.textContent = "";
    print.disabled = true;
    if (get("cards").hidden) return;
    let deck;
    try { deck = encode(source.value); }
    catch (error) { warning.textContent = error.message + ". El programa sigue disponible abajo."; return; }
    const lines = source.value.split("\n");
    const count = Math.ceil(deck.rows.length/12);
    if (!count) { warning.textContent = "Escribe tu programa abajo."; return; }
    if (event?.type !== "editionchange" && document.activeElement === source) {
      warning.textContent = "Texto representable. Al terminar de escribir, sal del editor para ver las tarjetas.";
      return;
    }
    source.hidden = true;
    get("editText").hidden = false;
    print.disabled = false;
    warning.textContent = "Clic o espacio para perforar. Clic derecho, pulsación larga o Mayús+F10 para editar el campo. Flechas para mover.";
    active = Math.min(active,deck.rows.length-1);
    const toolbar = document.createElement("div");
    toolbar.className = "structure-tools";
    const edit = document.createElement("button");
    function point(index) {
      if (!deck.rows[index]) return;
      active = index;
      edit.textContent = "Instrucción · L"+(deck.rows[index].lineNumber+1);
    }
    point(active);
    edit.onclick = () => {
      if (source.readOnly) return;
      editInstruction(deck,active,plan => {
        if (source.readOnly || source.value !== deck.source) {
          warning.textContent = "El programa cambió. Vuelve a abrir la vista previa.";
          return;
        }
        undo = {before:deck.source,after:plan.source,index:active};
        apply(plan.source,plan.row);
      });
    };
    const back = document.createElement("button");
    back.textContent = "Deshacer";
    back.disabled = !undo;
    back.onclick = () => {
      if (source.readOnly || !undo || source.value !== undo.after) return;
      const {before,index} = undo;
      undo = null;
      apply(before,index);
    };
    toolbar.append(edit,back);
    container.append(toolbar);
    for (let page=0;page<count;page++) {
      let cursor = positions.get(page) ?? 0;
      const rows = deck.rows.slice(page*12,page*12+12);
      const card = document.createElement("article");
      const title = document.createElement("strong");
      title.textContent = "Tarjeta "+(page+1)+" de "+count;
      const surface = document.createElement("button");
      surface.className = "punch";
      const paper = document.createElementNS("http://www.w3.org/2000/svg","svg");
      paper.setAttribute("viewBox","0 0 800 192");
      paper.setAttribute("aria-hidden","true");
      function path(d,color) {
        const shape = document.createElementNS(paper.namespaceURI,"path");
        shape.setAttribute("fill",color);
        shape.setAttribute("d",d);
        paper.append(shape);
        return shape;
      }
      let dots = "", holes = "";
      for (let i=0;i<960;i++) {
        const x = i%80*10, y = Math.floor(i/80)*16;
        if (rows[Math.floor(i/80)]?.bits[i%80] === "1")
          holes += "M"+(x+2)+" "+(y+2)+"h6v12h-6z";
        else dots += "M"+(x+4)+" "+(y+7)+"h2v2h-2z";
      }
      path(dots,"#b4a986");
      path(holes,"#162c26");
      const shade = path("","#bf6923");
      shade.setAttribute("class","shade");
      function highlight(index) {
        const y = Math.floor(index/80);
        const block = blockAt(rows[y],index%80);
        shade.setAttribute("d", block ? "M"+block.column*10+" "+y*16+"h"+block.width*10+"v16h-"+block.width*10+"z" : "");
      }
      const mark = path("","#bb3918");
      mark.setAttribute("class","mark");
      const position = document.createElement("small");
      function locate() {
        positions.set(page, cursor);
        if (surface.isConnected) point(page*12+Math.floor(cursor/80));
        highlight(cursor);
        const col = cursor%80, row = Math.floor(cursor/80);
        mark.setAttribute("d","M"+(col*10)+" "+row*16+"h10v16h-10z");
        const punched = rows[row]?.bits[col] === "1";
        position.textContent = "Fila "+(row+1)+" · columna "+(col+1)+(punched?" · perforada":" · vacía");
        position.textContent += " · "+(blockAt(rows[row],col)?.name || "Reserva");
        surface.setAttribute("aria-label",title.textContent+" · "+position.textContent);
      }
      function commit(value) {
        if (source.readOnly || source.value !== deck.source) throw new Error("El programa ha cambiado");
        const result = editField(deck,page*12+Math.floor(cursor/80),cursor%80,value);
        if (result === source.value) return;
        source.value = result;
        source.dispatchEvent(new Event("input"));
        return () => container.querySelectorAll(".punch")[page]?.focus({preventScroll:true});
      }
      function activate(toggle) {
        if (source.readOnly) return;
        const row = rows[Math.floor(cursor/80)], col = cursor%80;
        const field = blockAt(row,col);
        if (!field?.replace) {
          warning.textContent = (field?.name || "Reserva")+" · Edita la estructura en el texto.";
          return;
        }
        const current = parseInt(row.bits.slice(field.column,field.column+field.width),2);
        if (!toggle) {
          surface.focus({preventScroll:true});
          promptField(field,current,commit,surface);
          return true;
        }
        try { commit(current ^ (1 << (field.column+field.width-1-col)))?.(); }
        catch (error) { warning.textContent = error.message; }
      }
      surface.onkeydown = event => {
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); get("run").click(); return; }
        if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10") || event.key === "Enter") {
          if (activate(false)) event.preventDefault();
          return;
        }
        const delta = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-80,ArrowDown:80}[event.key];
        if (!delta) return;
        event.preventDefault();
        cursor = Math.max(0,Math.min(959,cursor+delta));
        locate();
      };
      function hit(event) {
        const rect = paper.getBoundingClientRect();
        const x = (event.clientX-rect.left)*80/rect.width;
        const y = (event.clientY-rect.top)*12/rect.height;
        if (x<0 || x>=80 || y<0 || y>=12) return;
        return Math.floor(y)*80+Math.floor(x);
      }
      let hold, timer, touchIndex, consumed = false, menuOpened = false;
      function stopHold() {
        clearTimeout(timer);
        hold = null;
      }
      function open(index) {
        if (index === undefined || !surface.isConnected) return false;
        cursor = index;
        locate();
        // A hold owns the following synthetic click even on a reserved
        // position. Only suppress native context menus for an actual editor.
        consumed = true;
        menuOpened = Boolean(activate(false));
      }
      surface.onpointerdown = event => {
        stopHold();
        consumed = menuOpened = false;
        touchIndex = undefined;
        if (event.pointerType !== "touch" || !event.isPrimary) return;
        hold = event;
        touchIndex = hit(event);
        timer = setTimeout(() => {
          stopHold();
          open(touchIndex);
        }, 550);
      };
      surface.onpointerup = stopHold;
      surface.onpointercancel = () => {
        stopHold();
        consumed = true;
      };
      surface.onpointermove = event => {
        if (hold && Math.hypot(event.clientX-hold.clientX,event.clientY-hold.clientY)>8) stopHold();
        highlight(hit(event) ?? cursor);
      };
      surface.onpointerleave = () => highlight(surface.matches(":focus") ? cursor : -1);
      surface.onfocus = locate;
      surface.onblur = () => highlight(-1);
      surface.oncontextmenu = event => {
        const index = hit(hold ?? event);
        stopHold();
        if (!consumed) open(index);
        if (menuOpened) event.preventDefault();
      };
      surface.onclick = event => {
        if (event.detail && consumed) return;
        // Chromium may snap a second tap to the previous click coordinates.
        const index = event.detail ? (touchIndex ?? hit(event)) : cursor;
        if (index === undefined) return;
        cursor = index;
        locate();
        activate(true);
      };
      locate();
      highlight(-1);
      surface.append(paper);
      const translation = document.createElement("div");
      translation.textContent = [...new Set(rows.map(row=>row.lineNumber))]
        .map(i=>(i+1)+"  "+lines[i]).join("\n");
      card.append(title,surface,position,translation);
      container.append(card);
    }
  }
  return refresh;
}

// Work on a disposable plan until the explicit confirmation. Changing any
// input invalidates the plan. The codec computes all physical row offsets.
function editInstruction(deck,index,confirm) {
  const dialog = document.createElement("dialog");
  dialog.className = "field-editor structure";
  dialog.setAttribute("aria-label","Editar instrucción");
  const lines = deck.source.split("\n");
  const heads = deck.rows.filter(row=>row.head);
  function select(name,items) {
    const label = document.createElement("label");
    label.textContent = name;
    const control = document.createElement("select");
    for (const [value,text] of items) control.add(new Option(text,value));
    label.append(control);
    dialog.append(label);
    return control;
  }
  const line = select("Línea",heads.map(({lineNumber:i})=>[i,"L"+(i+1)+" · "+lines[i].slice(0,36)]));
  line.value = deck.rows[index].lineNumber;
  const action = select("Acción",[["replace","Cambiar operación"],["before","Insertar antes"],
    ["after","Insertar después"],["delete","Eliminar instrucción"]]);
  const label = document.createElement("label");
  const caption = document.createElement("span");
  const input = document.createElement("input");
  input.autocomplete = "off";
  input.spellcheck = false;
  label.append(caption,input);
  const preview = document.createElement("output");
  preview.setAttribute("aria-live","polite");
  const save = document.createElement("button");
  save.textContent = "Confirmar";
  const cancel = document.createElement("button");
  cancel.textContent = "Cancelar";
  cancel.onclick = () => dialog.close();
  dialog.append(label,preview,save,cancel);
  let plan;
  function update() {
    plan = null;
    save.disabled = true;
    try {
      plan = structure(deck,Number(line.value),action.value,input.value);
      const size = n => {
        const count = Math.ceil(n/12);
        return n+(n===1 ? " fila" : " filas")+" · "+count+(count===1 ? " tarjeta" : " tarjetas");
      };
      preview.textContent = [plan.before && "− "+plan.before,plan.after && "+ "+plan.after,
        size(deck.rows.length)+"\n→ "+size(plan.count)].filter(Boolean).join("\n");
      save.disabled = plan.source === deck.source;
    } catch (error) {
      preview.textContent = error.message+". El programa original se conserva.";
    }
  }
  function reset() {
    const i = Number(line.value);
    const {head} = heads.find(row=>row.lineNumber===i);
    const replace = action.value === "replace";
    label.hidden = action.value === "delete";
    caption.textContent = replace ? "Operación y parámetros" : "Instrucción completa";
    input.value = replace ? lines[i].slice(head.bodyStart) : "";
    input.placeholder = replace ? "READ OUT .1" : "DO .1 <- #42";
    update();
  }
  line.onchange = action.onchange = reset;
  input.oninput = update;
  save.onclick = () => {
    if (!plan || save.disabled) return;
    dialog.close();
    confirm(plan);
  };
  reset();
  dialog.onclose = () => dialog.remove();
  document.body.append(dialog);
  dialog.showModal();
}

function promptField(field,current,commit,surface) {
  const dialog = document.createElement("dialog");
  dialog.className = "field-editor";
  dialog.setAttribute("aria-label",field.name);
  const form = document.createElement("form");
  const label = document.createElement("label");
  label.textContent = field.name+" · "+(field.column+1)+"–"+(field.column+field.width);
  const input = document.createElement(field.options ? "select" : "input");
  const kind = document.createElement("select");
  if (field.options) {
    for (const [value,name] of Object.entries(field.options)) input.add(new Option(name,value));
    input.value = current;
  } else {
    input.type = "number";
    input.required = true;
    input.min = field.min;
    input.max = field.max;
    input.value = current%65536;
    if (field.tags) {
      kind.setAttribute("aria-label","Tipo");
      const names = ["# Constante",". Escalar 16",": Escalar 32",", Arreglo 16","; Arreglo 32"];
      for (let i=0;i<field.tags.length;i++) kind.add(new Option(names[i],i));
      kind.value = Math.floor(current/65536);
      kind.onchange = () => { input.min = kind.value === "0" ? 0 : 1; };
      form.append(kind);
    }
  }
  const error = document.createElement("p");
  error.role = "alert";
  const apply = document.createElement("button");
  apply.textContent = "Aplicar";
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.textContent = "Cancelar";
  cancel.onclick = () => dialog.close();
  label.append(input);
  form.append(label,error,apply,cancel);
  dialog.append(form);
  dialog.onclose = () => dialog.remove();
  form.onsubmit = event => {
    event.preventDefault();
    try {
      const restore = commit(Number(input.value)+Number(kind.value)*65536);
      dialog.close();
      restore?.();
    } catch (e) { error.textContent = e.message; }
  };
  document.body.append(dialog);
  const {top,bottom} = surface.getBoundingClientRect();
  dialog.classList.add(top > innerHeight-bottom ? "above" : "below");
  dialog.showModal();
  input.focus();
}
