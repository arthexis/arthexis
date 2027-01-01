// SPDX-License-Identifier: GPL-2.0-or-later
import {project,blank,preview,editReading,encode,blockAt,editPunchField,appendReading,structure,
  physicalRows,logicalRow,logicalColumn,fieldColumns,rawVersion,legacyVersion,balancedVersion} from "./cards.js";

export function cardPosition(index) {
  return index<0 ? "" : "Columna "+(index%80+1)+" · Renglón "+(Math.floor(index/80)+1);
}

function renderReading(container, entries) {
  container.replaceChildren();
  for (const entry of entries) {
    if (!entry) continue;
    if (container.childNodes.length) container.append("\n");
    if (!entry.error) {
      container.append(entry.text);
      continue;
    }
    const mark = document.createElement("mark");
    mark.textContent = entry.text;
    mark.title = entry.error.message+" · Corrige las perforaciones en 1967";
    container.append(mark);
  }
}

export function mountDeck(source) {
  const get = id => document.getElementById(id);
  const edition = get("edition"), container = get("deck"), warning = get("warning");
  const print = get("printDeck");
  document.addEventListener("editionchange", refresh);
  print.onclick = () => window.print();
  const positions = new Map();
  const heights = new Map();
  let front = 0, stacked = false, showPreview = false, undo, notice;
  let choiceVersion = balancedVersion;
  const layoutKey = "intercal.r80-layout.v1";
  try { if (sessionStorage.getItem(layoutKey)===legacyVersion) choiceVersion = legacyVersion; }
  catch { /* A private tab still has a working layout selector. */ }
  source.addEventListener("programchange",()=>{
    positions.clear();
    heights.clear();
    undo = null;
    front = Math.floor((source.r80?.draft?.index ?? 0)/12);
    if (source.r80?.draft) showPreview = true;
  });
  function restore(index) {
    const page = Math.floor(index/12);
    const card = container.querySelectorAll(".punch")[page];
    card?.focus();
    card?.scrollIntoView({block:"nearest"});
  }
  function apply(text,index) {
    front = Math.floor(index/12);
    positions.clear();
    positions.set(Math.floor(index/12),(index%12)*80);
    source.value = text;
    source.dispatchEvent(new Event("input"));
    restore(index);
  }
  function refresh() {
    get("cards").hidden = edition.value !== "1967";
    print.hidden = get("format").hidden = get("cards").hidden;
    const raw = source.r80;
    const format = raw ? rawVersion(raw) : choiceVersion;
    if (raw) choiceVersion = format;
    get("format").textContent = "· "+format+" · 12 × 80";
    source.hidden = !get("cards").hidden || Boolean(raw);
    const diagnostic = get("rawError");
    diagnostic.hidden = !raw || !get("cards").hidden;
    if (diagnostic.hidden) diagnostic.replaceChildren();
    else renderReading(diagnostic,preview(raw.base,raw.rows,raw.draft,format).terminal);
    get("save").textContent = raw ? "↓ Descargar .r80" : "↓ Descargar .i";
    if (undo && source.value !== undo.after) undo = null;
    container.replaceChildren();
    clearTimeout(notice);
    warning.textContent = "";
    print.disabled = true;
    if (get("cards").hidden || source.disabled) return;
    let deck;
    try { deck = encode(raw?.base ?? source.value); }
    catch (error) { warning.textContent = error.message + ". Selecciona 1972 para editar."; return; }
    const bits = raw?.rows ?? physicalRows(deck,format);
    function punch(index,column) {
      const next = bits.slice();
      while (next.length<=index) next.push(blank);
      const line = next[index];
      next[index] = line.slice(0,column)+(line[column]==="1"?"0":"1")+line.slice(column+1);
      while (next.length>deck.rows.length && next.at(-1)===blank) next.pop();
      // Keep the sheet under the pointer even if the last error vanishes
      // near the bottom of the page, where scroll would otherwise clamp.
      if (showPreview) sheets.forEach(({card},page)=>{
        const reading = card.querySelector(".reading");
        if (reading?.offsetHeight) heights.set(page,reading.getBoundingClientRect().height);
      });
      const projection = project(deck.source,next,raw?.draft,format);
      undo = {before:source.value,raw,after:projection.text ?? "",index,column};
      source.r80 = projection.raw;
      source.value = undo.after;
      front = Math.min(Math.floor(index/12),Math.floor(next.length/12));
      source.dispatchEvent(new Event("input"));
      container.querySelectorAll(".punch")[front]?.focus({preventScroll:true});
    }
    // The empty sheet and unused positions exist only in the presentation.
    const printed = Math.ceil(bits.length/12);
    const count = Math.floor(bits.length/12)+1;
    front = Math.min(front,count-1);
    print.disabled = !printed;

    const toolbar = document.createElement("div");
    toolbar.className = "structure-tools";
    function change(index) {
      if (raw || source.readOnly || !deck.rows[index]) return;
      editInstruction(deck,index,plan => {
        if (source.readOnly || source.value !== deck.source) {
          warning.textContent = "El programa cambió. Vuelve a abrir la vista previa.";
          return;
        }
        undo = {before:deck.source,after:plan.source,index};
        apply(plan.source,plan.row);
      });
    }
    function revert() {
      if (source.readOnly || !undo || source.value !== undo.after) return;
      const {before,index,column} = undo;
      source.r80 = undo.raw;
      undo = null;
      if (column !== undefined) {
        positions.set(Math.floor(index/12),(index%12)*80+column);
        front = Math.floor(index/12);
        source.value = before;
        source.dispatchEvent(new Event("input"));
        container.querySelectorAll(".punch")[front]?.focus({preventScroll:true});
      } else apply(before,index);
    }
    container.onkeydown = event => {
      if (undo && (event.metaKey || event.ctrlKey) && !event.shiftKey && event.key.toLowerCase()==="z") {
        event.preventDefault();
        revert();
      }
    };
    container.append(toolbar);
    const tabs = document.createElement("div");
    tabs.className = "card-tabs";
    tabs.setAttribute("role","group");
    tabs.setAttribute("aria-label","Tarjetas del programa");
    const mode = document.createElement("select");
    mode.setAttribute("aria-label","Vista de tarjetas");
    mode.add(new Option("Expandidas","all"));
    mode.add(new Option("Apiladas","stack"));
    mode.value = stacked ? "stack" : "all";
    const choice = document.createElement("label");
    const toggle = document.createElement("input");
    toggle.type = "checkbox";
    toggle.checked = showPreview;
    choice.append(toggle,"Vista previa");
    const layoutSelect = document.createElement("select");
    layoutSelect.setAttribute("aria-label","Distribución R80");
    layoutSelect.add(new Option("Distribuida",balancedVersion));
    layoutSelect.add(new Option("Clásica",legacyVersion));
    layoutSelect.value = format;
    layoutSelect.disabled = Boolean(raw);
    layoutSelect.onchange = () => {
      choiceVersion = layoutSelect.value;
      try { sessionStorage.setItem(layoutKey,choiceVersion); } catch { /* Keep local choice. */ }
      positions.clear();
      refresh();
    };
    toolbar.append(mode,layoutSelect,choice);
    if (count>1) toolbar.append(tabs);
    container.classList.toggle("stacked",stacked);
    mode.onchange = () => {
      stacked = mode.value === "stack";
      container.classList.toggle("stacked",stacked);
      show(front,false);
      sheets[front].surface.scrollIntoView({block:"nearest"});
    };
    const sheets = [];
    function show(page,focus) {
      const previous = sheets[front];
      previous.card.classList.remove("front");
      previous.tab.setAttribute("aria-pressed","false");
      front = page;
      const {card,tab,surface,locate} = sheets[page];
      card.classList.add("front");
      tab.setAttribute("aria-pressed","true");
      tabs.scrollLeft = tab.offsetLeft-(tabs.clientWidth-tab.offsetWidth)/2;
      locate();
      if (focus) surface.focus();
      else sheets[page].clear();
    }
    for (let page=0;page<count;page++) {
      let cursor = positions.get(page) ?? 0;
      const rows = bits.slice(page*12,page*12+12).map((bits,i)=>{
        const template = deck.rows[page*12+i];
        const logical = logicalRow(bits,page*12+i,template,format);
        return {blocks:[],...template,bits,logical:logical.bits,invalidOpcode:logical.invalidOpcode};
      });
      const card = document.createElement("article");
      const title = document.createElement("strong");
      title.textContent = "Tarjeta "+(page+1)+" de "+count+(rows.length?"":" · En blanco");
      const heading = document.createElement("div");
      heading.className = "card-heading";
      const position = document.createElement("span");
      position.className = "card-position";
      position.setAttribute("aria-hidden","true");
      position.hidden = true;
      heading.append(title,position);
      if (!rows.length) card.className = "spare";
      const printTitle = document.createElement("strong");
      printTitle.className = "print-title";
      printTitle.textContent = "Tarjeta "+(page+1)+" de "+printed;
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
        const col = logicalColumn(index%80,y,format);
        const block = index<0 ? null : blockAt(rows[y],col) ?? {column:col,width:1};
        const columns = block ? fieldColumns(block,y,format).sort((a,b)=>a-b) : [];
        // The distributed field is a collection of physical cells, not a
        // rectangular logical span. Merge only contiguous physical cells.
        let shape = "";
        for (let i=0;i<columns.length;) {
          const start = columns[i];
          let end = start+1;
          while (++i<columns.length && columns[i]===end) end++;
          const width = (end-start)*10;
          shape += "M"+start*10+" "+y*16+"h"+width+"v16h-"+width+"z";
        }
        shade.setAttribute("d",shape);
        position.hidden = index<0;
        position.textContent = cardPosition(index);
      }
      const mark = path("","#bb3918");
      mark.setAttribute("class","mark");

      function locate() {
        positions.set(page, cursor);
        highlight(cursor);
        const col = cursor%80, row = Math.floor(cursor/80);
        mark.setAttribute("d","M"+(col*10)+" "+row*16+"h10v16h-10z");
        const punched = rows[row]?.bits[col] === "1";
        let position = "Fila "+(row+1)+" · columna "+(col+1)+(punched?" · perforada":" · vacía");
        position += " · "+(rows[row] ? blockAt(rows[row],logicalColumn(col,row,format))?.name || "Reserva" : "Sin instrucción");
        surface.setAttribute("aria-label",title.textContent+" · "+position);
      }
      function commit(result,index,column) {
        if (source.readOnly || source.r80!==raw || !surface.isConnected ||
            (!raw && source.value!==deck.source)) throw new Error("El programa ha cambiado");
        undo = {before:source.value,raw,after:result.text ?? "",index,column};
        source.r80 = result.raw;
        source.value = undo.after;
        source.dispatchEvent(new Event("input"));
        return () => container.querySelectorAll(".punch")[page]?.focus({preventScroll:true});
      }
      const feedback = document.createElement("small");
      feedback.setAttribute("role","status");
      function explain(message) {
        clearTimeout(notice);
        container.querySelectorAll(".feedback").forEach(node=>node.textContent="");
        feedback.textContent = message;
        feedback.classList.toggle("below",Math.floor(cursor/80)<6);
        notice = setTimeout(()=>feedback.textContent="",3200);
      }
      feedback.className = "feedback";
      surface.setAttribute("aria-keyshortcuts","Shift+F10 Shift+Enter Control+z Meta+z");
      surface.setAttribute("aria-description","Espacio para perforar. Mayús+F10 para editar. Mayús+Enter para estructura. Ctrl+Z para deshacer.");
      let editing = false;
      function activate(toggle) {
        if (source.readOnly) return;
        const row = rows[Math.floor(cursor/80)], col = cursor%80;
        if (toggle) {
          punch(page*12+Math.floor(cursor/80),col);
          return;
        }
        const index = page*12+Math.floor(cursor/80);
        const logical = logicalColumn(col,index,format);
        let field = blockAt(row,logical), current, propose;
        if (!deck.rows[index]) {
          const at = deck.rows.length;
          if (raw?.draft || (bits[at] && bits[at]!==blank)) {
            explain("Corrige primero el borrador o la siguiente fila sin traducir.");
            return;
          }
          const options = ["DO GIVE UP","DO READ OUT #1","DO .1 <- #1","DO :1 <- #1",
            "PLEASE READ OUT #1","PLEASE DO .1 <- #1"];
          field = {name:"Añadir instrucción",options,placeholder:"Elegir instrucción…",
            caption:"Tarjeta "+(1+Math.floor(at/12))+" · fila "+(at%12+1)};
          propose = n=>appendReading(deck.source,bits,options[n],format);
        } else {
          if (!field?.replace) {
            explain((field?.name || "Reserva")+" · Campo fijo");
            return;
          }
          current = row.invalidOpcode && field.column===20 ? undefined :
            parseInt(row.logical.slice(field.column,field.column+field.width),2);
          propose = n=>editPunchField(deck.source,bits,index,logical,n,raw?.draft,format);
          if (format===balancedVersion) field = {...field,
            caption:"Columnas lógicas "+(field.column+1)+"–"+(field.column+field.width)};
        }
        surface.focus({preventScroll:true});
        editing = true;
        highlight(cursor);
        promptField(field,current,n=>commit(propose(n),index,col),format===balancedVersion ? mark : shade,
          propose,!raw && deck.rows[index] ? ()=>change(index) : null,undo ? revert : null,
          ()=>{ editing = false; highlight(surface.matches(":focus") ? cursor : -1); });
        return true;
      }
      surface.onkeydown = event => {
        if (event.shiftKey && event.key === "Enter") {
          event.preventDefault();
          change(page*12+Math.floor(cursor/80));
          return;
        }
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); get("run").click(); return; }
        if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10") || event.key === "Enter") {
          if (activate(false)) event.preventDefault();
          return;
        }
        if (event.key === "PageDown" || event.key === "PageUp") {
          event.preventDefault();
          show(Math.max(0,Math.min(count-1,page+(event.key==="PageDown"?1:-1))),true);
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
      surface.onmousedown = event => {
        event.preventDefault();
        surface.focus({preventScroll:true});
      };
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
      surface.onpointerleave = () => !editing && highlight(surface.matches(":focus") ? cursor : -1);
      surface.onfocus = () => { if (page!==front) show(page,false); locate(); };
      surface.onblur = () => !editing && highlight(-1);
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
      card.append(heading,printTitle,surface,feedback);
      container.append(card);
      const tab = document.createElement("button");
      tab.textContent = page+1;
      tab.setAttribute("aria-label",title.textContent);
      tab.setAttribute("aria-pressed","false");
      tab.onclick = () => show(page,true);
      tabs.append(tab);
      sheets.push({card,tab,surface,locate,clear:()=>highlight(-1)});
    }
    function readings() {
      const reading = showPreview ? preview(deck.source,raw?.rows,raw?.draft,format) : null;
      sheets.forEach(({card},page)=>{
        card.querySelector(".reading")?.remove();
        if (!reading) return;
        const entries = reading.physical.slice(page*12,page*12+12);
        if (!entries.some(Boolean) && !heights.has(page)) return;
        const block = document.createElement("div");
        block.className = "reading";
        if (heights.has(page)) block.style.minHeight = heights.get(page)+"px";
        entries.forEach((entry,offset)=>{
          if (!entry) return;
          const index = page*12+offset;
          const draft = raw?.draft?.index===index;
          const label = "Tarjeta "+(page+1)+" · fila "+(offset+1);
          if (!draft && !entry.editable) {
            const note = document.createElement(entry.error ? "mark" : "span");
            note.textContent = entry.text;
            if (entry.error) note.title = entry.error.message;
            block.append(note);
            return;
          }
          const field = document.createElement("textarea");
          field.rows = 1;
          field.spellcheck = false;
          field.autocapitalize = "off";
          field.dataset.index = index;
          field.setAttribute("aria-label",label);
          field.readOnly = Boolean(raw?.draft && !draft);
          field.disabled = source.readOnly;
          field.value = draft ? raw.draft.text : entry.text;
          block.append(field);
          function write(discard) {
            if (source.readOnly || field.readOnly || !field.isConnected) return;
            const {value,selectionStart,selectionEnd} = field;
            let result;
            try {
              result = discard ? project(deck.source,bits,undefined,format) :
                editReading(deck.source,bits,index,value,format);
            } catch (error) {
              result = project(deck.source,bits,{index,text:value},format);
            }
            front = page;
            undo = {before:source.value,raw,after:result.text ?? "",index,column:0};
            source.r80 = result.raw;
            source.value = undo.after;
            source.dispatchEvent(new Event("input"));
            const next = container.querySelector('[data-index="'+index+'"]');
            next?.focus({preventScroll:true});
            next?.setSelectionRange(selectionStart,selectionEnd);
          }
          field.onbeforeinput = event => {
            if (["insertLineBreak","insertParagraph"].includes(event.inputType)) event.preventDefault();
          };
          field.oninput = () => {
            if (/[\r\n\0]/.test(field.value)) {
              field.value = draft ? raw.draft.text : entry.text;
              field.setCustomValidity("Usa una sola línea");
              field.reportValidity();
              field.setCustomValidity("");
              return;
            }
            write(false);
          };
          field.onkeydown = event => {
            if (event.key==="Enter") event.preventDefault();
            if (event.key==="Escape" && draft) write(true);
            if (event.key.toLowerCase()==="z" && (event.ctrlKey || event.metaKey)) {
              event.preventDefault();
              revert();
            }
          };
          field.onpaste = event => {
            if (/[\r\n\0]/.test(event.clipboardData.getData("text/plain"))) {
              event.preventDefault();
              field.setCustomValidity("Pega una sola instrucción sin saltos de línea");
              field.reportValidity();
              field.setCustomValidity("");
            }
          };
          field.ondrop = event => event.preventDefault();
          if (draft) {
            field.setAttribute("aria-invalid","true");
            const note = document.createElement("div");
            note.id = "draft-error";
            note.role = "status";
            note.textContent = "Borrador sin perforar · ";
            try { editReading(deck.source,bits,index,field.value,format); }
            catch (error) { note.append(error.message+" "); }
            const discard = document.createElement("button");
            discard.type = "button";
            discard.textContent = "Descartar borrador";
            discard.onclick = () => write(true);
            field.setAttribute("aria-describedby",note.id);
            note.append(discard);
            block.append(note);
          }
        });
        card.append(block);
      });
    }
    toggle.onchange = () => {
      heights.clear();
      showPreview = toggle.checked;
      readings();
    };
    readings();
    show(front,false);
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
  dialog.append(label,preview,save);
  dismissOutside(dialog);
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

