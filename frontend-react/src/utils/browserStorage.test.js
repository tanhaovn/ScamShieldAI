import assert from 'node:assert/strict';
import test from 'node:test';
import { createBrowserStorage } from './browserStorage.js';

test('blocked browser storage allows a session and logout without crashing', () => {
  const storage = createBrowserStorage(() => { throw new Error('SecurityError'); });
  assert.equal(storage.getItem('token'), null);
  assert.equal(storage.setItem('token', 'temporary'), false);
  assert.equal(storage.getItem('token'), 'temporary');
  assert.doesNotThrow(() => storage.removeItem('token'));
  assert.equal(storage.getItem('token'), null);
});

test('quota failure keeps the newest value instead of returning stale persisted data', () => {
  const storage = createBrowserStorage(() => ({ getItem: () => 'old', setItem: () => { throw new Error('QuotaExceededError'); }, removeItem: () => {} }));
  assert.equal(storage.setItem('history', 'new'), false);
  assert.equal(storage.getItem('history'), 'new');
});
