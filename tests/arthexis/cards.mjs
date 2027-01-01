import assert from "node:assert/strict";
import {encode,decode,structure} from "../../arthexis/intercal_ui/cards.js";
import {cardPosition} from "../../arthexis/intercal_ui/deck.js";
import {examples} from "../../arthexis/intercal_ui/runtime.js";

for (const s of [...Object.values(examples), "(1000) PLEASE DON'T %99 :2 <- .1$#3",
  "(65535) DO NOT .1 <- ,1 SUB #1 #2", "DO .1 <- ,2 SUB '.1~#1'",
  "DO .1 <- .&1", "DO .1 <- .V1", "DO .1 <- .?1",
  "DO READ OUT "+Array(32).fill(".1").join(" + ")]) {
  assert.equal(decode(encode(s)),s);
}
const four = "DO :1 <- '.1$#2'~'.3$#4'";
const five = "DO :1 <- \"'.1$#2'~'.3$#4'\"~#5";
for (const [s,n] of [[four,3],[five,4]]) {
  const deck = encode(s);
  assert.equal(deck.rows.length,n);
  assert.equal(decode(deck),s);
  assert.equal(deck.rows[0].bits.slice(44,46),"11");
  assert.equal(deck.rows[1].bits.slice(16,25),"110000000");
  deck.rows.pop();
  assert.throws(()=>decode(deck));
}
for (const s of ["DO GIVE UP","DO (1000) NEXT"]) {
  const deck = encode(s);
  deck.rows.push(encode(four).rows[1]);
  assert.throws(()=>decode(deck));
}
for (const s of ["(0) DO GIVE UP","DO %100 GIVE UP","DO %50 NOT GIVE UP",
  "DO .1 NEXT","DO NOTE "+"X".repeat(500),"DO .1 <- #65536"])
  assert.throws(()=>encode(s));
const deck = encode("DO .1 <- #42");
deck.rows[0].bits = deck.rows[0].bits.slice(0,61)+"1"+"0".repeat(18);
assert.equal(decode(deck),"DO .1 <- #43");
assert.throws(()=>decode({...deck,version:"old"}));

const {blockAt,editField} = await import("../../arthexis/intercal_ui/cards.js");
const edit = (line,col,n,index=0) => editField(encode(line),index,col,n);
assert.equal(edit(four,42,1),four.replace("~","$"));
assert.equal(edit(four,42,2,2),four.replace(".3$",".3~"));
assert.equal(edit(four,61,65541,1),four.replace(".1",".5"));
assert.equal(edit("DO .1 <- .&1",41,5),"DO .1 <- .?1");
assert.equal(edit("DO .1 <- #42",23,15),"DO :1 <- #42");
assert.equal(edit("DO .1 <- #42",16,6),"PLEASE NOT .1 <- #42");
assert.equal(edit("DO (12) NEXT",20,9),"DO REINSTATE (12)");
assert.equal(edit("DO READ OUT .1 + .2 + .3",45,7,1),"DO READ OUT .1 + .2 + #7");
assert.equal(edit("DO %25 .1 <- #3",25,50,1),"DO %50 .1 <- #3");
assert.equal(edit("DO .1 <- ,2 SUB #1",46,9),"DO .1 <- ,9 SUB #1");
assert.equal(blockAt(encode(four).rows[0],58).width,18);
assert.throws(()=>edit("DO GIVE UP",20,1));
assert.throws(()=>edit("DO .1 <- #0",45,65536));
assert.throws(()=>edit("(1) DO GIVE UP\nDO GIVE UP",0,1,1));
assert.throws(()=>edit(four,16,0,1));

const src = "DO GIVE UP\n".repeat(11)+"DO (1000) NEXT\n(1000) PLEASE DON'T %25 .1 <- #42\nDO GIVE UP\n";
const base = encode(src);
const add = structure(base,12,"before",four);
assert.equal(add.row,12);
assert.equal(add.count,base.rows.length+3);
assert.equal(add.source,src.replace("(1000) PLEASE",four+"\n(1000) PLEASE"));
assert.equal(structure(encode(add.source),12,"delete").source,src);
assert.equal(structure(base,12,"replace","READ OUT #9").source,
  src.replace(".1 <- #42","READ OUT #9"));
