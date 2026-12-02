"""Filter release ZIP streams without extracting full partitions; retain raw rows."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime, timezone
import csv, hashlib, io, json, zipfile


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(4<<20),b''): h.update(block)
    return h.hexdigest()


def extract(data_root, repo, start, end, output):
    output.mkdir(parents=True,exist_ok=True)
    with (repo/'manifest.csv').open(encoding='utf-8-sig',newline='') as handle:
        manifest=list(csv.DictReader(handle))
    # Public manifest determines partitions, never labels.
    selected=[r for r in manifest if r['phase']=='3' and datetime.fromisoformat(r['start_utc'].replace('Z','+00:00'))<end and datetime.fromisoformat(r['end_utc'].replace('Z','+00:00'))>start]
    if len({r['site_code'] for r in selected}) != 8: raise ValueError('Window must cover all eight sites')
    lo=start.strftime('%Y-%m-%d %H:%M:%S').encode(); hi=end.strftime('%Y-%m-%d %H:%M:%S').encode()
    def one(r):
        # Archive naming from manifest, with no internal-data fallback.
        name=r.get('archive_name') or r.get('archive') or r.get('filename')
        if not name: raise ValueError(f'Unrecognized manifest columns: {list(r)}')
        candidates=list(data_root.glob('**/'+name))
        if len(candidates)!=1: raise ValueError(f'Expected one release archive: {name}')
        path=candidates[0]
        if path.stat().st_size!=int(r['archive_bytes']): raise ValueError('Archive size differs from release manifest')
        info={'archive':name,'sha256':sha256(path),'tables':{}}
        with zipfile.ZipFile(path) as z:
            for member in z.infolist():
                if member.is_dir(): continue
                base=Path(member.filename).name
                if not base.endswith('.csv'): raise ValueError('Unexpected release member')
                if not any(base.startswith(t) for t in ('node_metrics','interface_metrics','routing_metrics','netflow_5tuple_minute_readable')): raise ValueError(f'Unexpected telemetry {base}')
                target=output/r['site_code']/name.removesuffix('.zip')/base
                target.parent.mkdir(parents=True,exist_ok=True)
                if target.exists(): raise FileExistsError(target)
                count=0; scanned=0
                with z.open(member) as f, target.open('wb') as out:
                    out.write(f.readline())
                    for line in f:
                        scanned+=1
                        stamp=line[:19]
                        if lo<=stamp<hi:
                            out.write(line); count+=1
                info['tables'][member.filename]={'rows':count,'scanned_rows':scanned,'bytes':target.stat().st_size,'relative_path':str(target.relative_to(output)),'sha256':sha256(target)}
        print('extracted',name,{Path(k).name:v['rows'] for k,v in info['tables'].items()},flush=True)
        return info
    (output.parent/'subset_window.json').write_text(json.dumps({'start':start.isoformat().replace('+00:00','Z'),'end_exclusive':end.isoformat().replace('+00:00','Z')})+'\n')
    with ThreadPoolExecutor(max_workers=4) as pool: records=list(pool.map(one,selected))
    (output.parent/'extraction.json').write_text(json.dumps(records,indent=2)+'\n')
    return records
