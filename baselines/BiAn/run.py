"""One command: release ZIP -> events -> BiAn32B -> frozen predictions."""
import argparse,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser(); p.add_argument('--data-root',required=True); p.add_argument('--repo',required=True); p.add_argument('--model',required=True); p.add_argument('--output',type=Path,required=True); p.add_argument('--start',default='2026-10-01T04:00:00Z'); p.add_argument('--end',default='2026-10-01T10:00:00Z'); p.add_argument('--gpus',default='0,1'); p.add_argument('--config',type=Path,default=Path(__file__).with_name('config.example.json'))
a=p.parse_args(); root=Path(__file__).resolve().parent
def run(file,*args): subprocess.run([sys.executable,str(root/file),*map(str,args)],check=True)
run('prepare.py','--data-root',a.data_root,'--repo',a.repo,'--output',a.output,'--start',a.start,'--end',a.end,'--config',a.config)
run('predict.py','--output',a.output,'--model',a.model,'--gpus',a.gpus)
