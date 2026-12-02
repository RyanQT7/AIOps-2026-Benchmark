"""Local BF16 BiAn inference without reading ground truth."""
import argparse,json,os,time,sys,subprocess
from datetime import datetime,timezone
from pathlib import Path
from bian_public.extract import sha256
from bian_public.backend import GenerationConfig,VLLM32BBackend
from bian_public.inference import validator,prediction


def main():
    p=argparse.ArgumentParser(); p.add_argument('--output',type=Path,required=True); p.add_argument('--model',type=Path,required=True); p.add_argument('--gpus',default='0,1'); a=p.parse_args()
    ids=[int(x) for x in a.gpus.split(',')]
    if not 1<=len(ids)<=3 or len(set(ids))!=len(ids): raise ValueError('Use 1 to 3 unique GPUs')
    cfg=json.loads((a.output/'config.json').read_text()); model=cfg['model']
    if len(ids)!=model['tensor_parallel_size']: raise ValueError('GPU count must match TP')
    if (a.output/'FROZEN.json').exists(): raise FileExistsError('Predictions already frozen')
    prepared=json.loads((a.output/'prepared.json').read_text())
    for filename,key in [('requests.jsonl','requests_sha256'),('events.jsonl','events_sha256'),('config.json','config_sha256')]:
        if sha256(a.output/filename)!=prepared[key]: raise ValueError('Prepared evidence/config changed')
    requests=[json.loads(x) for x in (a.output/'requests.jsonl').read_text().splitlines() if x]
    events=[json.loads(x) for x in (a.output/'events.jsonl').read_text().splitlines() if x]
    for r in requests: r['validator']=validator(r['payload']['legal_network_element_ids'],r['payload']['official_fault_taxonomy'])
    os.environ['CUDA_VISIBLE_DEVICES']=a.gpus
    for key,value in {'VLLM_NO_USAGE_STATS':'1','VLLM_ENABLE_V1_MULTIPROCESSING':'0','NCCL_IB_DISABLE':'1','NCCL_P2P_DISABLE':'1','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'}.items(): os.environ.setdefault(key,value)
    # Use local network interface if supplied; no hard-coded server NIC.
    bundled=Path(sys.prefix)/'lib'/f'python{sys.version_info.major}.{sys.version_info.minor}'/'site-packages/nvidia/cu13'
    if (bundled/'bin/nvcc').exists(): os.environ.setdefault('CUDA_HOME',str(bundled))
    os.environ['PATH']=str(Path(sys.prefix)/'bin')+os.pathsep+os.environ['PATH']
    gen=GenerationConfig(**{k:model[k] for k in ('max_input_tokens','max_new_tokens','temperature','top_p','retries','seed')})
    backend=VLLM32BBackend(a.model,config=gen,prompt_dir=Path(__file__).parent/'prompts',tensor_parallel_size=model['tensor_parallel_size'],gpu_memory_utilization=model['gpu_memory_utilization'],max_model_len=model['max_model_len'],max_num_seqs=model['max_num_seqs'],enforce_eager=True,disable_custom_all_reduce=True,raw_output_dir=a.output/'raw_model',physical_gpu_ids=ids)
    started=time.perf_counter(); started_at=datetime.now(timezone.utc).isoformat()
    # Check prompt size before GPU allocation; never silently truncate data.
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(a.model,local_files_only=True,trust_remote_code=False)
    backend._tokenizer=tok
    tokens=[len(tok.encode(backend._prompt(r['prompt_name'],r['payload'],None))) for r in requests]
    if any(n>model['max_input_tokens'] or n+model['max_new_tokens']>model['max_model_len'] for n in tokens): raise ValueError(f'Prompt too long: max={max(tokens)}')
    (a.output/'input_check.json').write_text(json.dumps({'requests':len(tokens),'input_tokens_min':min(tokens,default=0),'input_tokens_max':max(tokens,default=0),'model':str(a.model),'gpus':ids},indent=2)+'\n')
    print('INPUT CHECK',len(tokens),'max_tokens',max(tokens,default=0),flush=True)
    session={'model':str(a.model.resolve()),'requests_sha256':prepared['requests_sha256'],'config_sha256':prepared['config_sha256'],'prompt_sha256':sha256(Path(__file__).parent/'prompts/bian_v3_rca_classification.txt')}
    session_path=a.output/'inference_session.json'
    if session_path.exists() and json.loads(session_path.read_text())!=session: raise ValueError('Checkpoint model/config/input mismatch')
    session_path.write_text(json.dumps(session,indent=2)+'\n')
    checkpoint=a.output/'model_outputs.jsonl'; existing={}
    if checkpoint.exists():
        for line in checkpoint.read_text().splitlines():
            r=json.loads(line); existing[r['request_id']]=r['output']
    recovered=[]
    for request in requests:
        if request['request_id'] in existing: continue
        raw_path=a.output/'raw_model'/f"{request['request_id']}_attempt1.json"
        if not raw_path.exists(): continue
        try:
            raw=json.loads(raw_path.read_text())
            recovered_value=request['validator'](json.loads(raw['raw_output']))
        except (ValueError,TypeError,KeyError): continue
        existing[request['request_id']]=recovered_value
        recovered.append({'request_id':request['request_id'],'output':recovered_value,'recovered_from_first_attempt':raw_path.name})
    if recovered:
        with checkpoint.open('a') as handle:
            for row in recovered: handle.write(json.dumps(row)+'\n')
        print('RECOVERED FIRST ATTEMPTS',len(recovered),flush=True)
    resumed_count=len(existing)
    for offset in range(0,len(requests),model['batch_size']):
        batch=[r for r in requests[offset:offset+model['batch_size']] if r['request_id'] not in existing]
        if not batch: continue
        outputs=backend.generate_json_batch(batch,max_new_tokens=model['max_new_tokens'],allow_partial=False)
        with checkpoint.open('a') as f:
            for r,v in zip(batch,outputs):
                existing[r['request_id']]=v; f.write(json.dumps({'request_id':r['request_id'],'output':v})+'\n'); f.flush()
        print('MODEL',min(offset+model['batch_size'],len(requests)),'/',len(requests),flush=True)
    rows=[prediction(e,existing[e['detection_event_id']]) for e in events]
    path=a.output/'predictions.jsonl'
    if path.exists(): raise FileExistsError(path)
    path.write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows))
    all_calls=[json.loads(f.read_text()) for f in sorted((a.output/'raw_model').glob('*.json'))]
    (a.output/'model_calls.json').write_text(json.dumps(all_calls,indent=2)+'\n')
    all_peaks={}
    for call in all_calls:
        for gpu,memory in call.get('gpu_memory_mib',{}).items(): all_peaks[gpu]=max(memory,all_peaks.get(gpu,0))
    manifest=backend.model_manifest(); manifest['peak_gpu_memory_mib']=all_peaks
    code_root=Path(__file__).parent
    frozen={'frozen_at':datetime.now(timezone.utc).isoformat(),'inference_started_at':started_at,'prediction_sha256':sha256(path),'predictions':len(rows),'ground_truth_read':False,'model':manifest,'inference_seconds':time.perf_counter()-started,'backend_attempts':len(all_calls),'resumed_checkpoint_requests':resumed_count,'taxonomy_normalizations':sum('_taxonomy_normalization' in v for v in existing.values()),'validation_errors':sum(c.get('error') is not None for c in all_calls),'fallbacks':0,'config_sha256':sha256(a.output/'config.json'),'requests_sha256':sha256(a.output/'requests.jsonl'),'source_sha256':{str(f.relative_to(code_root)):sha256(f) for f in sorted(code_root.rglob('*')) if f.is_file() and f.suffix in ('.py','.txt','.json') and '__pycache__' not in str(f)},'model_config_sha256':{n:sha256(a.model/n) for n in ('config.json','tokenizer_config.json','model.safetensors.index.json') if (a.model/n).exists()}}
    (a.output/'FROZEN.json').write_text(json.dumps(frozen,indent=2)+'\n'); path.chmod(0o444)
    print('PREDICTIONS FROZEN',frozen['prediction_sha256'],flush=True)
if __name__=='__main__': main()
