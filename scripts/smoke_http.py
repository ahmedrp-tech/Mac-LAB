"""Real loopback HTTP/SSE smoke test against the CLI-started Uvicorn process."""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
import httpx
from backend.schemas import StreamPacket


def main():
    output=Path('evidence/phase2');output.mkdir(parents=True,exist_ok=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    with (output/'uvicorn_log.txt').open('w',encoding='utf-8') as log:
        proc=subprocess.Popen([sys.executable,'-m','mac_sim','--serve-web','--port',str(port)],stdout=log,stderr=subprocess.STDOUT)
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=10,trust_env=False) as c:
                deadline=time.monotonic()+10
                while True:
                    try:
                        if c.get('/api/v1/health').status_code==200:break
                    except httpx.ConnectError: pass
                    if proc.poll() is not None or time.monotonic()>deadline: raise RuntimeError('Uvicorn failed to start')
                    time.sleep(.05)
                print('CLI --serve-web launched a real HTTP listener.')
                c.post('/api/v1/auth/demo').raise_for_status()
                created=c.post('/api/v1/runs',json={'config':{'scenario':'CUSTOM','duration_ms':2000},'rate':1});created.raise_for_status()
                root='/api/v1/runs/'+created.json()['id']
                c.post(root+'/control',json={'action':'start'}).raise_for_status()
                receipt=None; injected=None; frames=0; ended=False
                with c.stream('GET',root+'/stream') as response:
                    response.raise_for_status()
                    current_event=''
                    for line in response.iter_lines():
                        if line.startswith('event: '):current_event=line[7:]
                        if not line.startswith('data: '):continue
                        data=json.loads(line[6:])
                        if current_event=='packet':
                            packet=StreamPacket.model_validate(data);frames+=len(packet.frames)
                            if receipt is None and packet.state=='running' and packet.frames:
                                r=c.post(root+'/faults',json={'fault':{'kind':'kill_agent','agent':'DYN'}});r.raise_for_status();receipt=r.json()
                                print(f"Injected live DYN fault while SSE was open at simulation t={receipt['t_ms']} ms.")
                            for event in packet.events:
                                if receipt and event.event_id==receipt['event_id']: injected=event
                        if current_event=='end':ended=True;break
                assert receipt and injected and ended and frames==201,(receipt,injected,ended,frames)
                assert injected.outcomes=={'arbitrated':'applied','baseline':'applied'}
                r=c.get(root+'/results');r.raise_for_status();assert r.json()['complete']
                for controller in ('arbitrated','baseline'):
                    r=c.get(root+'/trace',params={'controller':controller});r.raise_for_status()
                    doc=r.json();assert len(doc['frames'])==201 and doc['controller']==controller
                print(f'Live SSE delivered {frames} real frames per controller, shared fault recorded, both trace downloads passed.')
                c.post('/api/v1/auth/logout').raise_for_status();assert c.get(root).status_code==401
                print('Logout revoked access. HTTP smoke test PASS.')
        finally:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill();proc.wait()

if __name__=='__main__':main()
