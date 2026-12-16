"""Run release checks, preserving a separate log and truthful status per gate.
Usage: python -m scripts.verify_release [--frontend] [--browser] [--evaluate]
"""
import argparse, json, os, subprocess, sys, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--frontend',action='store_true');p.add_argument('--browser',action='store_true');p.add_argument('--evaluate',action='store_true');p.add_argument('--output',type=Path,default=ROOT/'output'/'verification');args=p.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,'MAC_EVIDENCE_DIR':str(out)}
    checks=[]
    def run(name,argv,cwd=ROOT):
        with (out/f'{name}.txt').open('w',encoding='utf-8') as log:
            try: code=subprocess.run(argv,cwd=cwd,stdout=log,stderr=subprocess.STDOUT,env=env,check=False).returncode
            except OSError as exc: log.write(str(exc));code=127
        checks.append({'gate':name,'status':'PASS' if code==0 else 'NOT PASSED','exit_code':code});print(f'{name}: {checks[-1]["status"]}',flush=True)
    def skip(name): checks.append({'gate':name,'status':'NOT RUN','exit_code':None});print(f'{name}: NOT RUN',flush=True)
    py=sys.executable
    run('python_tests',[py,'-m','unittest','discover','-v'])
    run('scenario_checks',[py,'-m','mac_sim'])
    run('contract',[py,'-m','scripts.export_contract','--check'])
    if args.frontend:
        npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm') or 'npm'
        for name,cmd in [('frontend_tests',['test']),('typecheck',['run','typecheck']),('frontend_build',['run','build'])]:
            run(name,[npm,*cmd],ROOT/'frontend')
    else:
        for name in ('frontend_tests','typecheck','frontend_build'):skip(name)
    run('http_smoke',[py,'-m','scripts.smoke_web'])
    if args.evaluate:run('evaluation',[py,'-m','scripts.evaluate','--output',str(out)])
    else:skip('evaluation')
    if args.browser:run('browser',[py,'-m','scripts.smoke_browser'])
    else:skip('browser')
    (out/'status.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
    return int(any(c['status']=='NOT PASSED' for c in checks))
if __name__=='__main__':raise SystemExit(main())
