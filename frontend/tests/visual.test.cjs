const test=require('node:test');const assert=require('node:assert/strict');
const {makeGeometry}=require('../.test-build/simulation/geometry.js');const {renderCharts}=require('../.test-build/ui/charts.js');const {esc,fmt}=require('../.test-build/ui/dom.js');const real=require('./real-frame.json');
const frame=(overrides={})=>({...real,...overrides});
test('scene geometry is finite, valid triangles and lines for all three cameras',()=>{for(const view of ['chase','top','cockpit']){const g=makeGeometry(real,view,3.6,true);assert.equal(g.tri.length%18,0);assert.equal(g.line.length%12,0);assert.ok(g.tri.length>100);assert.ok([...g.tri,...g.line,...g.eye,...g.target].every(Number.isFinite));}});
test('camera mode and actual lateral position move view; cockpit omits ego mesh',()=>{const a=makeGeometry(real,'chase',3.6,false),b=makeGeometry(real,'cockpit',3.6,false),c=makeGeometry(frame({lateral_m:real.lateral_m+3.6}),'chase',3.6,false);assert.notDeepEqual(a.eye,b.eye);assert.ok(a.tri.length>b.tri.length);assert.ok(Math.abs(c.eye[0]-a.eye[0]-3.6)<1e-9);});
test('wheel phase, road movement and brake signals change with actual frame data',()=>{const a=makeGeometry(real,'chase',3.6,false),b=makeGeometry(frame({position_m:real.position_m+1.1,signals:{...real.signals,brake:!real.signals.brake}}),'chase',3.6,false);assert.notDeepEqual(a.tri,b.tri);assert.notDeepEqual(a.line,b.line);});
test('zero sensor health removes sensor cone lines; rain adds cosmetic lines',()=>{const no=frame({health:{camera:0,lidar:0,radar:0},rain_intensity:0}),yes=frame({health:{camera:1,lidar:1,radar:1},rain_intensity:0});assert.ok(makeGeometry(yes,'chase',3.6,true).line.length>makeGeometry(no,'chase',3.6,true).line.length);assert.ok(makeGeometry(frame({rain_intensity:1}),'chase',3.6,false).line.length>makeGeometry(frame({rain_intensity:0}),'chase',3.6,false).line.length);});
test('real obstacle position changes geometry, empty list removes obstacle mesh',()=>{const a=makeGeometry(real,'chase',3.6,false);const b=makeGeometry(frame({obstacles:[]}), 'chase',3.6,false);assert.ok(a.tri.length>b.tri.length);const c=makeGeometry(frame({obstacles:real.obstacles.map(o=>({...o,position_m:o.position_m+5}))}),'chase',3.6,false);assert.notDeepEqual(a.tri,c.tri);});
test('an overtaken vehicle moves continuously through zero signed gap', () => {
  const empty = makeGeometry(frame({ obstacles: [] }), 'chase', 3.6, false);
  const render = gap => makeGeometry(frame({ obstacles: [{
    id: 'passing-vehicle', kind: 'vehicle', lateral_m: 3.6, speed_ms: 0,
    distance_m: gap, position_m: real.position_m + gap,
  }] }), 'chase', 3.6, false);
  const before = render(0.025).tri;
  const after = render(-0.225).tri;
  assert.equal(after.length, before.length);
  assert.ok(before.length > empty.tri.length);
  for (let index = empty.tri.length + 2; index < before.length; index += 6) {
    assert.ok(Math.abs(after[index] - before[index] - 0.25) < 1e-9);
  }
});
test('four real SVG charts with baseline overlay; null readings not coerced to zero',()=>{const root={innerHTML:'',children:[]};renderCharts(root,[real,frame({t_ms:real.t_ms+10,distance_m:null})],[real],15);assert.equal((root.innerHTML.match(/<svg /g)||[]).length,4);assert.ok(root.innerHTML.includes('Baseline'));assert.ok(!root.innerHTML.includes('NaN'));assert.ok(!root.innerHTML.includes('Infinity'));});
test('HTML output escapes untrusted values and formatting preserves null',()=>{assert.equal(esc('<img onerror="x">'),'&lt;img onerror=&quot;x&quot;&gt;');assert.equal(fmt(null),'—');assert.equal(fmt(0),'0.0');});
test('live telemetry charts retain the actual rolling time window', () => {
  const start = 24000;
  const root = { innerHTML: '', children: [] };
  renderCharts(root, [
    frame({ t_ms: start, distance_m: 25 }),
    frame({ t_ms: start + 3000, distance_m: null }),
    frame({ t_ms: start + 6000, distance_m: 12 }),
  ], [], 15, { live: true });
  assert.equal((root.innerHTML.match(/<svg /g) || []).length, 4);
  assert.ok(root.innerHTML.includes('>24.0s<'));
  assert.ok(root.innerHTML.includes('>30.0s<'));
  assert.ok(!root.innerHTML.includes('>0.0s<'));
  assert.ok(!root.innerHTML.includes('NaN'));
});
