// SPDX-License-Identifier: GPL-2.0-or-later
// Source-backed R80. Structural edits require the terminal. Numeric edits
// are decoded against the original spans and checked by re-encoding.
const version = "R80-F55/2";
const zero = n => "0".repeat(n);
function requireCard(ok, message = "Formato no representable en tarjetas") {
  if (!ok) throw new Error(message);
}
function bits(value, width) {
  requireCard(Number.isInteger(value) && value >= 0 && value < 2 ** width);
  return value.toString(2).padStart(width, "0");
}
function instruction(line, lineNumber) {
  const tokens = [...line.matchAll(/PLEASE(?=N'T)|DO(?=N'T)|N'T|<-|\d+|[A-Z]+|[^\s]/g)];
  let pos = 0;
  const peek = () => tokens[pos]?.[0];
  const take = word => peek() === word && Boolean(tokens[pos++]);
  const need = word => requireCard(take(word));
  const number = (min = 1, max = 65535) => {
    const token = tokens[pos++];
    requireCard(token && /^\d+$/.test(token[0]) && +token[0] >= min && +token[0] <= max,
      "Número fuera de rango o ausente");
    return {start:token.index, text:token[0], width:max === 99 ? 7 : 16};
  };
  const label = () => {
    need("(");
    const value = number();
    need(")");
    return value;
  };
  const own = peek() === "(" ? label() : zero(16);
  const intro = take("PLEASE") ? (take("DO") ? 2 : 1) : take("DO") ? 0 : -1;
  requireCard(intro >= 0);
  const negative = take("NOT") || take("N'T");
  const chance = take("%") ? number(1,99) : null;
  const prefix = bits(intro,2) + Number(negative) + Number(!!chance);
  const rows = [];
  function emit(op, ...parts) {
    let row = "";
    const fields = [];
    for (const part of [...(typeof op === "string"
      ? [zero(16),op,zero(5)] : [own,prefix,bits(op,5)]), ...parts]) {
      if (typeof part === "string") row += part;
      else {
        fields.push({...part, column:row.length});
        row += bits(+part.text,part.width);
      }
    }
    requireCard(row.length <= 80);
    rows.push({bits:row.padEnd(80,"0"),fields,lineNumber});
  }

  // Parse only explicit grouping. Never guess precedence or silently skip text.
  function primary(depth) {
    requireCard(depth < 48, "Expresión demasiado profunda");
    const token = peek();
    if (token === "'" || token === '"') {
      pos++;
      const child = expression(depth+1);
      need(token);
      return child;
    }
    const type = "#.:,;".indexOf(token);
    requireCard(type >= 0);
    pos++;
    const unary = ["&","V","?"].indexOf(peek());
    if (unary >= 0) pos++;
    const id = number(type ? 1 : 0);
    let node = {type,id};
    if (type >= 3) {
      need("SUB");
      const indices = [primary(depth+1)];
      while (["#", ".", ":"].includes(peek())) indices.push(primary(depth+1));
      node = {op:type+3,id,indices};
    }
    return unary < 0 ? node : {op:3+unary,a:node};
  }
  function expression(depth = 0) {
    const a = primary(depth);
    const op = take("$") ? 1 : take("~") ? 2 : 0;
    return op ? {op,a,b:primary(depth)} : a;
  }

  // 1100 expression, 1101 list/index, 1110 probability. The opcode
  // columns are empty on control rows. Emit pending children A before B.
  function tree(op, destination, root) {
    const node = root.op ? root : {op:0,a:root};
    const pending = [];
    function operand(child) {
      if (!child) return [zero(18)];
      if (child.op) {
        pending.push(child);
        return ["11"+zero(16)];
      }
      return [bits(child.type,2),child.id];
    }
    const indices = node.indices;
    const a = indices ? ["00",node.id] : operand(node.a);
    const b = operand(indices ? indices[0] : node.b);
    emit(op,destination,bits(node.op,3),...a,...b);
    for (const child of pending) tree("1100",zero(16),child);
    if (indices) {
      // Explicit dimension count for SUB, including rank one.
      emit("1101",bits(indices.length,16));
      for (const index of indices.slice(1)) tree("1101",zero(16),index);
    }
  }
  const type = ".:,;".indexOf(peek());
  if (type >= 0) {
    pos++;
    const dest = number();
    const indices = [];
    if (take("SUB")) {
      requireCard(type >= 2);
      do indices.push(primary(0)); while (peek() !== "<-");
    }
    need("<-");
    const op = 14 + type + (type >= 2 && !indices.length ? 2 : 0);
    const value = expression();
    if (indices.length === 1 && !indices[0].op && !value.op) {
      emit(op,dest,"000",bits(indices[0].type,2),indices[0].id,bits(value.type,2),value.id);
    } else if (indices.length) {
      emit(op,dest,"001",bits(indices.length,16));
      for (const index of indices) tree("1101",zero(16),index);
      tree("1100",zero(16),value);
    } else if (type >= 2) {
      const dims = [value];
      while (take("BY")) dims.push(expression());
      emit(op,dest,bits(dims.length,16));
      for (const dim of dims) tree("1101",zero(16),dim);
    } else tree(op,dest,value);
  } else if (take("READ")) {
    need("OUT");
    const items = [];
    do {
      const kind = "#.:,;".indexOf(peek());
      requireCard(kind >= 0);
      pos++;
      items.push([bits(kind,3),number(kind ? 1 : 0)]);
    } while (take("+"));
    for (let i=0;i<items.length;i+=2)
      emit(i ? "1101" : 11, String(+(i+2<items.length)),String(+(i+1<items.length)),
        ...items[i],...(items[i+1] || []));
  } else if (take("GIVE")) { need("UP"); emit(12); }
  else if (take("ABSTAIN")) { need("FROM"); emit(8,label()); }
  else if (take("REINSTATE")) emit(9,label());
  else if (take("COME")) { need("FROM"); emit(13,label()); }
  else if (peek() === "(") { const target = label(); need("NEXT"); emit(1,target); }
  else throw new Error(/NEXT/.test(line) ? "NEXT calculado sin soporte en Wasm" :
    "Texto sin representación mecánica. Se conserva en la terminal");
  requireCard(pos === tokens.length);
  // Small transfers have spare space. Never append to NEXT or GIVE UP.
  if (chance) {
    if ([1,8,9,12,13].includes(parseInt(rows[0].bits.slice(20,25),2))) {
      rows[0].fields.push({...chance,column:73});
      rows[0].bits = rows[0].bits.slice(0,73)+bits(+chance.text,7);
    } else emit("1110",chance);
  }
  return rows;
}

export function encode(source) {
  const rows = [];
  source.split("\n").forEach((line,i) => {
    if (!line.trim()) return;
    try {
      for (const row of instruction(line,i)) rows.push(row);
    } catch (error) { throw new Error("Línea "+(i+1)+" · "+error.message); }
  });
  return {version,source,rows};
}

export function decode(deck) {
  requireCard(deck.version === version,"Versión R80 desconocida");
  const original = encode(deck.source);
  requireCard(original.rows.length === deck.rows.length);
  const lines = deck.source.split("\n");
  const changes = [];
  original.rows.forEach(({fields,lineNumber},i) => {
    const row = deck.rows[i].bits;
    requireCard(/^[01]{80}$/.test(row));
    for (const field of fields) {
      const {column,width,text} = field;
      const value = parseInt(row.slice(column,column+width),2);
      if (value !== +text) changes.push({...field,lineNumber,value});
    }
  });
  for (const {lineNumber:i,start,text,value} of changes.sort((a,b)=>b.start-a.start))
    lines[i] = lines[i].slice(0,start)+value+lines[i].slice(start+text.length);
  const result = lines.join("\n");
  const check = encode(result);
  requireCard(check.rows.length === deck.rows.length &&
    check.rows.every((row,i)=>row.bits === deck.rows[i].bits),
    "Campo estructural. Edita el texto en la terminal");
  return result;
}
