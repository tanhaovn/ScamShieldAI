import test from "node:test";
import assert from "node:assert/strict";
import { createScanRequestGate } from "./scanRequestGate.js";

test("changing input invalidates a pending image response", () => {
  const gate = createScanRequestGate();
  const imageA = gate.begin();
  gate.invalidate();
  assert.equal(gate.isCurrent(imageA), false);
});

test("out-of-order responses cannot replace the latest result or loading state", async () => {
  const gate = createScanRequestGate();
  let result = null;
  let loading = true;
  const old = gate.begin();
  gate.invalidate();
  const current = gate.begin();
  const publish = (request, value) => {
    if (gate.isCurrent(request)) result = value;
    if (gate.isCurrent(request)) loading = false;
  };
  await Promise.resolve().then(() => publish(old, "image A"));
  assert.equal(result, null);
  assert.equal(loading, true);
  await Promise.resolve().then(() => publish(current, "image B"));
  await Promise.resolve().then(() => publish(old, "late image A"));
  assert.equal(result, "image B");
  assert.equal(loading, false);
});
