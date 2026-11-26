// Runs tests/regressions.json against the browser port, the same cases test_regressions.py runs on Python.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const read = (p) => JSON.parse(readFileSync(path.join(root, p), "utf8"));
const { Receptionist } = createRequire(import.meta.url)(path.join(root, "web", "logic.js"));

const rules = read("receptionist/data/rules.json");
const sample = read("receptionist/data/sample_config.json");
const CASES = read("tests/regressions.json");
const CONFIGS = read("tests/callers.json").configs;

const expand = (turns) => turns.flatMap((t) => (t === "$INTAKE" ? CASES.intake : [t]));
const make = (name) => {
  const cfg = CONFIGS[name || "sample"];
  return new Receptionist(cfg === "SAMPLE" ? sample : cfg, rules);
};

function check(r, replies, exp) {
  const s = r.summary();
  for (const key of ["caller_name", "phone", "address", "requested_slot", "outcome", "safety_flag", "urgent", "status", "issue"]) {
    if (key in exp) assert.equal(s[key], exp[key], key);
  }
  if ("notes_len" in exp) assert.equal(s.notes.length, exp.notes_len);
  if ("unanswered_len" in exp) assert.equal(s.unanswered_questions.length, exp.unanswered_len);
  if ("kinds_include" in exp) assert.ok(s.issue_kinds.includes(exp.kinds_include));
  for (const [idx, text] of exp.reply_contains || []) assert.ok(replies[idx].includes(text), replies[idx]);
  if ("last_reply_contains" in exp) assert.ok(replies[replies.length - 1].includes(exp.last_reply_contains), replies[replies.length - 1]);
}

for (const c of CASES.cases) {
  test("regression: " + c.id, () => {
    const r = make(c.config);
    const replies = [r.start(), ...expand(c.turns).map((t) => r.reply(t))];
    if (c.hangup) r.hangup();
    check(r, replies, c.expect);
  });
}
for (const text of CASES.safety_yes) {
  test("emergency flagged: " + text, () => {
    const r = make(null);
    r.start();
    assert.ok(r.reply(text).includes("emergency number"));
    assert.equal(r.summary().safety_flag, true);
  });
}
for (const text of CASES.safety_no) {
  test("harmless not flagged: " + text, () => {
    const r = make(null);
    r.start();
    r.reply(text);
    assert.equal(r.summary().safety_flag, false);
  });
}
test("emergency mid call", () => {
  const f = CASES.safety_follow_up;
  const r = make(null);
  const replies = [r.start(), ...f.turns.map((t) => r.reply(t))];
  check(r, replies, f.expect);
});
