// SPDX-License-Identifier: GPL-2.0-or-later
// Source-backed R80. Field edits
// are decoded against the original spans and checked by re-encoding.
export const legacyVersion = "R80-F55/2";
export const balancedVersion = "R80-F55/3";
const version = legacyVersion; // source-backed logical codec
const opcode = new Map([[1,21],[8,1],[9,26],[11,8],[12,16],[13,13],
  [14,14],[15,11],[16,4],[17,19],[18,2],[19,25]]);
const inverseOpcode = new Map([...opcode].map(([logical,physical])=>[physical,logical]));
const mod = (n,m) => ((n%m)+m)%m;
function layout(format) {
  requireCard(format===legacyVersion || format===balancedVersion,"Versión R80 desconocida");
  return format===balancedVersion;
}
export function rawVersion(raw) {
  const format = raw ? (raw.version===undefined ? legacyVersion : raw.version) : balancedVersion;
  layout(format);
  return format;
}
// r is the row within the physical card, not the source line number.
export function physicalColumn(column,index,format=balancedVersion) {
  return layout(format) ? mod(11*column+43*(index%12),80) : column;
}
export function logicalColumn(column,index,format=balancedVersion) {
  return layout(format) ? mod(51*(column-43*(index%12)),80) : column;
}
function rotate(text,k) {
  const n = mod(k,text.length);
  return text.slice(n)+text.slice(0,n);
}
export function physicalRow(row,index,format=balancedVersion) {
  const value = row?.bits ?? blank;
  if (!layout(format)) return value;
  let logical = value;
  if (row?.head) {
    const code = opcode.get(parseInt(value.slice(20,25),2));
    requireCard(code!==undefined,"Código R80 desconocido");
    logical = value.slice(0,20)+rotate(bits(code,5),index%12)+value.slice(25);
  }
  const physical = Array(80);
  for (let c=0;c<80;c++) physical[physicalColumn(c,index,format)] = logical[c];
  return physical.join("");
}
export const physicalRows = (deck,format=balancedVersion) =>
  deck.rows.map((row,index)=>physicalRow(row,index,format));
