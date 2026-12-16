"""Headless verification, paired evaluation, and local API entry point."""
import argparse
import json
from pathlib import Path
from .scenarios import run_scenario, RUNNERS


def write_json(path,data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8') as stream:
        json.dump(data,stream,allow_nan=False,indent=2)


def main(argv=None):
    parser=argparse.ArgumentParser(description='MAC simulation — engine, paired evaluation and local web lab')
    parser.add_argument('--scenario',choices=(*RUNNERS,'CUSTOM','TRAFFIC'),help='Run one scenario; default runs the original presets')
    parser.add_argument('--seed',type=int,help='Deterministic seed (default 0)')
    parser.add_argument('--export-trace',nargs='?',const='trace.json',type=Path,help='Strict JSON trace; paired mode also writes -baseline.json')
    parser.add_argument('--compare-baseline',action='store_true',help='Run fair paired comparison')
    parser.add_argument('--config',type=Path,help='JSON RunConfig for custom inputs and timed faults')
    parser.add_argument('--results',type=Path,help='Write evaluation summary as JSON')
    parser.add_argument('--serve-web',action='store_true',help='Serve the local API and built UI when available')
    parser.add_argument('--port',type=int,default=8000,help='Local web port (default 8000)')
    args=parser.parse_args(argv)
    if args.serve_web:
        if any((args.scenario,args.seed is not None,args.export_trace,args.compare_baseline,args.config,args.results)):
            parser.error('--serve-web cannot be combined with simulation flags')
        if not 1024<=args.port<=65535: parser.error('port must be between 1024 and 65535')
        try: import uvicorn
        except ImportError: parser.error('Install web dependencies: pip install -r requirements.txt')
        uvicorn.run('backend.main:app',host='127.0.0.1',port=args.port,workers=1)
        return 0
    if args.seed is not None and not 0<=args.seed<=2**32-1: parser.error('seed outside [0, 2^32-1]')
    if args.export_trace and not (args.scenario or args.config): parser.error('--export-trace requires one scenario or --config')
    if args.compare_baseline or args.config or args.results or args.scenario in ('CUSTOM','TRAFFIC'):
        from .evaluation import Experiment
        from .run_config import RunConfig
        from pydantic import ValidationError
        try:
            if args.config:
                payload=json.loads(args.config.read_text(encoding='utf-8'))
                if not isinstance(payload,dict): raise ValueError('config must be a JSON object')
                if args.scenario: payload['scenario']=args.scenario
                if args.seed is not None: payload['seed']=args.seed
                if args.compare_baseline: payload['compare_baseline']=True
                configs=[RunConfig.model_validate(payload)]
            else:
                configs=[RunConfig(scenario=k,seed=args.seed or 0,compare_baseline=args.compare_baseline) for k in ((args.scenario,) if args.scenario else RUNNERS)]
        except (OSError,ValueError,ValidationError) as exc: parser.error(str(exc))
        results=[]
        for cfg in configs:
            e=Experiment(cfg).run(); r=e.result(); results.append(r)
            print(json.dumps(r,allow_nan=False,indent=2))
            if args.export_trace:
                write_json(args.export_trace,e.document())
                if e.baseline:
                    other=args.export_trace.with_name(args.export_trace.stem+'-baseline'+args.export_trace.suffix)
                    write_json(other,e.document('baseline'))
        if args.results: write_json(args.results,results[0] if len(results)==1 else results)
        # Evaluation reports outcomes, including collisions, without pretending
        # a collision is a software test failure or hiding it from the user.
        return 0
    passed=[]
    for key in (args.scenario,) if args.scenario else RUNNERS:
        result=run_scenario(key,seed=args.seed or 0)
        passed.extend(p for _,p in result.checks)
        if args.export_trace:
            args.export_trace.parent.mkdir(parents=True,exist_ok=True)
            result.simulation.export_trace(args.export_trace)
            print(f'Trace saved: {args.export_trace}')
    print(f'RESULT: {sum(passed)}/{len(passed)} checks passed')
    return 0 if all(passed) else 1

if __name__=='__main__':
    raise SystemExit(main())
