"""Local Docker Desktop demo. Run python finora_docker.py from the project root."""
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

root=Path(__file__).resolve().parent
keys=Path.home()/'.finora'/'docker19'
docker=shutil.which('docker')
if not docker and os.name=='nt':
    for base,folder in [('LOCALAPPDATA','Programs/DockerDesktop'),('ProgramFiles','Docker/Docker')]:
        exe=Path(os.environ.get(base,''))/folder/'resources/bin/docker.exe'
        if exe.is_file():
            docker=str(exe)
            break
if not docker:
    raise SystemExit('Open Docker Desktop and restart VS Code.')
env=dict(os.environ,FINORA_KEYS=keys.as_posix())
def run(*args):
    result=subprocess.run([docker,'compose','--env-file','deploy/compose.env','-f','compose.yaml',*args],cwd=root,env=env)
    if result.returncode:
        raise SystemExit(result.returncode)

mode=sys.argv[1:] or ['up']
if mode not in (['up'],['status'],['stop'],['logs'],['analyst']):
    raise SystemExit('Options: up, status, logs, stop, analyst')
if mode==['up']:
    for name in ['data/raw/finora_demo/customers.csv','data/processed/clean_transactions.csv','reports/analytics/dashboard.json',
                 'reports/segmentation/segment_summary.csv','reports/forecast/metrics.json','reports/fraud/metrics.json',
                 'reports/explanations/review.json','reports/forecast/forecast.csv','reports/segmentation/metrics.json']:
        if not (root/name).is_file():
            raise SystemExit('Missing local snapshot: '+name)
    keys.mkdir(parents=True,exist_ok=True,mode=0o700)
    for name,prefix in [('admin',''),('appconfig','FINORA_DB_PASSWORD=')]:
        file=keys/name
        if not file.exists():
            with file.open('x',encoding='ascii') as f:
                f.write(prefix+secrets.token_urlsafe(36))
    run('config','--quiet')
    run('up','--build','-d')
    run('ps','-a')
    print('Once web is healthy open http://127.0.0.1:8019/app and register a new Docker viewer.')
elif mode==['analyst']:
    run('exec','web','python','finora_auth.py',input('Registered Docker username: ').strip(),'analyst')
elif mode==['status']:
    run('ps','-a')
elif mode==['stop']:
    run('down')
else:
    run('logs','--tail','35','web','seed')
