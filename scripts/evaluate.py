"""Run all preset pairs and a fixed, declared stress grid; never filter failures.
Output includes all results with seeds and exact input schedules for replay.
"""
import argparse
import csv
import json
from pathlib import Path
from itertools import product
from mac_sim.evaluation import Experiment
from mac_sim.run_config import RunConfig
from mac_sim.__main__ import write_json


def cases():
    for key in ('A','B','C','F'):
        yield f'preset_{key}',RunConfig(scenario=key,seed=42)
    # Fixed full factorial grid: 2 speeds × 2 grip values × 2 obstacle distances.
    # No cherry-picking based on measured outcomes.
    for speed,mu,gap in product((60,90),(.4,.8),(50,100)):
        yield f'grid_v{speed}_mu{mu}_gap{gap}',RunConfig.model_validate({'scenario':'CUSTOM','seed':42,'duration_ms':12000,
            'speed_kmh':speed,'mu':mu,'faults':[{'t_ms':1000,'fault':{'kind':'sudden_obstacle','distance_m':gap}}]})
    custom=Path(__file__).resolve().parents[1]/'examples/custom_run.json'
    yield 'custom_dropout',RunConfig.model_validate(json.loads(custom.read_text()))
    yield 'delayed_bus',RunConfig.model_validate({'scenario':'CUSTOM','seed':42,'duration_ms':8000,'speed_kmh':90,'mu':.4,
        'delay_ms':4,'jitter_ms':3,'faults':[{'t_ms':1000,'fault':{'kind':'bus_delay','delay_ms':90,'jitter_ms':10}},
            {'t_ms':1500,'fault':{'kind':'sudden_obstacle','distance_m':80}},{'t_ms':3000,'fault':{'kind':'bus_delay','delay_ms':2,'jitter_ms':1}}]})


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path('evidence/phase2'))
    p.add_argument('--driving-model',choices=('reference-v1','footprints-v2'),default='footprints-v2')
    args=p.parse_args(); out=args.output
    out.mkdir(parents=True,exist_ok=True)
    results=[];rows=[]
    for name,config in cases():
        config=config.model_copy(update={'driving_model':args.driving_model})
        e=Experiment(config).run();r=e.result()
        if args.driving_model=='reference-v1': r['config'].pop('driving_model')
        results.append({'case':name,**r})
        row={'case':name,'scenario':config.scenario,'seed':config.seed}
        for controller in ('arbitrated','baseline'):
            data=r[controller];m=data['metrics']; timing=data['timing']
            for k in ('collision','min_distance_m','min_ttc_s','min_margin_m','stopping_time_s','peak_battery_temp_c','minimum_margin_breached'):
                row[f'{controller}_{k}']=m[k]
            row[f'{controller}_reaction_p99_ms']=timing['perception_to_command_simulated']['p99_ms']
            row[f'{controller}_bus_p99_ms']=timing['bus_delivery_simulated']['p99_ms']
            row[f'{controller}_ttl_drops']=data['ttl_drops']
        rows.append(row)
        print(f"{name}: collision={row['arbitrated_collision']}/{row['baseline_collision']}; min clearance={row['arbitrated_min_distance_m']}/{row['baseline_min_distance_m']}")
    write_json(out/'paired_evaluation.json',results)
    with (out/'paired_evaluation.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    counts={k:sum(bool(r[f'{k}_collision']) for r in rows) for k in ('arbitrated','baseline')}
    both=sum(r['arbitrated_collision'] and r['baseline_collision'] for r in rows)
    neither=sum(not r['arbitrated_collision'] and not r['baseline_collision'] for r in rows)
    print(f"{len(rows)} paired runs; collisions: {counts}; both={both}; neither={neither}")
    write_json(out/'evaluation_counts.json',{'pairs':len(rows),'collisions':counts,'both':both,'neither':neither,
        'only_arbitrated':counts['arbitrated']-both,'only_baseline':counts['baseline']-both})

if __name__=='__main__': main()