function dismissOutside(dialog) {
  // Close on the completed click, never pass it through to a hole.
  let outside = false;
  dialog.addEventListener("pointerdown",event=>{ outside = event.target===dialog; });
  dialog.addEventListener("click",event=>{
    if (!outside || event.target!==dialog) return;
    const r = dialog.getBoundingClientRect();
    if (event.clientX<r.left || event.clientX>r.right ||
        event.clientY<r.top || event.clientY>r.bottom) dialog.close();
  });
}

function promptField(field,current,commit,anchor,validate,structure,undo,release) {
  const dialog = document.createElement("dialog");
  dialog.className = "field-editor floating";
  dialog.setAttribute("aria-label",field.name);
  const form = document.createElement("form");
  const label = document.createElement("label");
  label.textContent = field.name+" · "+(field.caption ?? ((field.column+1)+"–"+(field.column+field.width)));
  const input = document.createElement(field.options ? "select" : "input");
  const kind = document.createElement("select");
  if (field.options) {
    for (const [value,name] of Object.entries(field.options)) {
      const option = new Option(name,value);
      try { validate(Number(value)); }
      catch { continue; }
      input.add(option);
    }
    if (field.placeholder) {
      const empty = new Option(field.placeholder,"");
      empty.disabled = true;
      input.add(empty,0);
    }
    input.value = current ?? "";
  } else {
    input.type = "number";
    input.required = true;
    input.enterKeyHint = "done";
    input.inputMode = "numeric";
    input.title = "Enter para confirmar";
    label.append(" · Enter para confirmar");
    input.min = field.min;
    input.max = field.max;
    input.value = current%65536;
    if (field.tags) {
      kind.setAttribute("aria-label","Tipo");
      const names = ["# Constante",". Escalar 16",": Escalar 32",", Arreglo 16","; Arreglo 32"];
      for (let i=0;i<field.tags.length;i++) kind.add(new Option(names[i],i));
      kind.value = Math.floor(current/65536);
      kind.onchange = () => {
        input.min = kind.value === "0" ? 0 : 1;
        form.requestSubmit();
      };
      form.append(kind);
    }
  }
  const error = document.createElement("p");
  error.role = "alert";
  label.append(input);
  form.append(label,error);
  dialog.append(form);
  function action(text,run) {
    const button = document.createElement("button");
    button.textContent = text;
    button.onclick = () => { dialog.close(); run(); };
    dialog.append(button);
  }
  if (structure) action("Estructura…",structure);
  if (undo) action("Deshacer · Ctrl+Z",undo);
  if (field.options) input.onchange = () => form.requestSubmit();
  input.oninput = () => error.textContent = "";
  form.onsubmit = event => {
    event.preventDefault();
    try {
      const restore = commit(Number(input.value)+Number(kind.value)*65536);
      dialog.close();
      restore?.();
    } catch (e) { error.textContent = e.message; }
  };
  dismissOutside(dialog);
  const viewport = window.visualViewport;
  function place() {
    if (!dialog.open) return;
    const rect = anchor.getBoundingClientRect();
    const left = (viewport?.offsetLeft || 0)+8, top = (viewport?.offsetTop || 0)+8;
    const right = left+Math.min(document.documentElement.clientWidth,viewport?.width || innerWidth)-16;
    const bottom = top+(viewport?.height || innerHeight)-16;
    const above = rect.top-top-6, below = bottom-rect.bottom-6;
    dialog.style.maxWidth = (right-left)+"px";
    dialog.style.maxHeight = Math.min(bottom-top,Math.max(above,below))+"px";
    const x = (rect.left+rect.right-dialog.offsetWidth)/2;
    const y = below>=dialog.offsetHeight || below>=above ? rect.bottom+6 : rect.top-6-dialog.offsetHeight;
    dialog.style.left = Math.max(left,Math.min(x,right-dialog.offsetWidth))+"px";
    dialog.style.top = Math.max(top,Math.min(y,bottom-dialog.offsetHeight))+"px";
  }
  const events = new AbortController();
  for (const target of [window,viewport]) {
    for (const type of ["scroll","resize"]) target?.addEventListener(type,place,{signal:events.signal});
  }
  const observer = new ResizeObserver(place);
  dialog.onclose = () => {
    observer.disconnect();
    events.abort();
    release();
    dialog.remove();
  };
  document.body.append(dialog);
  dialog.showModal();
  place();
  observer.observe(dialog);
  input.focus({preventScroll:true});
}
