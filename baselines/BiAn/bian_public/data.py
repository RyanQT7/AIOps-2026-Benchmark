"""Public-only minute feature store. No labels, signatures, or internal files."""
from array import array
from collections import Counter
from datetime import timedelta
from pathlib import Path
import csv, ipaddress, json
from .core import number, finite

ROUTE_METRICS = {'bgp_peer_up','bgp_peer_count','bgp_peer_prefix_received','bgp_peer_prefix_sent','ospf6_neighbor_state_code','ospf6_interface_cost','ipv6_route_count','ipv6_route_exists','ipv6_default_route_changed_total','ipv6_route_change_total'}

class PublicStore:
    def __init__(self, root, metadata, start, end):
        self.root=Path(root); self.start=start; self.end=end
        self.n=int((end-start).total_seconds()/60)
        if self.n<=0: raise ValueError('Empty window')
        self.features={}; self.loaded=Counter(); self.observed={}; self.path_catalog=set()
        with (metadata/'nodes.csv').open(encoding='utf-8-sig',newline='') as handle:
            self.nodes=list(csv.DictReader(handle))
        self.entities=sorted(r['node_id'] for r in self.nodes)
        self.by_metric={(r['region_code'],r['metric_node']):r['node_id'] for r in self.nodes}
        self.by_flow={(r['region_code'],r['netflow_node_key']):r['node_id'] for r in self.nodes if r['netflow_node_key']}
        with (metadata/'interfaces.csv').open(encoding='utf-8-sig',newline='') as handle:
            self.interfaces=list(csv.DictReader(handle))
        # ULA endpoint identity only. Link-local resolution needs scope and is
        # deliberately excluded from global lookup.
        self.ips={str(ipaddress.ip_address(r['ipv6_address'])):r['node_id'] for r in self.interfaces if r['ipv6_address']}
        self.index={(start+timedelta(minutes=i)).strftime('%Y-%m-%d %H:%M'):i for i in range(self.n)}
        self.topology=json.loads((metadata/'topology.json').read_text())

    def series(self, entity, slot):
        return self.features.setdefault((entity,slot),array('d',[float('nan')])*self.n)

    def set_value(self,entity,slot,i,value,mode='last'):
        if not finite(value): return
        key=(entity,slot)
        if key not in self.features: self.features[key]=array('d',[float('nan')])*self.n
        a=self.features[key]; old=a[i]
        a[i]=value if not finite(old) or mode=='last' else min(old,value) if mode=='min' else max(old,value) if mode=='max' else old+value

    def load(self):
        ip_cache={}
        for f in sorted(self.root.glob('*/*/*.csv')):
            site=f.relative_to(self.root).parts[0]
            with f.open(encoding='utf-8-sig',newline='') as h:
                for row in csv.DictReader(h):
                    stamp=row.get('timestamp',row.get('minute_utc',''))
                    i=self.index.get(stamp[:16])
                    if i is None: continue
                    if f.name.startswith('netflow'):
                        entity=self.by_flow.get((site,row['node_key']))
                        if entity is None: raise ValueError('Non-public NetFlow collector')
                        self.loaded['netflow']+=1
                        for name in ('bytes','packets','flow_record_count'):
                            v=number(row[name])
                            if v is not None: self.set_value(entity,'netflow:collector:'+name,i,v,'sum')
                        # Observed endpoint views are not request/success/error metrics.
                        for direction,key in (('src','src_addr'),('dst','dst_addr')):
                            raw_ip=row[key]
                            if raw_ip not in ip_cache:
                                try: ip_cache[raw_ip]=self.ips.get(str(ipaddress.ip_address(raw_ip)))
                                except ValueError: ip_cache[raw_ip]=None
                            endpoint=ip_cache[raw_ip]
                            if not endpoint: continue
                            self.loaded['netflow_endpoint_views']+=1
                            for name in ('bytes','packets','flow_record_count'):
                                v=number(row[name])
                                if v is not None: self.set_value(endpoint,f'netflow:{direction}:{name}',i,v,'sum')
                        continue
                    entity=self.by_metric.get((site,row['node']))
                    if entity is None: raise ValueError(f'Non-public metric node: {site}/{row["node"]}')
                    self.observed.setdefault(entity,set()).add(f.name.split('_metrics')[0])
                    if f.name.startswith('node_metrics'):
                        family='node'; fields=[k for k in row if k not in ('timestamp','region','node','node_type')]
                        for k in fields:
                            v=number(row[k])
                            if v is not None: self.set_value(entity,'node:'+k,i,v)
                    elif f.name.startswith('interface_metrics'):
                        family='interface'
                        if row['interface_id'] not in ('ens4','ens5'): raise ValueError('Unexpected interface')
                        for k in row:
                            if k in ('timestamp','region','node','node_type','interface_id','if_role'): continue
                            v=number(row[k])
                            if v is not None: self.set_value(entity,'if:'+row['interface_id']+':'+k,i,v)
                    elif f.name.startswith('routing_metrics'):
                        family='routing'; metric=row['metric_name']; v=number(row['value'])
                        if v is not None and metric in ROUTE_METRICS:
                            mode='min' if metric in ('bgp_peer_up','bgp_peer_count','bgp_peer_prefix_received','bgp_peer_prefix_sent','ospf6_neighbor_state_code','ipv6_route_count','ipv6_route_exists') else 'max' if metric in ('ospf6_interface_cost','ipv6_default_route_changed_total','ipv6_route_change_total') else 'last'
                            self.set_value(entity,'route:'+metric,i,v,mode)
                    else: raise ValueError('Unsupported table')
                    self.loaded[family]+=1
            print('features read',site,f.name,flush=True)
        # Counter-to-delta conversion preserves missing gaps and ignores resets.
        for (entity,slot),a in self.features.items():
            if slot.endswith(('changed_total','change_total','carrier_changes')):
                prev=None
                for i,v in enumerate(a):
                    if finite(v):
                        a[i]=max(0,v-prev) if prev is not None else float('nan'); prev=v
        return self
