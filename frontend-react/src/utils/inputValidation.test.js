import test from "node:test";
import assert from "node:assert/strict";

import { isValidUrlOrDomain } from "./inputValidation.js";

test("accepts HTTP URLs, domains and IP addresses", () => {
  assert.equal(isValidUrlOrDomain("https://example.com/login"), true);
  assert.equal(isValidUrlOrDomain("example.com"), true);
  assert.equal(isValidUrlOrDomain("http://192.0.2.10/login"), true);
});

test("rejects blank, spaced and unsupported URL values", () => {
  assert.equal(isValidUrlOrDomain(""), false);
  assert.equal(isValidUrlOrDomain("not a url"), false);
  assert.equal(isValidUrlOrDomain("javascript:alert(1)"), false);
});