assert.throws(()=>structure(base,12,"delete"),/referenciada/);
assert.throws(()=>structure(base,12,"after","(1000) DO GIVE UP"),/repetida/);
assert.throws(()=>structure(base,12,"replace","NOT GIVE UP"));
assert.throws(()=>structure(base,12,"replace","READ OUT #65536"));
assert.throws(()=>structure(base,12,"before","DO NOTE MORE"));
assert.throws(()=>structure(base,12,"after","DO GIVE UP\nDO GIVE UP"));
assert.throws(()=>structure(encode("DO (1) NEXT"),0,"after","(1) DO GIVE UP"));
assert.equal(structure(encode("DO GIVE UP"),0,"after","DO GIVE UP").source,"DO GIVE UP\nDO GIVE UP");
assert.equal(base.source,src);

for (const command of ["(1) NEXT","REINSTATE (1)","COME FROM (1)","ABSTAIN FROM (1)"]) {
  const source = "DO "+command+"\n(1) DO GIVE UP";
  const pair = encode(source);
  assert.throws(()=>editField(pair,1,15,0),/referenciada/);
  assert.throws(()=>editField(pair,1,15,2),/referenciada/);
  assert.throws(()=>editField(pair,0,40,2),/sin etiqueta/);
  assert.throws(()=>structure(pair,1,"delete"),/referenciada/);
  assert.equal(decode(pair),source);
  const external = encode(source.replace("(1) DO","DO"));
  assert.throws(()=>editField(external,1,15,1),/referencia existente/);
  assert.throws(()=>structure(external,1,"after","(1) DO GIVE UP"),/referencia existente/);
}
const library = encode("DO (1000) NEXT\nDO GIVE UP");
assert.throws(()=>editField(library,1,15,1000),/referencia existente/);
assert.equal(editField(library,1,15,17),"DO (1000) NEXT\n(17) DO GIVE UP");
assert.equal(edit("(1) DO GIVE UP",15,0),"DO GIVE UP");
assert.equal(edit("DO (1) NEXT\n(1) DO GIVE UP\n(2) DO GIVE UP",40,2),
  "DO (2) NEXT\n(1) DO GIVE UP\n(2) DO GIVE UP");
assert.throws(()=>structure(library,0,"replace","(42) NEXT"),/sin etiqueta/);
assert.throws(()=>structure(library,1,"before","DO REINSTATE (1000)"),/sin etiqueta/);

const {blank,project,preview,editReading,appendReading,editPunchField} =
  await import("../../arthexis/intercal_ui/cards.js");
const physical = text => encode(text).rows.map(r=>r.bits);
const flip = (row,col) => row.slice(0,col)+(row[col]==="0"?"1":"0")+row.slice(col+1);
const hola = examples.Hola;
const punched = physical(hola);
assert.equal(punched.length,10);
punched.push(blank,flip(blank,8),flip(blank,8));
const mixed = preview(hola,punched);
assert.deepEqual(mixed.terminal.slice(0,-2).map(e=>e.text),hola.trimEnd().split("\n"));
assert.deepEqual(mixed.terminal.slice(-2).map(e=>e.text),[
  "⟦R80 · Tarjeta 1 · fila 12 · columna 9 · Reserva⟧",
  "⟦R80 · Tarjeta 2 · fila 1 · columna 9 · Reserva⟧"]);
