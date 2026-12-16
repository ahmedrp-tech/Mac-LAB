const test = require('node:test');
const assert = require('node:assert/strict');
const { actorSceneZ, createMotion, sensorRanges } = require('../.test-build/simulation/motion.js');
const real = require('./real-frame.json');

test('cinematic motion interpolates only between authoritative positions', () => {
  const motion = createMotion();
  const first = {...real, t_ms: 100, position_m: 10, lateral_m: 0, obstacles: []};
  const second = {...real, t_ms: 150, position_m: 11, lateral_m: .14, obstacles: []};
  motion.push(first, 200);
  motion.push(second, 250);
  assert.equal(motion.sample(275).ego.traveledM, 10.5);
  assert.equal(motion.sample(275).ego.x, .07);
  assert.equal(motion.sample(275).tMs, 125);
  assert.equal(motion.sample(275).frame, second);
  assert.equal(motion.sample(5000).ego.traveledM, 11);
  motion.push({...second, controller: 'baseline', position_m: 25}, 5000);
  assert.equal(motion.sample(5001).ego.traveledM, 25);
  motion.push(undefined, 6000);
  assert.equal(motion.sample(6002), undefined);
});

test('camera visibility and radar degradation constrain the illustrative real-range envelopes', () => {
  assert.deepEqual(sensorRanges({camera: 1, lidar: 1, radar: 1}, 38), {camera: 38, lidar: 150, radar: 150});
  assert.deepEqual(sensorRanges({camera: 0, lidar: .6, radar: .4}, 38), {camera: 0, lidar: 38, radar: 38});
  assert.deepEqual(sensorRanges({camera: 1, lidar: 0, radar: 0}, 300), {camera: 150, lidar: 0, radar: 0});
});

test('licensed vehicle geometry preserves one continuous bumper reference', () => {
  assert.equal(actorSceneZ(12, 2.3), -16.6);
  assert.ok(Math.abs(actorSceneZ(-.1, 2.3) - actorSceneZ(.1, 2.3) - .2) < 1e-9);
});
