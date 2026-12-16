const test = require('node:test');
const assert = require('node:assert/strict');
const { initialTelemetry, applyPacket, createTelemetryStore } = require('../.test-build/features/simulation/telemetry-store.js');
const { chartSeries } = require('../.test-build/features/results/series.js');
const { sceneModel } = require('../.test-build/simulation/scene-model.js');
const fixture = require('./real-frame.json');
const packet = (generation, offset, frames) => ({ generation, offset, next_offset: offset+frames.length,
  state:'running', elapsed_ms:frames.at(-1)?.t_ms ?? 0, duration_ms:1000, frames,
  baseline_frames:[],event_offset:0,next_event_offset:0,events:[],error:null });

test('consume a real server frame, suppress duplicates and reset generation', () => {
  let s = applyPacket(initialTelemetry(),packet(1,0,[fixture]));
  s = applyPacket(s,packet(1,0,[fixture])); assert.equal(s.frames.length,1);
  s = applyPacket(s,packet(2,0,[])); assert.equal(s.frames.length,0);assert.equal(s.cursor.generation,2);
  assert.equal(applyPacket(s,packet(1,0,[fixture])),s);
});
test('gaps are not silently accepted', () => assert.throws(() => applyPacket(initialTelemetry(),packet(1,3,[fixture])),/gap/i));
test('store subscriptions expose incremental server state', () => {
  const store=createTelemetryStore();let calls=0;const off=store.subscribe(()=>calls++);
  store.accept(packet(1,0,[fixture]));assert.equal(store.getSnapshot().frames.length,1);
  off();store.clear();assert.equal(calls,1);
});
test('3D adapter uses actual position and sensor values', () => {
  const s=sceneModel(fixture); assert.equal(s.ego.traveledM,fixture.position_m);
  assert.equal(s.ego.speedMs,fixture.speed_kmh/3.6);assert.deepEqual(s.sensors,fixture.health);
  assert.equal(s.objects[0].z,fixture.obstacles[0].position_m-fixture.position_m);
});
test('chart adapter preserves missing readings and actual power cap', () => {
  const [p]=chartSeries([fixture],15);assert.equal(p.distanceM,fixture.distance_m);assert.equal(p.powerCapKw,fixture.power_cap_kw);
  const [n]=chartSeries([{...fixture,ttc_s:null}],15);assert.equal(n.ttcSeconds,null);
});
