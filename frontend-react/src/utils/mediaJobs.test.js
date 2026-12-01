import test from "node:test";
import assert from "node:assert/strict";
import { runMediaJob } from "./mediaJobs.js";

const response = (data, status = 200) => ({ ok: status < 400, status, json: async () => data });
const accepted = response({ job_id: "private-job", access_token: "secret" }, 202);
const base = { apiBase: "", options: { method: "POST", headers: { Authorization: "Bearer auth" }, body: "file" }, isCurrent: () => true, pause: async () => {} };

test("uploads once and polls with capability token until result is ready", async () => {
  const calls = [], progress = [];
  const replies = [accepted, response({ status: "processing", stage: "Đang chép lời", progress: 35 }), response({ status: "completed", result: { risk_score: 70 } })];
  const result = await runMediaJob({ ...base, request: async (...args) => { calls.push(args); return replies.shift(); }, onProgress: (job) => progress.push(job) });
  assert.equal(result.risk_score, 70);
  assert.equal(calls.filter(([, options]) => options.method === "POST").length, 1);
  assert.equal(calls[1][1].headers["X-Scan-Token"], "secret");
  assert.equal(calls[1][1].headers.Authorization, "Bearer auth");
  assert.equal(progress[1].progress, 35);
});

test("retries interrupted polling without uploading the video again", async () => {
  let count = 0;
  const result = await runMediaJob({ ...base, request: async () => {
    count += 1;
    if (count === 1) return accepted;
    if (count === 2) throw new TypeError("Failed to fetch");
    return response({ status: "completed", result: { ok: true } });
  } });
  assert.equal(count, 3);
  assert.equal(result.ok, true);
});

test("a changed input stops polling and cannot publish a stale result", async () => {
  let current = true;
  const result = await runMediaJob({ ...base, isCurrent: () => current, request: async () => { current = false; return accepted; } });
  assert.equal(result, null);
});

test("preserves a real file-processing error instead of reporting connection failure", async () => {
  const replies = [accepted, response({ status: "failed", error: "Video không có âm thanh" })];
  await assert.rejects(runMediaJob({ ...base, request: async () => replies.shift() }), /Video không có âm thanh/);
});

test("explains an HTML gateway timeout without disguising it as JSON or a file error", async () => {
  await assert.rejects(runMediaJob({ ...base, request: async () => ({ status: 524, ok: false, json: async () => { throw new Error("HTML"); } }) }), /HTTP 524/);
});
