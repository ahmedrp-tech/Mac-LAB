"""Actual HTTP integration for the prebuilt UI and unchanged simulation API.
This does not execute JavaScript or claim to replace the browser smoke test.
"""
import json,re,socket,subprocess,sys,time,os
from pathlib import Path
from urllib.parse import urljoin
import httpx
from backend.schemas import StreamPacket

ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('MAC_EVIDENCE_DIR',str(ROOT/'evidence'/'phase4'))).resolve()

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    with (OUT/'http_server.log').open('w',encoding='utf-8') as log:
        p=subprocess.Popen([sys.executable,'-m','mac_sim','--serve-web','--port',str(port)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=15,trust_env=False) as c:
                for _ in range(100):
                    try:
                        if c.get('/api/v1/health').status_code==200:break
                    except httpx.ConnectError:pass
                    time.sleep(.1)
                else:raise RuntimeError('HTTP server failed to start')
                index=c.get('/');index.raise_for_status();assert '<div id="app">' in index.text
                for route in ['/login','/lab','/results/abcdef']:
                    response=c.get(route);assert response.status_code==200 and response.text==index.text
                print('PASS prebuilt SPA root and direct routes')
                assert c.get('/api/v1/unknown').status_code==404
                assert c.get('/assets/no-such.js').status_code==404
                assert c.get('/api/v1/catalog').status_code==401
                print('PASS missing API/assets do not get index fallback; session boundary')
                todo=['/assets/main.js'];visited=set()
                while todo:
                    path=todo.pop()
                    if path in visited:continue
                    visited.add(path);r=c.get(path);r.raise_for_status();assert 'javascript' in r.headers['content-type'],(path,r.headers)
                    for spec in re.findall(r'''(?:\bfrom\s+|\bimport\s+)["'](\.[^"']+)["']''',r.text):
                        todo.append(urljoin(path,spec))
                css=c.get('/assets/app.css');css.raise_for_status();assert 'text/css' in css.headers['content-type']
                config=c.get('/assets/renderer-config.js');config.raise_for_status();assert 'threeAvailable' in config.text
                print(f'PASS {len(visited)} ES modules, stylesheet, renderer config served with correct MIME')
                c.post('/api/v1/auth/demo').raise_for_status();catalog=c.get('/api/v1/catalog').json();assert len(catalog['agents'])==5
                body={'config':{'scenario':'CUSTOM','seed':42,'duration_ms':3000,'speed_kmh':60.0,'compare_baseline':True},'rate':1}
                cr=c.post('/api/v1/runs',json=body);cr.raise_for_status();id=cr.json()['id'];base='/api/v1/runs/'+id
                c.post(base+'/faults',json={'t_ms':700,'fault':{'kind':'sudden_obstacle','distance_m':40.0}}).raise_for_status()
                c.post(base+'/control',json={'action':'start'}).raise_for_status()
                time.sleep(.15);pa=c.post(base+'/control',json={'action':'pause'});pa.raise_for_status();t=pa.json()['elapsed_ms'];time.sleep(.12);assert c.get(base).json()['elapsed_ms']==t
                c.post(base+'/control',json={'action':'resume'}).raise_for_status()
                print('PASS prepare / schedule / start / pause / resume')
                frames=[];baseline=[];receipt=None;events=[];ended=False
                with c.stream('GET',base+'/stream') as response:
                    response.raise_for_status();current=''
                    for line in response.iter_lines():
                        if line.startswith('event: '):current=line[7:]
                        if not line.startswith('data: '):continue
                        data=json.loads(line[6:])
                        if current=='packet':
                            packet=StreamPacket.model_validate(data);frames.extend(packet.frames);baseline.extend(packet.baseline_frames);events.extend(packet.events)
                            if receipt is None and packet.state=='running' and packet.frames:
                                q=c.post(base+'/faults',json={'fault':{'kind':'kill_agent','agent':'DYN'}});q.raise_for_status();receipt=q.json()
                        elif current=='end':ended=True;break
                assert ended and receipt and len(frames)==len(baseline)==301
                event=next(x for x in events if x.event_id==receipt['event_id']);assert event.outcomes=={'arbitrated':'applied','baseline':'applied'}
                assert any(not f.agents['DYN'].alive for f in frames)
                print(f'PASS live SSE: {len(frames)} aligned frames per controller; live DYN fault at {receipt["t_ms"]} ms applied to both')
                result=c.get(base+'/results');result.raise_for_status();assert result.json()['complete'] and result.json()['baseline']
                for controller in ['arbitrated','baseline']:
                    page=c.get(base+'/frames',params={'controller':controller,'offset':100,'limit':50});page.raise_for_status();assert len(page.json()['frames'])==50
                    trace=c.get(base+'/trace',params={'controller':controller});trace.raise_for_status();doc=trace.json();assert len(doc['frames'])==301 and doc['frames'][-1]['t_ms']==3000
                print('PASS results, paginated history, both strict JSON trace downloads')
                q=c.post(base+'/control',json={'action':'reset'});q.raise_for_status();assert q.json()['generation']==2 and q.json()['frame_count']==0
                c.post(base+'/control',json={'action':'start'}).raise_for_status();q=c.post(base+'/control',json={'action':'stop'});q.raise_for_status();assert q.json()['state']=='stopped'
                c.post('/api/v1/auth/logout').raise_for_status();assert c.get(base).status_code==401
                print('PASS reset / stop / logout; HTTP smoke complete')
        finally:
            p.terminate()
            try:p.wait(5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
if __name__=='__main__':main()
