"""Thread-owned simulations, bounded registry, synchronized snapshot reads.
No HTTP imports: transport is replaceable; sessions own runs by opaque ID.
"""
import logging
import threading
import time
import uuid
from weakref import WeakValueDictionary
from mac_sim.evaluation import Experiment
from mac_sim.run_config import RunConfig

log=logging.getLogger(__name__)
TERMINAL={'completed','stopped','failed'}
MAX_RUNS=4
MAX_OWNER_RUNS=2

class RunError(Exception):
    def __init__(self,message,status=409):
        super().__init__(message); self.status=status

class Run:
    def __init__(self,owner,config,rate,database=None):
        self.id=uuid.uuid4().hex
        self.owner=owner
        self.config=config.model_copy(deep=True)
        self.rate=rate
        self.cv=threading.Condition(threading.RLock())
        self.generation=1
        self.experiment=Experiment(config)
        self.state='ready'
        self.error=None
        self.closed=False
        self.worker=None
        self._result=None
        self.stream_count=0
        self.database=database
        self.archived=False

    def _save(self):
        if self.database:
            controllers=('arbitrated','baseline') if self.config.compare_baseline else ('arbitrated',)
            self.database.save_run(self.owner,self.status(),self.result(),
                                   {key:self.document(key) for key in controllers})
            self.archived=True

    def _check(self):
        if self.closed: raise RunError('run not found',404)

    def _work(self,generation):
        try:
            while True:
                with self.cv:
                    while self.state=='paused' and not self.closed and generation==self.generation:
                        self.cv.wait()
                    if self.closed or generation!=self.generation or self.state!='running': return
                    started=time.monotonic()
                    exp=self.experiment
                    # At most 10 simulated ms per lock acquisition; fault commands are
                    # accepted between chunks and recorded at the next unprocessed tick.
                    for _ in range(10):
                        if not exp.step(): break
                    if exp.done:
                        self.state='completed'; self._save(); self.cv.notify_all(); return
                    if self.rate:
                        self.cv.wait(timeout=max(0,.010/self.rate-(time.monotonic()-started)))
                if self.rate==0:
                    time.sleep(0)  # let control/telemetry threads acquire the lock
        except Exception:
            log.exception('Simulation failed for run %s',self.id)
            with self.cv:
                if generation==self.generation and not self.closed:
                    self.error='Simulation failed; inspect local server log.'
                    self.state='failed'; self.cv.notify_all()

    def control(self,action):
        with self.cv:
            self._check()
            if action=='start' and self.state=='ready':
                self.state='running'
                self.worker=threading.Thread(target=self._work,args=(self.generation,),daemon=True,name=f'mac-run-{self.id[:8]}')
                self.worker.start()
            elif action=='pause' and self.state=='running': self.state='paused'
            elif action=='resume' and self.state=='paused': self.state='running'
            elif action=='stop' and self.state in ('running','paused'):
                previous=self.state
                self.state='stopped'
                try: self._save()
                except Exception:
                    self.state=previous; self._result=None
                    raise
            elif action=='reset' and self.state in TERMINAL|{'ready'}:
                next_experiment=Experiment(self.config)
                if self.database: self.database.delete_run(self.owner,self.id)
                self.generation+=1
                self.experiment=next_experiment
                self.state='ready'; self.error=None; self._result=None; self.archived=False
            else: raise RunError(f'cannot {action} a {self.state} run')
            self.cv.notify_all()
            return self.status()

    def inject(self,fault,t_ms=None):
        with self.cv:
            self._check()
            if self.state not in ('ready','running','paused'): raise RunError('run is terminal')
            try: return self.experiment.schedule(self.experiment.next_ms if t_ms is None else t_ms,fault)
            except ValueError as exc: raise RunError(str(exc),422) from exc

    def status(self):
        with self.cv:
            self._check(); e=self.experiment; a=e.sim.trace.frames; b=e.baseline.trace.frames if e.baseline else []
            return {'id':self.id,'generation':self.generation,'state':self.state,'rate':self.rate,
                    'config':self.config.model_dump(),'duration_ms':e.duration_ms,'elapsed_ms':max(0,e.next_ms-1),
                    'frame_count':len(a),'event_count':len(e.events),'error':self.error,
                    'latest':a[-1] if a else None,'baseline_latest':b[-1] if b else None}

    def _sim(self,controller):
        s=self.experiment.sim if controller=='arbitrated' else self.experiment.baseline
        if s is None: raise RunError('baseline not enabled',404)
        return s

    def frames(self,controller,offset,limit):
        with self.cv:
            self._check(); frames=self._sim(controller).trace.frames
            offset=min(offset,len(frames))
            return {'generation':self.generation,'offset':offset,'next_offset':min(offset+limit,len(frames)),
                    'total':len(frames),'frames':frames[offset:offset+limit]}

    def events(self):
        with self.cv:
            self._check(); return {'generation':self.generation,'events':list(self.experiment.events)}

    def packet(self,generation,offset,event_offset,limit=50):
        with self.cv:
            self._check(); e=self.experiment
            if generation!=self.generation: offset=event_offset=0
            a=e.sim.trace.frames; b=e.baseline.trace.frames if e.baseline else []
            offset=min(offset,len(a)); event_offset=min(event_offset,len(e.events)); end=min(offset+limit,len(a))
            return {'generation':self.generation,'offset':offset,'next_offset':end,'state':self.state,
                    'elapsed_ms':max(0,e.next_ms-1),'duration_ms':e.duration_ms,'frames':a[offset:end],
                    'baseline_frames':b[offset:end],'event_offset':event_offset,'next_event_offset':len(e.events),
                    'events':e.events[event_offset:],'error':self.error},len(a)

    def result(self):
        with self.cv:
            self._check()
            if self.state not in TERMINAL: raise RunError('results available after completion or stop')
            if self._result is None: self._result=self.experiment.result()
            return self._result

    def document(self,controller):
        with self.cv:
            self._check()
            if self.state not in TERMINAL: raise RunError('trace download available after completion or stop')
            self._sim(controller)
            return self.experiment.document(controller)

    def export(self,controller):
        data=self.document(controller)
        return {key:value for key,value in data.items() if key!='frames'},iter(data['frames'])

    def acquire_stream(self):
        with self.cv:
            self._check()
            if self.stream_count>=2: raise RunError('maximum two streams per run',429)
            self.stream_count+=1

    def release_stream(self):
        with self.cv: self.stream_count=max(0,self.stream_count-1)

    def close(self):
        with self.cv:
            self.closed=True; self.state='stopped'; self.cv.notify_all()

