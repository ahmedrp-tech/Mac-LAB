const test=require('node:test');
const assert=require('node:assert/strict');
const {api}=require('../.test-build/api/client.js');
const {createRunController}=require('../.test-build/app/run-controller.js');
const real=require('./real-frame.json');
class FakeSource {
 static instances=[];
 constructor(url){this.url=url;this.handlers={};this.closed=false;FakeSource.instances.push(this);}
 addEventListener(name,fn){this.handlers[name]=fn;}
 close(){this.closed=true;}
 emit(name,value){this.handlers[name]?.({data:JSON.stringify(value)});}
}
function packet(generation,offset,frames){return {generation,offset,next_offset:offset+frames.length,state:'running',elapsed_ms:0,duration_ms:1000,frames,baseline_frames:[],event_offset:0,next_event_offset:0,events:[],error:null};}
function setup(t){const old=global.EventSource, oldStatus=api.status;global.EventSource=FakeSource;FakeSource.instances=[];api.status=async id=>({id});t.after(()=>{global.EventSource=old;api.status=oldStatus;});}
test('late packet and end from old stream cannot affect newly attached run',async t=>{setup(t);const c=createRunController(()=>{});await c.attach('a');const a=FakeSource.instances.at(-1);await c.attach('b');const b=FakeSource.instances.at(-1);a.emit('packet',packet(1,0,[real]));a.emit('end',{state:'completed',generation:1});assert.equal(c.telemetry.getSnapshot().frames.length,0);assert.equal(b.closed,false);b.emit('packet',packet(1,0,[real]));assert.equal(c.telemetry.getSnapshot().frames.length,1);c.dispose();assert.equal(b.closed,true);});
test('gap closes source and manual reconnect uses last applied cursor',async t=>{setup(t);const errors=[];const c=createRunController(e=>errors.push(e));await c.attach('a');const a=FakeSource.instances.at(-1);a.emit('packet',packet(1,0,[real]));a.emit('packet',packet(1,3,[real]));assert.equal(a.closed,true);assert.equal(errors.length,1);c.reconnect();const b=FakeSource.instances.at(-1);assert.match(b.url,/generation=1&offset=1&event_offset=0/);b.emit('packet',packet(1,1,[real]));assert.equal(c.telemetry.getSnapshot().frames.length,2);c.dispose();});
test('pending attach cannot open stream after page disposal',async t=>{setup(t);let resolve;api.status=()=>new Promise(r=>resolve=r);const c=createRunController(()=>{});const attaching=c.attach('a');c.dispose();resolve({id:'a'});await attaching;assert.equal(FakeSource.instances.length,0);});