// Undo only the permutation and codebook. Invalid opcodes never become a
// legal instruction by guessing; keep the original physical row as evidence.
export function logicalRow(physical,index,template,format=balancedVersion) {
  requireCard(/^[01]{80}$/.test(physical));
  if (!layout(format)) return {bits:physical,invalidOpcode:false};
  let word = Array.from({length:80},(_,c)=>physical[physicalColumn(c,index,format)]).join("");
  let invalidOpcode = false;
  if (template?.head) {
    const code = inverseOpcode.get(parseInt(rotate(word.slice(20,25),-(index%12)),2));
    invalidOpcode = code===undefined;
    word = word.slice(0,20)+(invalidOpcode ? template.bits.slice(20,25) : bits(code,5))+word.slice(25);
  }
  return {bits:word,invalidOpcode};
}
export function fieldColumns(field,index,format) {
  return Array.from({length:field.width},(_,i)=>physicalColumn(field.column+i,index,format));
}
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
    return {min,max,start:token.index, text:token[0], width:max === 99 ? 7 : 16};
  };
  const label = () => {
    need("(");
    const value = number();
    need(")");
    return value;
  };
  const own = peek() === "(" ? label() : zero(16);
  const introStart = tokens[pos]?.index;
  const intro = take("PLEASE") ? (take("DO") ? 2 : 1) : take("DO") ? 0 : -1;
  requireCard(intro >= 0);
  const negative = take("NOT") || take("N'T");
  const prefixEnd = tokens[pos-1].index + tokens[pos-1][0].length;
  const chance = take("%") ? number(1,99) : null;
  const prefix = bits(intro,2) + Number(negative) + Number(!!chance);
  const bodyStart = tokens[pos]?.index;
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
    const blocks = [];
    if (typeof op === "string") {
      blocks.push({column:16,width:4,name:"Continuación"});
    } else {
      const start = tokens[0].index;
      blocks.push({column:0,width:16,name:"Etiqueta",min:0,max:65535,
        replace:n => line.slice(0,start)+(n ? "("+n+") " : "")+line.slice(introStart)});
      const options = {};
      const suffix = negative && line.slice(prefixEnd-3,prefixEnd) === "N'T" ? "N'T" : " NOT";
      for (const [i,word] of ["DO","PLEASE","PLEASE DO"].entries()) {
        for (const n of [0,1]) options[i*4+n*2+Number(!!chance)] =
          word+(n ? suffix : "");
      }
      blocks.push({column:16,width:4,name:"Inicio y abstención",options,
        replace:n => line.slice(0,introStart)+options[n]+" "+line.slice(prefixEnd).trimStart()});
      const commands = {1:"NEXT",8:"ABSTAIN FROM",9:"REINSTATE",13:"COME FROM"};
      const optionsByShape = commands[op] ? commands :
        op >= 14 ? {[op & ~1]:op<16?"Escalar 16":op<18?"Elemento 16":"Dimensionar 16", [op|1]:op<16?"Escalar 32":op<18?"Elemento 32":"Dimensionar 32"} :
        {[op]:op===11?"READ OUT":"GIVE UP"};
      blocks.push({column:20,width:5,name:"Instrucción",options:optionsByShape,
        replace:n => {
          if (commands[op]) {
            const target = line.slice(bodyStart).match(/\([^)]*\)/)[0];
            return line.slice(0,bodyStart)+(n===1 ? target+" NEXT" : commands[n]+" "+target);
          }
          return line.slice(0,bodyStart)+".:,;,;"[n-14]+line.slice(bodyStart+1);
        }});
    }
    for (const field of fields) {
      if (field.column === 0) continue;
      blocks.push(numericBlock(field,line));
    }
    if (op === 11 || (op === "1101" && parts[0].length === 1))
      blocks.push({column:25,width:2,name:"Longitud de lista"});
    if ((op === "1101" && parts.length === 1) || op === 18 || op === 19)
      blocks.push({column:op === "1101" ? 25 : 41,width:16,name:"Dimensiones"});
    if (op === 16 || op === 17) {
      blocks.push({column:41,width:3,name:"Modo de índice"});
      if (parts[1] === "001") blocks.push({column:44,width:16,name:"Dimensiones"});
    }
    rows.push({bits:row.padEnd(80,"0"),fields,lineNumber,blocks});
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
    const tagStart = tokens[pos-1].index;
    const unaryStart = tokens[pos]?.index;
    const unary = ["&","V","?"].indexOf(peek());
    if (unary >= 0) pos++;
    const id = number(type ? 1 : 0);
    if (type < 3) id.tagStart = tagStart;
    let node = {type,id};
    if (type >= 3) {
      need("SUB");
      const indices = [primary(depth+1)];
      while (["#", ".", ":"].includes(peek())) indices.push(primary(depth+1));
      node = {op:type+3,id,indices,at:tagStart};
    }
    return unary < 0 ? node : {op:3+unary,a:node,at:unaryStart};
  }
  function expression(depth = 0) {
    const a = primary(depth);
    const at = tokens[pos]?.index;
    const op = take("$") ? 1 : take("~") ? 2 : 0;
    return op ? {op,a,b:primary(depth),at} : a;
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
    const blocks = rows.at(-1).blocks;
    const options = node.op === 0 ? {0:"Copia"} : node.op <= 2 ?
      {1:"MINGLE",2:"SELECT"} : node.op <= 5 ?
      {3:"AND",4:"OR",5:"XOR"} : {6:"SUB 16",7:"SUB 32"};
    blocks.push({column:41,width:3,name:"Operador",options,
      replace:n => line.slice(0,node.at)+" $~&V?,;"[n]+line.slice(node.at+1)});
    if (indices) Object.assign(blocks.find(b=>b.column===46),{column:44,width:18,name:"Arreglo"});
    if (a[0].startsWith("11")) blocks.push({column:44,width:18,name:"A · subexpresión"});
    if (b[0].startsWith("11")) blocks.push({column:62,width:18,name:"B · subexpresión"});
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
      const tagStart = tokens[pos-1].index;
      items.push([bits(kind,3),{...number(kind ? 1 : 0),tagStart,list:true}]);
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
      rows[0].blocks.push(numericBlock({...chance,column:73},line));
      rows[0].fields.push({...chance,column:73});
      rows[0].bits = rows[0].bits.slice(0,73)+bits(+chance.text,7);
    } else emit("1110",chance);
  }
  rows[0].head = {bodyStart, label: Number(own.text || 0)};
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
  if (changes.length) validateLabels(original,check);
  requireCard(check.rows.length === deck.rows.length &&
    check.rows.every((row,i)=>row.bits === deck.rows[i].bits),
    "Campo estructural. Edita el texto en la terminal");
  return result;
}