assert.equal(mixed.physical[10],undefined);
assert.equal(project(hola,punched).text,undefined);
const interleaved = "DO .1 <- #42\n\n(12) PLEASE DON'T .2 <- #3\nDO GIVE UP\n";
const holes = physical(interleaved);
holes[1] = flip(flip(holes[1],78),79);
holes[0] = flip(holes[0],61);
const reading = preview(interleaved,holes);
assert.equal(reading.terminal[0].text,"DO .1 <- #43");
assert.equal(reading.terminal[1].text,"");
assert.equal(reading.terminal[2].error.index,1);
assert.equal(reading.terminal[3].text,"DO GIVE UP");
assert.equal(reading.terminal.length,5);
const changed = editReading(interleaved,holes,0,"DO .1 <- #7").raw;
assert.deepEqual(changed.rows.slice(1),holes.slice(1));
assert.equal(preview(changed.base,changed.rows).terminal[0].text,"DO .1 <- #7");
assert.equal(editPunchField(changed.base,changed.rows,0,61,9).raw.rows[1],holes[1]);
assert.throws(()=>editReading(interleaved,holes,0,four));
assert.throws(()=>editReading(interleaved,holes,0,"DO GIVE UP\nDO GIVE UP"));
const pairSource = "DO (1) NEXT\n(1) DO GIVE UP";
assert.throws(()=>editReading(pairSource,physical(pairSource),1,"DO GIVE UP"),/referenciada/);
const split = "DO GIVE UP\n".repeat(11)+four+"\nDO GIVE UP";
const parts = physical(split);
assert.match(preview(split,parts).physical[12].text,/Continuación/);
assert.throws(()=>editReading(split,parts,11,four),/otra tarjeta/);
parts[12] = flip(parts[12],8);
assert.equal(preview(split,parts).terminal[11].error.index,12);
assert.equal(preview(split,parts).terminal[12].text,"DO GIVE UP");
assert.equal(appendReading("",[],"DO GIVE UP").text,"DO GIVE UP\n");
assert.throws(()=>appendReading("",[flip(blank,2)],"DO GIVE UP"));
const draft = {index:0,text:"DO .1 <-"};
assert.deepEqual(project(hola,physical(hola),draft).raw.draft,draft);
assert.throws(()=>project(hola,physical(hola),{...draft,index:1}));
assert.throws(()=>project(hola,physical(hola),{...draft,text:"x\ny"}));

// Coordinates are card-relative and one-based; inactive highlights have no label.
assert.equal(cardPosition(-1),"");
assert.equal(cardPosition(0),"Columna 1 · Renglón 1");
assert.equal(cardPosition(79),"Columna 80 · Renglón 1");
assert.equal(cardPosition(80),"Columna 1 · Renglón 2");
assert.equal(cardPosition(959),"Columna 80 · Renglón 12");

import {balancedVersion,legacyVersion,physicalColumn,logicalColumn,physicalRows,physicalRow,
  logicalRow,fieldColumns,rawVersion,punches} from "../../arthexis/intercal_ui/cards.js";

for (let r=0;r<12;r++) {
  const mapped = Array.from({length:80},(_,c)=>physicalColumn(c,r));
  assert.equal(new Set(mapped).size,80);
  for (let c=0;c<80;c++) assert.equal(logicalColumn(mapped[c],r),c);
  assert.equal(physicalRow(undefined,r),blank);
}
// Stable source semantics across layouts, including control rows.
for (const source of [...Object.values(examples),four,five,
    "DO (1) NEXT\nDO ABSTAIN FROM (1)\nDO REINSTATE (1)\nDO READ OUT #1\nDO GIVE UP\nDO COME FROM (1)\nDO .1 <- #1\nDO :1 <- #1\nDO ,1 SUB #1 <- #1\nDO ;1 SUB #1 <- #1\nDO ,1 <- #1\nDO ;1 <- #1"]) {
  const deck = encode(source);
  const rows = physicalRows(deck);
  assert.equal(project(source,rows,undefined,balancedVersion).text,source);
  rows.forEach((bits,index)=>{
    const decoded = logicalRow(bits,index,deck.rows[index]);
    assert.equal(decoded.bits,deck.rows[index].bits);
    assert.equal(decoded.invalidOpcode,false);
    if (deck.rows[index].head) {
      for (const col of fieldColumns({column:20,width:5},index,balancedVersion)) {
        const bad = flip(bits,col);
        const decoded = logicalRow(bad,index,deck.rows[index]);
        assert.equal(decoded.invalidOpcode,true);
        const changed = rows.slice();changed[index]=bad;
        const raw = project(source,changed,undefined,balancedVersion).raw;
        assert.equal(raw.version,balancedVersion);
        assert.deepEqual(raw.rows,changed);
        assert.match(raw.reason,/Código de operación R80 inválido/);
      }
    }
  });
}
// Deliberately invalid blank padding and a field change must preserve other raw rows.
const distributedSource = "DO .1 <- #42\nDO GIVE UP";
const distributed = encode(distributedSource);
const physicalDeck = physicalRows(distributed);
const padded = [...physicalDeck,flip(blank,8)];
const numericColumn = 61;
const raw3 = project(distributedSource,padded,undefined,balancedVersion).raw;
assert.equal(raw3.version,balancedVersion);
assert.match(raw3.reason,/fila 3 · columna 9/);
const modified = editPunchField(distributedSource,padded,0,numericColumn,43,undefined,balancedVersion).raw;
assert.equal(modified.rows[2],padded[2]);
assert.equal(preview(modified.base,modified.rows,undefined,balancedVersion).terminal[0].text,"DO .1 <- #43");
const reading3 = editReading(distributedSource,padded,0,"DO .1 <- #45",balancedVersion).raw;
assert.equal(reading3.rows[2],padded[2]);
const fixed = editPunchField(distributedSource,
  [flip(physicalDeck[0],physicalColumn(20,0)),physicalDeck[1]],0,20,14,undefined,balancedVersion);
