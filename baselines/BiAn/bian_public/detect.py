"""Five-sigma statistical detector for this public benchmark adapter.

It uses rolling median/MAD scales and metric-semantic floors. It is separate
from BiAn RCA and does not use fault categories or root-role signatures.
"""
from collections import defaultdict, deque
from datetime import timedelta
from .core import finite, median, mad
from .candidate_scoring_v2 import CandidateScorerV2


def detect(store, config):
    hits=defaultdict(lambda:defaultdict(set)); points=0
    window=config['window_minutes']; minimum=config['minimum_valid_samples']
    for (entity,slot),arr in sorted(store.features.items()):
        # NetFlow volume is RCA context. It never supplies service error labels.
        if slot.startswith('netflow:'): continue
        history=deque(maxlen=window)
        for i,x in enumerate(arr):
            # Strict time window; anomalous samples do not enter baseline.
            while history and history[0][0]<i-window: history.popleft()
            abnormal=False
            if finite(x) and len(history)>=minimum:
                hist=[v for _,v in history]; center=median(hist)
                # Public cpu_usage is percentage, even when the normal
                # baseline happens to stay below 2. Do not infer fraction units.
                floor=5.0 if slot=='node:cpu_usage' else CandidateScorerV2._metric_floor(slot,center,hist)
                scale=max(mad(hist,center)*1.4826,floor)
                abnormal=abs(x-center)>config['threshold_sigma']*scale and CandidateScorerV2._abnormal_direction(slot,x-center)
            if abnormal:
                hits[entity][i].add(slot); points+=1
            elif finite(x): history.append((i,x))
    # Keep persistent runs per entity. Never transitively join across devices.
    events=[]
    for entity,minute_hits in sorted(hits.items()):
        runs=[]; cur=[]
        for i in sorted(minute_hits):
            if cur and i-cur[-1]>config['merge_gap_minutes']+1: runs.append(cur); cur=[]
            cur.append(i)
        if cur: runs.append(cur)
        for run in runs:
            if len(run)<config['min_persistence']: continue
            # Split by elapsed index and enforce the configured duration cap.
            for start in range(run[0],run[-1]+1,config['max_event_minutes']):
                stop=min(run[-1],start+config['max_event_minutes']-1)
                active=[i for i in run if start<=i<=stop]
                if len(active)<config['min_persistence']: continue
                a,b=active[0],active[-1]
                events.append({'trigger_entity':entity,'start_idx':a,'end_idx':b,'trigger_slots':sorted(set().union(*(minute_hits[i] for i in active))),
                    'start_time':(store.start+timedelta(minutes=a)).isoformat().replace('+00:00','Z'),
                    'end_time':(store.start+timedelta(minutes=b+1)).isoformat().replace('+00:00','Z')})
    events.sort(key=lambda e:(e['start_idx'],e['trigger_entity'],e['end_idx']))
    for i,e in enumerate(events,1): e['detection_event_id']=f'public-{i:05d}'
    return events,{'point_anomalies':points,'events':len(events),'features':len(store.features),'warmup_minutes':minimum}