function numericBlock(field,line) {
  const {column,width,min,max,start,text,tagStart,list} = field;
  const tags = tagStart === undefined ? "" : list ? "#.:,;" : "#.:";
  const extra = tags ? (list ? 3 : 2) : 0;
  const name = width === 7 ? "Porcentaje" : tags ? "Operando" : "Identificador";
  return {column:column-extra,width:width+extra,name,min,max,tags,
    replace:n => {
      const value = n % 65536;
      const head = tags ? line.slice(0,tagStart)+tags[Math.floor(n/65536)]+
        line.slice(tagStart+1,start) : line.slice(0,start);
      return head+value+line.slice(start+text.length);
    }};
}

// A field can change only its own bits. Re-parse the proposed source before
// committing, including all continuation headers and neighbouring rows.
export function editField(deck,index,column,value) {
  const row = deck.rows[index];
  const field = blockAt(row,column);
  requireCard(deck.version === version && field?.replace,"Campo fijo. Edita el texto.");
  const {width,options,max,tags} = field;
  const replacement = bits(value,width);
  requireCard(tags || max === undefined || value <= max, "Número fuera de rango");
  if (options) requireCard(Object.hasOwn(options,value),"Opción incompatible");
  else {
    const tag = Math.floor(value/65536);
    const min = tags ? Number(tag !== 0) : field.min;
    requireCard((!tags || tag < tags.length) && value%65536 >= min && value%65536 <= max,
      "Número fuera de rango");
  }
  const expected = row.bits.slice(0,field.column)+replacement+row.bits.slice(field.column+width);
  if (expected === row.bits) return deck.source;
  const lines = deck.source.split("\n");
  lines[row.lineNumber] = field.replace(value);
  const source = lines.join("\n");
  const check = encode(source);
  validateLabels(deck,check);
  requireCard(check.rows.length === deck.rows.length && check.rows.every((r,i)=>
    r.bits === (i===index ? expected : deck.rows[i].bits)), "Cambio incompatible con la estructura");
  return source;
}

export function blockAt(row,column) {
  return row?.blocks.find(b=>column >= b.column && column < b.column+b.width);
}

// Track literal destinations by value, independently of physical row offsets.
// Existing unresolved targets may belong to the library. Never bind them
// locally or introduce another unresolved reference through a card edit.
function labelState(deck) {
  const labels = new Set(), references = new Map();
  for (const {head,bits} of deck.rows) {
    if (!head) continue;
    if (head.label) {
      requireCard(!labels.has(head.label),
        "Etiqueta repetida ("+head.label+"). Edita el texto en la terminal.");
      labels.add(head.label);
    }
    if ([1,8,9,13].includes(parseInt(bits.slice(20,25),2))) {
      const target = parseInt(bits.slice(25,41),2);
      references.set(target,(references.get(target) || 0)+1);
    }
  }
  return {labels,references};
}

function validateLabels(before,after) {
  const old = labelState(before), next = labelState(after);
  const hint = ". Para cambiar referencias, edita el texto en la terminal.";
  for (const [target,count] of next.references) {
    if (next.labels.has(target)) {
      requireCard(old.labels.has(target) || !old.references.has(target),
        "Esta etiqueta cambiaría una referencia existente ("+target+")"+hint);
    } else {
      requireCard(!old.labels.has(target),"Etiqueta todavía referenciada ("+target+")"+hint);
      requireCard(count <= (old.references.get(target) || 0),
        "Destino sin etiqueta local ("+target+")"+hint);
    }
  }
}

