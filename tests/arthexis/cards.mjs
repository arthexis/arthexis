import assert from "node:assert/strict";
import {encode,decode} from "../../arthexis/intercal_ui/cards.js";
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
