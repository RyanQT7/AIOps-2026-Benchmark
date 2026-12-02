"""Frozen BiAn v3 prompt + candidate-v2 evidence and release taxonomy."""
import csv, json, math
from pathlib import Path
from .schema import RCA_JSON_SCHEMA

def taxonomy(metadata):
    with (metadata/'fault_types.csv').open(encoding='utf-8-sig',newline='') as handle:
        return [{'major_category':r['major_category'],'sub_category':r['sub_category']} for r in csv.DictReader(handle)]


def payload(store,event,ranked,types):
    # Keep evidence compact and avoid exposing explicit rule ranks or scores.
    # All 72 public network-element IDs remain eligible.
    observations=[]
    for item in ranked[:8]:
        observations.append({k:item[k] for k in ('network_element_id','region','role')}|{'signals':[{k:s[k] for k in ('slot','family','direction','effect','persistence','recovery')} for s in item['signals'][:2]]})
    # Actual adjacency comes from public links.csv supplied by the caller;
    # do not reuse the older hard-coded, incomplete adjacency map.
    return {
        'experiment':'public telemetry adapter: causal sigma detector + candidate-v2 + BiAn32B',
        'detection_event':{k:event[k] for k in ('detection_event_id','start_time','end_time')},
        'legal_network_element_ids':store.entities,
        'candidate_observations':observations,
        'candidate_observation_note':'Only detailed for strongest raw-observation candidates; all legal IDs eligible. Missing fields are unavailable, not healthy.',
        'timeline_summary':{'pre_fault_window_minutes':15,'fault_window':[event['start_time'],event['end_time']],'post_fault_window_minutes':15,'comparison':'earliest persistent direct change and recovery; offline evidence may include up to 15 future minutes'},
        'identity_context':{
            'topology':store.topology_context,
            'interface_semantics_by_role':{'br':'ens4 inter-region eBGP; ens5 SW-CORE OSPFv3','cr':'ens4 SW-CORE; ens5 SW-MID; OSPFv3','fw':'ens4 SW-MID upstream; ens5 SW-ACCESS; static routes','VM':'ens4 SW-ACCESS; ens5 unconfigured'},
            'observation_limits':'No Syslog, application request/success/error/timeout/latency metrics, or exact per-VM service placement. NetFlow collector/endpoint byte/packet counts sum observed views and may count a flow more than once; they do not imply request failures. No service-to-host assignment may be assumed.',
            'path_join_policy':'Only public ULA address-to-interface joins. Link-local joins excluded because scope can be ambiguous.'},
        'official_fault_taxonomy':types}


def validator(legal,types):
    pairs={(r['major_category'],r['sub_category']) for r in types}
    def validate(value):
        top=value.get('top5',[]); category=value.get('classification',{})
        ids=[r.get('network_element_id') for r in top]
        if len(ids)!=5 or len(set(ids))!=5 or any(x not in legal for x in ids): raise ValueError('Need 5 unique legal root IDs')
        pair=(category.get('major'),category.get('minor'))
        if pair not in pairs:
            # A public minor with exactly one legal major has an unambiguous
            # canonical pair. Do not guess for cpu_pressure/rate_limit.
            candidates=[p for p in pairs if p[1]==category.get('minor')]
            if len(candidates)!=1: raise ValueError('Illegal or ambiguous release taxonomy pair')
            canonical=candidates[0]
            value['_taxonomy_normalization']={'from':list(pair),'to':list(canonical),'rule':'unique public minor -> canonical major; no device/GT prior'}
            category['major'],category['minor']=canonical
        if category.get('root_cause') not in legal: raise ValueError('Illegal classification root')
        for r in [*top,category]:
            if not isinstance(r.get('confidence'),(int,float)) or not math.isfinite(r['confidence']) or not 0<=r['confidence']<=1: raise ValueError('Invalid confidence')
        return value
    return validate


def make_request(store,event,ranked,types):
    return {'request_id':event['detection_event_id'],'role':'BiAn-RCA-Classification','prompt_name':'bian_v3_rca_classification','prompt_version':'bian-v3-llm-rca-classification-v1','json_schema':RCA_JSON_SCHEMA,'payload':payload(store,event,ranked,types),'validator':validator(store.entities,types)}


def prediction(event,model):
    return {'prediction_id':event['detection_event_id'],'start_time':event['start_time'],'end_time':event['end_time'],
        'root_cause_top5':[{'rank':i,'network_element_id':v['network_element_id']} for i,v in enumerate(model['top5'],1)],
        'fault_category':{'major_category':model['classification']['major'],'sub_category':model['classification']['minor']}}
