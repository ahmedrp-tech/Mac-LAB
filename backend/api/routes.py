"""Versioned API; SSE event payloads are documented in StreamPacket."""
import asyncio
import json
import sqlite3
import uuid
from dataclasses import asdict
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from backend.schemas import *
from backend.services.runs import TERMINAL, RunError
from backend.services.sessions import COOKIE, SESSION_TTL_S, guest_owner
from backend.services.exports import csv_rows, report_pdf
from mac_sim.scenario_catalog import scenario_definition
from mac_sim.config import AGENT_SPECS, TOPICS, Mode, MIN_MARGIN_M, REACTION_BUDGET_MS, LANE_WIDTH_M
from mac_sim.arbitration import RULE_TITLES
from mac_sim.trace import TRACE_SCHEMA_VERSION

router=APIRouter(prefix='/api/v1')


def session_cookie(request:Request):
    # Cookies share an origin host across ports. Keep the original name for the default lab.
    server=request.scope.get('server')
    port=server[1] if server else None
    return COOKIE if port in (None,8000) else f'{COOKIE}_{port}'


def session_token(request:Request):
    return request.cookies.get(session_cookie(request))


def identity(request:Request):
    token=session_token(request)
    if request.app.state.sessions.valid(token): return guest_owner(token)
    user_id=request.app.state.accounts.identity(token)
    return 'user:'+user_id if user_id else None


def owner(request:Request):
    principal=identity(request)
    if not principal: raise HTTPException(401,'sign in or use examiner access')
    return principal

Owner=Annotated[str,Depends(owner)]

def get_run(request:Request,run_id:str,token:Owner):
    return request.app.state.runs.get(token,run_id)

RunDep=Annotated[object,Depends(get_run)]

@router.get('/health')
def health(): return {'status':'ok','api_version':'v1'}

@router.post('/auth/demo',response_model=AuthState)
def login(request:Request,response:Response):
    existing=session_token(request)
    request.app.state.accounts.revoke(existing)
    token=request.app.state.sessions.create(existing)
    set_session(request,response,token)
    return {'authenticated':True,'role':'examiner'}


def set_session(request,response,token):
    response.set_cookie(session_cookie(request),token,httponly=True,samesite='strict',secure=request.url.scheme=='https',max_age=SESSION_TTL_S,path='/')


def begin_account_session(request,response,user_id):
    existing=session_token(request)
    request.app.state.accounts.revoke(existing)
    request.app.state.sessions.delete(existing)
    set_session(request,response,request.app.state.accounts.issue(user_id))
    return {'authenticated':True,'role':'user'}


@router.post('/auth/register',response_model=AuthState,status_code=201)
def register(body:Register,request:Request,response:Response):
    user_id=request.app.state.accounts.register(body.email,body.name.strip(),body.password)
    return begin_account_session(request,response,user_id)


@router.post('/auth/login',response_model=AuthState)
def sign_in(body:Credentials,request:Request,response:Response):
    user_id=request.app.state.accounts.authenticate(body.email,body.password)
    return begin_account_session(request,response,user_id)

@router.get('/auth/session',response_model=AuthState)
def auth(request:Request):
    principal=identity(request)
    role=('user' if principal.startswith('user:') else 'examiner') if principal else None
    return {'authenticated':bool(principal),'role':role}

@router.post('/auth/logout',status_code=204)
def logout(request:Request):
    token=session_token(request)
    request.app.state.sessions.delete(token)
    request.app.state.accounts.revoke(token)
    response=Response(status_code=204); response.delete_cookie(session_cookie(request),path='/'); return response


def account(principal:Owner):
    if not principal.startswith('user:'): raise HTTPException(403,'a registered account is required')
    return principal.removeprefix('user:')


Account=Annotated[str,Depends(account)]


@router.get('/profile',response_model=Profile)
def profile(request:Request,user_id:Account):
    return request.app.state.accounts.profile(user_id)


