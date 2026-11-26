// Checks the browser port (web/logic.js) against the transcripts frozen from the Python logic.
// Run: node --test tests/js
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
const callers = read("tests/callers.json");
const golden = read("tests/golden.json");

for (const c of callers.callers) {
  test("browser port matches Python for " + c.id, () => {
    const cfg = callers.configs[c.config] === "SAMPLE" ? sample : callers.configs[c.config];
    const r = new Receptionist(cfg, rules);
    const replies = [r.start(), ...c.turns.map((t) => r.reply(t))];
    assert.deepEqual(replies, golden[c.id].replies);
    assert.deepEqual(r.summary(), golden[c.id].summary);
    assert.equal(r.summaryText(), golden[c.id].summary_text);
  });
}