// Structural edits operate on source instructions, never physical rows.
// A replacement keeps the original label, spelling and qualifiers verbatim.
export function structure(deck, line, action, input = "") {
  requireCard(deck.version === version && !/[\r\n]/.test(input), "Usa una sola instrucción");
  const lines = deck.source.split("\n");
  const anchor = deck.rows.find(row => row.lineNumber === line && row.head);
  requireCard(anchor && ["before","after","replace","delete"].includes(action));
  const original = lines[line];
  const index = action === "after" ? line+1 : line;
  const insert = action === "before" || action === "after";
  const remove = action === "delete";
  const next = insert ? input : original.slice(0,anchor.head.bodyStart)+input;
  if (!remove) {
    requireCard(input.trim(), "Falta la instrucción");
    const [candidate] = instruction(next,index);
    requireCard(insert || candidate.head.bodyStart === anchor.head.bodyStart,
      "Conserva el inicio y escribe sólo la operación");
  }
  lines.splice(index,insert ? 0 : 1,...(remove ? [] : [next]));
  const result = encode(lines.join("\n"));
  const heads = result.rows.filter(row=>row.head);
  requireCard(heads.length,"Conserva al menos una instrucción");
  validateLabels(deck,result);
  requireCard(decode(result) === result.source);
  const focus = heads.find(row=>row.lineNumber>=index) || heads.at(-1);
  return {source:result.source, row:result.rows.indexOf(focus), count:result.rows.length,
    before:insert ? "" : original, after:remove ? "" : next};
}

// Physical edits are lossless. A source projection is available only when
// every changed bit is accounted for by a supported field and re-encodes.
export const blank = "0".repeat(80);
function inspect(base, rows, format=legacyVersion) {
  layout(format);
  let deck = encode(base);
  const errors = [];
  for (let i=0;i<rows.length;i++) {
    const template = deck.rows[i];
    const expected = physicalRow(template,i,format);
    const {bits:wanted,invalidOpcode} = logicalRow(rows[i],i,template,format);
    const original = template?.bits ?? blank;
    const physicalErrorColumn = field => {
      const candidates = fieldColumns(field,i,format);
      return (candidates.find(col=>expected[col]!==rows[i][col]) ?? candidates[0])+1;
    };
    if (invalidOpcode) errors.push({index:i,column:physicalErrorColumn({column:20,width:5}),
      field:"Instrucción",message:"Código de operación R80 inválido"});

    for (let j=0;j<80;j++) {
      if (original[j]===wanted[j]) continue;
      const field = blockAt(deck.rows[i],j);
      try {
        requireCard(field?.replace,"Sin traducción mecánica segura");
        const value = parseInt(wanted.slice(field.column,field.column+field.width),2);
        deck = encode(editField(deck,i,j,value));
      } catch (error) {
        errors.push({index:i,column:physicalErrorColumn(field ?? {column:j,width:1}),
          field:field?.name || "Reserva",message:error.message});
      }
      if (field) j = field.column+field.width-1;
    }
  }
  for (let i=rows.length;i<deck.rows.length;i++)
    errors.push({index:i,field:"Fila ausente",message:"Faltan perforaciones de la instrucción"});
  return {deck,errors};
}

function position({index,column,field}) {
  return "Tarjeta "+(1+Math.floor(index/12))+" · fila "+(index%12+1)+
    (column ? " · columna "+column : "")+" · "+field;
}

export function project(base, rows, draft, format=legacyVersion) {
  const {deck,errors} = inspect(base,rows,format);
  if (draft) {
    const {index,text} = draft;
    requireCard(Number.isInteger(index) && deck.rows[index]?.head &&
      typeof text==="string" && !/[\r\n\0]/.test(text));
    draft = {index,text};
    errors.unshift({index,field:"Borrador pendiente",message:"Revisa Vista previa en 1967"});
  }
  if (!errors.length && rows.length===deck.rows.length &&
      rows.every((bits,i)=>bits===physicalRow(deck.rows[i],i,format))) return {text:deck.source};
  const reason = errors.map(error=>position(error)+" · "+error.message).join("\n");
  return {raw:{base,rows,draft,version:format,reason:reason || "Estructura sin traducción inequívoca"}};
}