class ArchivedRun(Run):
    def __init__(self, archive, database, owner):
        self.snapshot,self.saved_result,self.documents,self.chunked=archive
        self.database,self.owner=database,owner
        self.id=self.snapshot['id']
        self.closed=False
        self.cv=threading.Condition()
        self.stream_count=0

    def status(self): return self.snapshot
    def result(self): return self.saved_result
    def control(self,action): raise RunError(f'cannot {action} an archived run')
    def inject(self,fault,t_ms=None): raise RunError('run is terminal')
    def document(self,controller):
        if controller not in self.documents: raise RunError('baseline not enabled',404)
        if not self.chunked: return self.documents[controller]
        return {**self.documents[controller], 'frames':self.database.frames(self.owner,self.id,controller,0,self.snapshot['frame_count'])}
    def export(self,controller):
        if not self.chunked: return super().export(controller)
        if controller not in self.documents: raise RunError('baseline not enabled',404)
        self._check()
        return self.documents[controller],self.database.export_frames(self.owner,self.id,controller)
    def frames(self,controller,offset,limit):
        if controller not in self.documents: raise RunError('baseline not enabled',404)
        total=self.snapshot['frame_count']
        start=min(offset,total); end=min(start+limit,total)
        data=self.database.frames(self.owner,self.id,controller,start,end) if self.chunked else self.documents[controller]['frames'][start:end]
        return {'generation':self.snapshot['generation'],'offset':start,'next_offset':end,'total':total,'frames':data}
    def events(self):
        return {'generation':self.snapshot['generation'],'events':self.saved_result['events']}
    def packet(self,generation,offset,event_offset,limit=50):
        self._check()
        snapshot=self.snapshot
        if generation!=snapshot['generation']: offset=event_offset=0
        frames=self.frames('arbitrated',offset,limit)
        baseline=self.frames('baseline',offset,limit)['frames'] if 'baseline' in self.documents else []
        events=self.saved_result['events']; event_offset=min(event_offset,len(events))
        return {'generation':snapshot['generation'],'offset':frames['offset'],'next_offset':frames['next_offset'],
                'state':snapshot['state'],'elapsed_ms':snapshot['elapsed_ms'],'duration_ms':snapshot['duration_ms'],
                'frames':frames['frames'],'baseline_frames':baseline,'event_offset':event_offset,
                'next_event_offset':len(events),'events':events[event_offset:],'error':snapshot['error']},frames['total']


