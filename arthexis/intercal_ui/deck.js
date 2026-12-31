// SPDX-License-Identifier: GPL-2.0-or-later
import {encode,decode} from "./cards.js";

export function mountDeck(source) {
  const get = id => document.getElementById(id);
  const edition = get("edition"), container = get("deck"), warning = get("warning");
  const print = get("printDeck");
  document.addEventListener("editionchange", refresh);
  print.onclick = () => window.print();
  const positions = new Map();
  function refresh() {
    get("cards").hidden = edition.value !== "1967";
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
    print.disabled = false;
    warning.textContent = "Edita números con las flechas y espacio o toca una posición. Para otros cambios usa el texto.";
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
      const mark = path("","#bb3918");
      mark.setAttribute("class","mark");
      const position = document.createElement("small");
      function locate() {
        positions.set(page, cursor);
        const col = cursor%80, row = Math.floor(cursor/80);
        mark.setAttribute("d","M"+(col*10)+" "+row*16+"h10v16h-10z");
        const punched = rows[row]?.bits[col] === "1";
        position.textContent = "Fila "+(row+1)+" · columna "+(col+1)+(punched?" · perforada":" · vacía");
        surface.setAttribute("aria-label",title.textContent+" · "+position.textContent);
      }
      function toggle() {
        if (source.readOnly) return;
        const row = rows[Math.floor(cursor/80)], col = cursor%80;
        if (!row) { warning.textContent = "Fila vacía. Añade una instrucción en el texto."; return; }
        const old = row.bits;
        row.bits = old.slice(0,col)+(old[col]==="1"?"0":"1")+old.slice(col+1);
        try { source.value = decode(deck); }
        catch (error) { row.bits = old; warning.textContent = error.message; return; }
        source.dispatchEvent(new Event("input"));
        container.querySelectorAll(".punch")[page]?.focus({preventScroll:true});
      }
      surface.onkeydown = event => {
        const delta = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-80,ArrowDown:80}[event.key];
        if (!delta) return;
        event.preventDefault();
        cursor = Math.max(0,Math.min(959,cursor+delta));
        locate();
      };
      surface.onclick = event => {
        if (event.detail) {
          const rect = paper.getBoundingClientRect();
          const x = Math.floor((event.clientX-rect.left)*80/rect.width);
          const y = Math.floor((event.clientY-rect.top)*12/rect.height);
          if (x<0 || x>=80 || y<0 || y>=12) return;
          cursor = y*80+x;
        }
        locate();
        toggle();
      };
      locate();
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