assert.equal(fixed.text,distributedSource);
const extended = appendReading("DO GIVE UP",physicalRows(encode("DO GIVE UP")),"DO .1 <- #1",balancedVersion);
assert.equal(extended.text,"DO GIVE UP\nDO .1 <- #1\n");
assert.equal(rawVersion({rows:padded}),legacyVersion);
assert.equal(rawVersion(raw3),balancedVersion);
assert.throws(()=>rawVersion({version:"unknown"}));
assert.equal(punches(physicalDeck,balancedVersion).split("\n")[0],balancedVersion);
assert.equal(punches(physicalDeck,legacyVersion).split("\n")[0],physicalDeck[0]);

// Geometry measured over the three real sample programs and physical cards.
function geometry(format) {
  let holes=0, adjacent=0, square=0, run=0;
  for (const source of Object.values(examples)) {
    const rows = physicalRows(encode(source),format);
    for (let start=0;start<rows.length;start+=12) {
      const card=rows.slice(start,start+12), streak=Array(80).fill(0);
      for (let r=0;r<card.length;r++) for (let c=0;c<80;c++) {
        const yes=card[r][c]==="1";holes+=Number(yes);
        streak[c]=yes?streak[c]+1:0;run=Math.max(run,streak[c]);
        const up=r>0 && card[r-1][c]==="1", left=c>0 && card[r][c-1]==="1";
        if (yes) {adjacent+=Number(up)+Number(left);square+=Number(up&&left&&card[r-1][c-1]==="1");}
      }
    }
  }
  return {holes,adjacent,square,run};
}
assert.deepEqual(geometry(legacyVersion),{holes:173,adjacent:126,square:12,run:12});
assert.deepEqual(geometry(balancedVersion),{holes:143,adjacent:11,square:0,run:2});

// The persistence boundary version-gates new raw records and preserves old ones.
function memoryStorage() {
  const values = new Map();
  return {getItem:k=>values.get(k) ?? null,setItem:(k,v)=>values.set(k,String(v)),removeItem:k=>values.delete(k)};
}
globalThis.localStorage = memoryStorage();
globalThis.sessionStorage = memoryStorage();
globalThis.window = new EventTarget();
globalThis.document = new EventTarget();
const storage = await import("../../arthexis/intercal_ui/programs.js");
const file = {id:"balanced-test",name:"Distribuida.i",text:"",raw:raw3};
storage.verify([file]);
assert.equal(file.raw.version,balancedVersion);
assert.deepEqual(file.raw.rows,padded);
storage.save("hola","",file.raw);
let saved = JSON.parse(localStorage.getItem("intercal.programs.v1"));
assert.equal(saved.version,2);
assert.deepEqual(saved.files[0].raw.rows,padded);
const oldRows = [...encode(distributedSource).rows.map(r=>r.bits),flip(blank,8)];
const legacyRaw = project(distributedSource,oldRows).raw;
delete legacyRaw.version;
const oldFile = {id:"old-test",name:"Anterior.i",text:"",raw:legacyRaw};
storage.verify([oldFile]);
assert.equal(oldFile.raw.version,legacyVersion);
assert.deepEqual(oldFile.raw.rows,oldRows);
storage.save("hola","",oldFile.raw);
saved = JSON.parse(localStorage.getItem("intercal.programs.v1"));
assert.equal(saved.version,1);
assert.deepEqual(saved.files[0].raw.rows,oldRows);
assert.throws(()=>storage.verify([{...file,raw:{...file.raw,version:"R80-F55/999"}}]));
