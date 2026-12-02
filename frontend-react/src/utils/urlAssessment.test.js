import assert from 'node:assert/strict';
import test from 'node:test';
import { hasInsufficientUrlEvidence, riskScoreText } from './urlAssessment.js';

test('missing URL evidence is shown as unavailable, never as zero risk', () => {
  const result = { risk_score: 0, webpage: { assessment: { status: 'insufficient_evidence' } } };
  assert.equal(hasInsufficientUrlEvidence(result), true);
  assert.equal(riskScoreText(result), 'Chưa đủ dữ liệu');
  assert.equal(riskScoreText(result, 'en'), 'Not enough data');
  assert.equal(hasInsufficientUrlEvidence({ analysis_breakdown: { verdict: { assessment_status: 'insufficient_evidence' } } }), true);
});

test('a partial page with actual danger keeps its observed score visible', () => {
  const result = { risk_score: 90, webpage: { assessment: { status: 'partial' } } };
  assert.equal(hasInsufficientUrlEvidence(result), false);
  assert.equal(riskScoreText(result), '90/100');
  assert.equal(riskScoreText({ risk_score: 12 }), '12/100');
});
