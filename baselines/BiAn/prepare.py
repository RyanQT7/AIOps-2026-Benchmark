"""Read public ZIP subset, build evidence and freeze detector without GT access."""
import argparse,csv,json,time
from datetime import datetime,timezone
from pathlib import Path
from bian_public.data import PublicStore
from bian_public.detect import detect
from bian_public.extract import sha256,extract
from bian_public.candidate_scoring_v2 import CandidateScorerV2
from bian_public.inference import make_request,taxonomy

def main():
    p=argparse.ArgumentParser(); p.add_argument('--data-root',type=Path,required=True); p.add_argument('--repo',type=Path,required=True); p.add_argument('--output',type=Path,required=True); p.add_argument('--start',required=True); p.add_argument('--end',required=True); p.add_argument('--config',type=Path,default=Path(__file__).with_name('config.example.json'))
    a=p.parse_args(); begin=time.perf_counter(); start=datetime.fromisoformat(a.start.replace('Z','+00:00')); end=datetime.fromisoformat(a.end.replace('Z','+00:00'))
    a.output.mkdir(parents=True,exist_ok=True)
    if (a.output/'requests.jsonl').exists(): raise FileExistsError('Prepared evidence already exists')
    config=json.loads(a.config.read_text()); (a.output/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    metadata=a.repo/'metadata'; telemetry=a.output/'telemetry'
    if not (a.output/'extraction.json').exists(): extract(a.data_root,a.repo,start,end,telemetry)
    window_path=a.output/'subset_window.json'
    if not window_path.exists(): window_path=a.output/'selection.json'
    window=json.loads(window_path.read_text())
    if window['start']!=a.start or window['end_exclusive']!=a.end: raise ValueError('Cached subset window mismatch')
    extraction=json.loads((a.output/'extraction.json').read_text())
    # A cached subset is valid only for exactly this interval and all 8 sites.
    for record in extraction:
        for v in record['tables'].values():
            f=telemetry/v['relative_path']
            if sha256(f)!=v['sha256']: raise ValueError('Subset cache hash mismatch')
    store=PublicStore(telemetry,metadata,start,end).load()
    if len(store.entities)!=72 or set(store.observed)!=set(store.entities): raise ValueError('Missing public node observations')
    with (metadata/'links.csv').open(encoding='utf-8-sig',newline='') as handle:
        links=list(csv.DictReader(handle))
    region_pairs=set()
    for r in links:
        if r.get('target_kind')=='node':
            source=r.get('source_node_id',r.get('source_node','')); target=r.get('target_node_id',r.get('target_node',''))
            if source and target: region_pairs.add(tuple(sorted((source.split('-')[0],target.split('-')[0]))))
    store.topology_context={'region_adjacency':['<->'.join(x) for x in sorted(region_pairs)],'regional_path':'VM -> ACCESS -> FW -> MID -> CR -> CORE -> BR -> eBGP; shared L2 attachments, not point-to-point links','source':'release metadata/links.csv and docs/NETWORK_TOPOLOGY.md','caveat':'normal design only; no root inferred from adjacency'}
    events,stats=detect(store,config['detector'])
    (a.output/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events))
    print('DETECTION',stats,flush=True)
    scorer=CandidateScorerV2(store); types=taxonomy(metadata)
    with (a.output/'requests.jsonl').open('w') as reqs:
        for e in events:
            ranked=scorer.rank(e); request=make_request(store,e,ranked,types)
            reqs.write(json.dumps({k:v for k,v in request.items() if k!='validator'},allow_nan=False)+'\n')
    manifest={'start':a.start,'end_exclusive':a.end,'prepared_at':datetime.now(timezone.utc).isoformat(),'gt_used':False,'metadata_sha256':{f.name:sha256(f) for f in metadata.iterdir() if f.is_file()},'config_sha256':sha256(a.output/'config.json'),'events_sha256':sha256(a.output/'events.jsonl'),'requests_sha256':sha256(a.output/'requests.jsonl'),'loaded':dict(store.loaded),'observed_nodes':len(store.observed),'regions':len({n.split('-')[0] for n in store.observed}),'detector':stats,'prepare_seconds':time.perf_counter()-begin,'topology_context':store.topology_context}
    (a.output/'prepared.json').write_text(json.dumps(manifest,indent=2)+'\n'); print(json.dumps(manifest),flush=True)
if __name__=='__main__': main()
