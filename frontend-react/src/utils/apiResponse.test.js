import assert from 'node:assert/strict';
import test from 'node:test';
import { apiErrorMessage, readJsonResponse } from './apiResponse.js';

test('validation errors become readable strings instead of React objects', () => {
  assert.equal(apiErrorMessage([{ msg: 'Name is too short', loc: ['body', 'name'] }]), 'Name is too short');
  assert.equal(apiErrorMessage({ unexpected: true }, 'Fallback'), 'Fallback');
});

test('HTML proxy failures are reported without rendering HTML as JSON', async () => {
  await assert.rejects(readJsonResponse(new Response('<html>Bad Gateway</html>', { status: 502 })), /HTTP 502/);
});

test('JSON validation responses keep other fields and normalize detail', async () => {
  const data = await readJsonResponse(new Response(JSON.stringify({ detail: [{ msg: 'Invalid email' }], code: 1 }), { status: 422 }));
  assert.deepEqual(data, { detail: 'Invalid email', code: 1 });
});
