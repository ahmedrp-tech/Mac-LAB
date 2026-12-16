const test = require('node:test');
const assert = require('node:assert/strict');
const {frameIndex} = require('../.test-build/features/simulation/replay.js');

test('recorded playback selects an existing frame and never predicts telemetry', () => {
  const frames = [{t_ms:0},{t_ms:10},{t_ms:20},{t_ms:50}];
  assert.equal(frameIndex([], 0), -1);
  assert.equal(frameIndex(frames, -1), 0);
  assert.equal(frameIndex(frames, 19.9), 1);
  assert.equal(frameIndex(frames, 20), 2);
  assert.equal(frameIndex(frames, 49.9), 2);
  assert.equal(frameIndex(frames, 100), 3);
});