@router.patch('/profile',response_model=Profile)
def edit_profile(body:ProfileEdit,request:Request,user_id:Account):
    return request.app.state.accounts.profile(user_id,body.name.strip())


@router.get('/configurations',response_model=list[SavedConfiguration])
def configurations(request:Request,user_id:Account):
    with request.app.state.database.connection() as db:
        return [{'id':row['id'],'name':row['name'],'config':json.loads(row['config'])} for row in db.execute(
            'SELECT id,name,config FROM configurations WHERE owner=? ORDER BY name', (user_id,))]


@router.post('/configurations',response_model=SavedConfiguration,status_code=201)
def save_configuration(body:SaveConfiguration,request:Request,user_id:Account):
    config_id=uuid.uuid4().hex; name=body.name.strip()
    try:
        with request.app.state.database.connection() as db:
            db.execute('INSERT INTO configurations VALUES (?,?,?,?)', (config_id,user_id,name,body.config.model_dump_json()))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409,'a configuration already uses that name') from exc
    return {'id':config_id,'name':name,'config':body.config}


@router.delete('/configurations/{config_id}',status_code=204)
def remove_configuration(config_id:str,request:Request,user_id:Account):
    with request.app.state.database.connection() as db:
        if not db.execute('DELETE FROM configurations WHERE id=? AND owner=?',(config_id,user_id)).rowcount:
            raise HTTPException(404,'configuration not found')
    return Response(status_code=204)

@router.get('/catalog',response_model=Catalog)
def catalog(token:Owner):
    titles={'A':'Heavy rain / sudden obstacle','B':'Urban rerouting','C':'Thermal derating','F':'Heartbeat and stale packet','CUSTOM':'Custom experiment','TRAFFIC':'Configurable traffic course'}
    scenarios=[]
    for key,title in titles.items():
        d=scenario_definition(key,True); w=d.world
        scenarios.append(dict(id=key,title=title,duration_ms=d.duration_ms,speed_kmh=w.v_ms*3.6,mu=w.mu,rain=w.rain_intensity,visibility_m=w.visibility_m))
    return dict(api_version='v1',trace_schema_version=TRACE_SCHEMA_VERSION,scenarios=scenarios,agents=[asdict(a) for a in AGENT_SPECS.values()],
                topics=[asdict(t) for t in TOPICS.values()],rules=RULE_TITLES,modes=[m.name for m in Mode],
                fault_kinds=['kill_agent','restore_agent','sensor_loss','sensor_restore','thermal_spike','bus_delay','stale_ttl','sudden_obstacle','weather'],
                sample_interval_ms=10,margin_target_m=MIN_MARGIN_M,reaction_budget_ms=REACTION_BUDGET_MS,lane_width_m=LANE_WIDTH_M,rates=[0,1,2,4])

@router.post('/runs',status_code=201,response_model=RunStatus,response_model_exclude_unset=True)
def create_run(body:CreateRun,request:Request,token:Owner):
    return request.app.state.runs.create(token,body.config,body.rate).status()

@router.get('/runs',response_model=list[RunStatus],response_model_exclude_unset=True)
def list_runs(request:Request,token:Owner): return request.app.state.runs.list(token)

@router.get('/runs/{run_id}',response_model=RunStatus,response_model_exclude_unset=True)
def status(run:RunDep): return run.status()

@router.delete('/runs/{run_id}',status_code=204)
def delete_run(run_id:str,request:Request,token:Owner):
    request.app.state.runs.delete(token,run_id); return Response(status_code=204)

@router.post('/runs/{run_id}/control',response_model=RunStatus,response_model_exclude_unset=True)
def control(body:Control,request:Request,run_id:str,token:Owner):
    return request.app.state.runs.control(token,run_id,body.action)

@router.post('/runs/{run_id}/faults',status_code=202,response_model=FaultReceipt)
def inject(body:Inject,run:RunDep): return run.inject(body.fault,body.t_ms)

@router.get('/runs/{run_id}/frames',response_model=FramePage,response_model_exclude_unset=True)
def frames(run:RunDep,controller:Controller='arbitrated',offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=500)):
    return run.frames(controller,offset,limit)