// Display only. Never put this partial reading in file.text or the compiler.
// A continuation belongs to one logical instruction, even across cards.
export function preview(base, rows, draft, format=legacyVersion) {
  const {deck,errors} = rows ? inspect(base,rows,format) : {deck:encode(base),errors:[]};
  if (draft) errors.unshift({index:draft.index,field:"Borrador pendiente",
    message:"Revisa Vista previa en 1967"});
  const lines = deck.source.split("\n").map(text=>[{text}]);
  const physical = [];
  const broken = new Set();
  const extra = [];
  for (const error of errors) {
    const {index} = error;
    if (physical[index]) continue; // One marker per row. Run reports every field.
    const marker = {text:"⟦R80 · "+position(error)+"⟧",error};
    physical[index] = marker;
    const row = deck.rows[index];
    if (!row) extra.push(marker);
    else {
      const line = row.lineNumber;
      if (!broken.has(line)) lines[line] = [];
      broken.add(line);
      lines[line].push(marker);
    }
  }
  deck.rows.forEach(({head,lineNumber},index)=>{
    if (broken.has(lineNumber)) return;
    if (head) {
      const crosses = deck.rows[(Math.floor(index/12)+1)*12]?.lineNumber===lineNumber;
      physical[index] = {text:lines[lineNumber][0].text,editable:!crosses};
    }
    else if (index%12===0) physical[index] = {text:"↳ Continuación de la línea "+(lineNumber+1)};
  });
  // An ending LF is a terminator. Unpunched padding contributes no source.
  if (extra.length && lines.at(-1)[0]?.text==="") lines.pop();
  return {terminal:lines.flat().concat(extra),physical};
}

// A card reading may replace exactly one complete, decodable instruction.
// Keep all other physical rows verbatim, including unrelated RAW punches.
export function editReading(base, rows, index, text, format=legacyVersion) {
  requireCard(!/[\r\n\0]/.test(text),"Usa una sola línea");
  const {deck,errors} = inspect(base,rows,format);
  const row = deck.rows[index];
  requireCard(row?.head && !errors.some(e=>deck.rows[e.index]?.lineNumber===row.lineNumber),
    "Corrige primero las perforaciones de esta instrucción");
  let end = index+1;
  while (deck.rows[end]?.lineNumber===row.lineNumber) end++;
  const count = end-index;
  requireCard(index%12+count<=12,"La instrucción continúa en otra tarjeta");
  const lines = deck.source.split("\n");
  lines[row.lineNumber] = text;
  const next = encode(lines.join("\n"));
  requireCard(next.rows.length===deck.rows.length,"Conserva "+count+" fila(s) físicas");
  validateLabels(deck,next);
  const bits = rows.slice();
  for (let i=index;i<end;i++) bits[i] = physicalRow(next.rows[i],i,format);
  return project(next.source,bits,undefined,format);
}

// Use only the selected field's bits. Replacing the full row here would
// silently erase unrelated physical punches on a partially readable deck.
export function editPunchField(base,rows,index,column,value,draft,format=legacyVersion) {
  const {deck} = inspect(base,rows,format);
  const field = blockAt(deck.rows[index],column);
  requireCard(field?.replace && rows[index],"Campo fijo");
  const source = editField(deck,index,column,value);
  const next = rows.slice();
  const expected = physicalRow(encode(source).rows[index],index,format);
  const changed = next[index].split("");
  for (const col of fieldColumns(field,index,format)) changed[col] = expected[col];
  next[index] = changed.join("");
  return project(source,next,draft,format);
}

// R80 has no skip instruction. Never fabricate instructions in gaps or
// overwrite a punch beyond the end of the backing source.
export function appendReading(base,rows,text,format=legacyVersion) {
  const {deck} = inspect(base,rows,format);
  const index = deck.rows.length;
  requireCard(rows.length>=index && (!rows[index] || rows[index]===blank),
    "Corrige las perforaciones de la siguiente fila");
  requireCard(!/[\r\n]/.test(text) && instruction(text,0).length===1);
  const source = deck.source+(deck.source && !deck.source.endsWith("\n") ? "\n" : "")+text+"\n";
  const check = encode(source);
  validateLabels(deck,check);
  const next = rows.slice();
  next[index] = physicalRow(check.rows[index],index,format);
  return project(source,next,undefined,format);
}

export function punches(rows,format=legacyVersion) {
  const balanced = layout(format);
  const padded = rows.slice();
  while (padded.length%12) padded.push(blank);
  return (balanced ? balancedVersion+"\n" : "")+padded.join("\n")+"\n";
}
