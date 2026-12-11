"""Build a local fnOS package only from an image that passed the Compose smoke test."""
import argparse
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = next(line.removeprefix('version=') for line in (ROOT / 'fnos/manifest').read_text('utf8').splitlines()
               if line.startswith('version='))
IMAGE = f'pymoroost:{VERSION}-stable'

def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)

def release(fnpack, port):
    out = ROOT / 'dist' / 'stable'; out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); games = tmp / 'games'; game = games / 'smoke'; game.mkdir(parents=True)
        (game / 'gameconfig.txt').write_text('gametitle,smoke\n', encoding='utf8')
        env = dict(os.environ, GAMES_DIR=str(games), PORT=str(port))
        compose = ['docker','compose','--project-name','pymoroost-release-test','-f',str(ROOT/'compose.yaml')]
        url = f'http://127.0.0.1:{port}'
        def get(path):
            with urllib.request.urlopen(url + path, timeout=10) as r: return r.read()
        try:
            run(compose + ['up','--build','-d','--wait'],env=env)
            assert json.loads(get('/api/about')) == {'version': VERSION}
            gid = json.loads(get('/api/games'))[0]['id']; base = '/api/games/' + gid
            assert get('/runtime/cpymo.wasm')[:4] == b'\x00asm'
            assert get(base+'/font')[:4] in (b'ttcf',b'\x00\x01\x00\x00',b'OTTO')
            assert get('/runtime/cpymo.js') and json.loads(get(base+'/manifest'))['assets']
            for n in (1,2):
                req = urllib.request.Request(url+base+f'/saves/save-0{n}.csav',data=bytes([n]),method='PUT',headers={'X-Pymoroost':'save'})
                with urllib.request.urlopen(req,timeout=5) as res: assert res.status == 200
            run(compose + ['up','-d','--force-recreate','--wait'],env=env)
            for n in (1,2): assert get(base+f'/saves/save-0{n}.csav') == bytes([n])
            image = json.loads(subprocess.check_output(['docker','image','inspect',IMAGE]))[0]
            if (image['Os'],image['Architecture']) != ('linux','amd64'): raise RuntimeError('need linux/amd64')
            pkg=tmp/'pymoroost'; shutil.copytree(ROOT/'fnos',pkg)
            with (pkg/'app/image.tar.gz').open('wb') as raw:
                with gzip.GzipFile(fileobj=raw,mode='wb',compresslevel=1) as gz:
                    with subprocess.Popen(['docker','image','save',IMAGE],stdout=subprocess.PIPE) as proc:
                        shutil.copyfileobj(proc.stdout,gz)
                        if proc.wait(): raise RuntimeError('docker image save failed')
            # fnpack expects executable lifecycle scripts and application icons.
            for p in (pkg/'cmd').iterdir(): p.chmod(0o755)
            run([fnpack,'build','--nosign'],cwd=pkg)
            candidates=list(tmp.rglob('*.fpk'))
            if len(candidates)!=1: raise RuntimeError(f'expected a single FPK: {candidates}')
            target=out/f'pymoroost-{VERSION}-amd64.fpk'; shutil.copyfile(candidates[0],target)
            digest=hashlib.sha256()
            with target.open('rb') as f:
                for buf in iter(lambda:f.read(1024*1024),b''): digest.update(buf)
            target.with_suffix('.fpk.sha256').write_text(digest.hexdigest()+'  '+target.name+'\n',encoding='ascii')
            print(target, image['Id'])
        except Exception:
            subprocess.run(compose+['logs','--tail','30'],env=env)
            cid=subprocess.run(compose+['ps','-aq'],env=env,capture_output=True,text=True).stdout.strip()
            if cid: subprocess.run(['docker','inspect','--format','{{json .State.Health}}',cid])
            raise
        finally:
            # Only release-test fixtures use this project/volume.
            run(compose+['down','-v'],env=env)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--fnpack',default='fnpack'); p.add_argument('--port',type=int,default=18765); a=p.parse_args()
    release(a.fnpack,a.port)