@router.get('/runs/{run_id}/events',response_model=EventPage,response_model_exclude_unset=True)
def events(run:RunDep): return run.events()

@router.get('/runs/{run_id}/results',response_model=RunResult,response_model_exclude_unset=True)
def result(run:RunDep): return run.result()

@router.get('/runs/{run_id}/trace',responses={200:{'content':{'application/json':{}},'description':'Strict JSON trace attachment'}})
def trace(run:RunDep,controller:Controller='arbitrated'):
    meta,frames=run.export(controller)
    def chunks():
        # Begin iteration before writing the header so archived rows share one read snapshot.
        first=next(frames,None)
        try:
            yield json.dumps(meta,allow_nan=False,separators=(',',':'))[:-1]+',"frames":['
            if first is not None:
                yield json.dumps(first,allow_nan=False,separators=(',',':'))
                for frame in frames:
                    yield ','+json.dumps(frame,allow_nan=False,separators=(',',':'))
        finally:
            if hasattr(frames,'close'): frames.close()
        yield ']}'
    return StreamingResponse(chunks(),media_type='application/json',headers={'Content-Disposition':f'attachment; filename="{run.id}-{controller}-trace.json"'})


@router.get('/runs/{run_id}/trace.csv',responses={200:{'content':{'text/csv':{}}}})
def trace_csv(run:RunDep,controller:Controller='arbitrated'):
    _,frames=run.export(controller)
    return StreamingResponse(csv_rows(frames),media_type='text/csv',headers={
        'Content-Disposition':f'attachment; filename="{run.id}-{controller}-trace.csv"'})


@router.get('/runs/{run_id}/report.pdf',responses={200:{'content':{'application/pdf':{}}}})
def pdf_report(run:RunDep):
    return Response(report_pdf(run.id,run.result()),media_type='application/pdf',headers={
        'Content-Disposition':f'attachment; filename="{run.id}-report.pdf"'})

@router.get('/runs/{run_id}/stream',response_class=StreamingResponse,
            responses={200:{'content':{'text/event-stream':{'schema':{'type':'string'},'x-packet-schema':'StreamPacket'}}}},
            description='SSE packet events contain StreamPacket JSON; event IDs generation:next_offset:next_event_offset. End event terminates the stream; close EventSource on end.')
async def stream(request:Request,run:RunDep,token:Owner,generation:int=Query(0,ge=0),offset:int=Query(0,ge=0),event_offset:int=Query(0,ge=0)):
    last=request.headers.get('last-event-id')
    if last:
        try:
            generation,offset,event_offset=map(int,last.split(':'))
            if min(generation,offset,event_offset)<0: raise ValueError
        except ValueError: raise HTTPException(400,'invalid Last-Event-ID')
    run.acquire_stream()
    async def generate():
        nonlocal generation,offset,event_offset
        old_state=None; heartbeat=0
        try:
            while not await request.is_disconnected():
                try: packet,total=await run_in_threadpool(run.packet,generation,offset,event_offset)
                except RunError: break
                changed=(packet['generation']!=generation or packet['frames'] or packet['events'] or packet['state']!=old_state)
                generation=packet['generation']; offset=packet['next_offset']; event_offset=packet['next_event_offset']
                old_state=packet['state']
                if changed:
                    yield f'id: {generation}:{offset}:{event_offset}\nevent: packet\ndata: '+json.dumps(packet,allow_nan=False,separators=(',',':'))+'\n\n'
                if old_state in TERMINAL and offset>=total:
                    yield 'event: end\ndata: '+json.dumps({'state':old_state,'generation':generation})+'\n\n'; break
                heartbeat+=1
                if heartbeat%20==0 and await run_in_threadpool(identity,request)!=token: break
                if heartbeat%100==0:
                    yield ': heartbeat\n\n'
                await asyncio.sleep(.05 if offset>=total else .005)
        finally: run.release_stream()
    return StreamingResponse(generate(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})