class RunRegistry:
    def __init__(self,database=None):
        self.lock=threading.RLock(); self.runs={}; self.database=database
        self.archives=WeakValueDictionary()

    def _storage(self,owner):
        return self.database if owner.startswith(('user:','guest:')) else None

    def create(self,owner,config,rate):
        with self.lock:
            # Readers keep their own terminal snapshot while new experiments acquire a slot.
            for key,r in list(self.runs.items()):
                if not r.database: continue
                with r.cv:
                    if r.archived:
                        del self.runs[key]
            if len(self.runs)>=MAX_RUNS or sum(r.owner==owner for r in self.runs.values())>=MAX_OWNER_RUNS:
                raise RunError('Active experiment capacity reached. Stop a running experiment or remove an unused prepared run.',429)
            r=Run(owner,config,rate,self._storage(owner)); self.runs[r.id]=r; return r

    def get(self,owner,run_id):
        with self.lock:
            r=self.runs.get(run_id)
            if r is not None and r.owner==owner: return r
            key=(owner,run_id)
            existing=self.archives.get(key)
            if existing is not None: return existing
            storage=self._storage(owner)
            archive=storage.load_run(owner,run_id) if storage else None
            if archive:
                opened=ArchivedRun(archive,storage,owner)
                self.archives[key]=opened
                return opened
            raise RunError('run not found',404)

    def control(self,owner,run_id,action):
        with self.lock:
            run=self.get(owner,run_id)
            if not isinstance(run,ArchivedRun) or action!='reset': return run.control(action)
            snapshot=run.status()
            config={'driving_model':'reference-v1',**snapshot['config']}
            next_run=self.create(owner,RunConfig.model_validate(config),snapshot['rate'])
            try:
                self.database.delete_run(owner,run_id)
            except Exception:
                del self.runs[next_run.id]
                raise
            del self.runs[next_run.id]
            self.archives.pop((owner,run_id),None)
            run.close()
            next_run.id=run_id
            next_run.generation=snapshot['generation']+1
            self.runs[run_id]=next_run
            return next_run.status()

    def list(self,owner):
        with self.lock:
            statuses={r.id:r.status() for r in self.runs.values() if r.owner==owner}
            storage=self._storage(owner)
            if storage:
                saved=storage.saved_runs(owner)
                saved_ids={item['id'] for item in saved}
                if owner.startswith('guest:'):
                    return list(reversed(saved))+[item for item in statuses.values() if item['id'] not in saved_ids]
                return list(reversed([item for item in statuses.values() if item['id'] not in saved_ids]))+saved
            return list(statuses.values())

    def delete(self,owner,run_id):
        with self.lock:
            r=self.get(owner,run_id)
            with r.cv:
                storage=self._storage(owner)
                if storage: storage.delete_run(owner,run_id)
                self.archives.pop((owner,run_id),None)
                r.close()
                if run_id in self.runs:
                    del self.runs[run_id]

    def close_owner(self,owner):
        with self.lock:
            for key in [k for k,r in self.runs.items() if r.owner==owner]:
                self.runs.pop(key).close()
            for key,run in list(self.archives.items()):
                if key[0]==owner: run.close(); self.archives.pop(key,None)
            if self.database and owner.startswith('guest:'): self.database.clear_guest_archives(owner)

    def close(self):
        with self.lock:
            for r in self.runs.values(): r.close()
            self.runs.clear()
            for archived in list(self.archives.values()): archived.close()
            self.archives.clear()
