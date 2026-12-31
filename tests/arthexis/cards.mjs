import assert from "node:assert/strict";
import {encode,decode,structure} from "../../arthexis/intercal_ui/cards.js";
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
