"""pymoroost single-user LAN service; standard library only."""
import base64
import secrets
import ipaddress
import hmac
import time
import hashlib
import json
import mimetypes
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit, parse_qs

WEB = Path(__file__).resolve().parent / 'web'
MANIFEST = WEB.parents[1] / 'fnos' / 'manifest'
VERSION = next(line.removeprefix('version=') for line in MANIFEST.read_text('utf8').splitlines()
               if line.startswith('version='))
GAMES = Path(os.environ.get('GAMES', '/games')).resolve()
DATA = Path(os.environ.get('DATA', '/data')).resolve()
FONT = os.environ.get('FONT', '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc')
SAVE = re.compile(r'[a-zA-Z0-9_-]{1,80}\.(?:csav|sav)', re.I)
MAX_SAVE = 16 * 1024 * 1024
MOVIE_LOCK = threading.Lock()


def child(root, rel):
    parts = rel.split('/')
    if any(not p or p in ('.', '..') or any(c in p for c in '\\:\x00') for p in parts):
        raise ValueError('invalid path')
    path = root.joinpath(*parts).resolve()
    if root not in path.parents:
        raise ValueError('outside root')
    return path


def library():
    games = {}
    for folder in sorted(GAMES.iterdir(), key=lambda p: p.name.casefold()):
        if not folder.is_dir() or folder.resolve().parent != GAMES:
            continue
        cfg = child(folder.resolve(), 'gameconfig.txt')
        if cfg.is_file():
            title = folder.name
            for line in cfg.read_text('utf-8-sig', errors='replace').splitlines():
                key, _, value = line.partition(',')
                if key.strip().lower() == 'gametitle':
                    title = value.split(r'\n')[0].strip() or title
                    break
            gid = hashlib.sha256(folder.name.encode()).hexdigest()[:24]
            games[gid] = (folder.resolve(), title)
    return games


def assets(folder):
    result = []
    for p in folder.rglob('*'):
        rel = p.relative_to(folder).as_posix()
        if any(x.startswith('.') for x in rel.split('/')) or rel.split('/')[0].lower() in ('save', 'video'):
            continue
        if p.is_file() and folder in p.resolve().parents:
            result.append({'path': rel, 'size': p.stat().st_size, 'rev': str(p.stat().st_mtime_ns)})
    return sorted(result, key=lambda x: x['path'])



def local_address(value):
    try:
        addr=ipaddress.ip_address(value); addr=getattr(addr,'ipv4_mapped',None) or addr
        return addr.is_loopback or any(addr in net for net in LAN_NETS)
    except ValueError: return False

LAN_NETS=tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','192.168.0.0/16','172.16.0.0/12','169.254.0.0/16','fc00::/7','fe80::/10'))
AUTH_SESSIONS={}; AUTH_LOCK=threading.Lock()
ACCESS_LOCK = threading.Lock()
def remote_config():
    try: return json.loads((DATA/'access.json').read_text('utf8'))
    except FileNotFoundError: return {'enabled':False}

def access_state():
    """Read under ACCESS_LOCK, persisting recovery before allowing LAN access."""
    cfg = remote_config()
    try:
        recovery = stat.S_ISREG((GAMES / 'unlock').lstat().st_mode)
    except FileNotFoundError:
        recovery = False
    if recovery and (cfg['enabled'] or cfg.get('hash')):
        cfg = {'enabled': False}
        atomic(DATA / 'access.json', json.dumps(cfg).encode())
        with AUTH_LOCK:
            AUTH_SESSIONS.clear()
    return cfg, recovery

def session_ok(handler,cfg):
    token=next((v[6:] for v in handler.headers.get('Cookie','').split('; ') if v.startswith('roost=')),'')
    with AUTH_LOCK: return AUTH_SESSIONS.get((cfg['hash'],token),0)>time.monotonic()

def preferences():
    defaults = {'pages': 2, 'font': 'game', 'theme':'system','performance':False,'barPosition':'top','barPinned':False}
    try:
        return {**defaults, **json.loads((DATA / 'preferences.json').read_text('utf8'))}
    except (FileNotFoundError, ValueError):
        return defaults


def slot_list(folder):
    result={}
    for p in folder.glob('save-??.csav'):
        if not re.fullmatch(r'save-[0-9]{2}\.csav',p.name): continue
        try:
            with p.open('rb') as f:
                stamp=os.fstat(f.fileno()).st_mtime; fields=[]
                for _ in range(3):
                    raw=f.read(2)
                    if len(raw)!=2: raise ValueError()
                    n=int.from_bytes(raw,'little');data=f.read(n)
                    if len(data)!=n: raise ValueError()
                    fields.append(data.decode('utf8',errors='replace'))
            result[p.name]=dict(time=stamp,title=fields[0],speaker=fields[1],sentence=fields[2],valid=True)
        except (OSError,ValueError): result[p.name]={'valid':False}
    return result


def appearance(gid):
    d=DATA/'appearance'/gid
    color=(d/'color').read_text('ascii') if (d/'color').is_file() else None
    return {'color':color,'coverRev':str((d/'cover.jpg').stat().st_mtime_ns) if (d/'cover.jpg').is_file() else None}


def metadata(folder):
    cfg = {}
    for line in (folder / 'gameconfig.txt').read_text('utf-8-sig', errors='replace').splitlines():
        k, _, v = line.partition(','); cfg[k.strip().lower()] = v.strip()
    match = re.fullmatch(r'(\d+)\s*,\s*(\d+)', cfg.get('imagesize',''))
    w, h = map(int, match.groups()) if match else (0, 0)
    platforms = {'s60v3':'S60v3','s60v5':'S60v5','android':'Android'}
    declared = cfg.get('platform','').lower()
    dims = tuple(sorted((w,h)))
    guess = {(240,320):'S60v3',(360,640):'S60v5'}.get(dims,'Android') if min(dims)>0 else '未知平台'
    details = cfg.get('gametitle','').split(r'\n')[1:]
    desc = cfg.get('description','') or '\n'.join(details)
    info = child(folder,'intro.txt')
    if info.is_file():
        with info.open('r',encoding='utf-8-sig',errors='replace') as f: desc = f.read(4096).strip() or desc
    return {'platform':guess,'inferred':False,'width':w,'height':h,'description':desc, 'poster':next((name for name in ('poster.webp','poster.jpg','poster.png') if child(folder,name).is_file()),None)}


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def movie(folder, name):
    if not name or '/' in name:
        raise ValueError('invalid movie')
    directory = child(folder, 'video')
    for p in sorted(directory.iterdir()):
        if (p.name.casefold() == name.casefold() or p.stem.casefold() == name.casefold()) and p.is_file() and directory in p.resolve().parents:
            return p
    raise FileNotFoundError(name)


def compatible(src, gid):
    key = hashlib.sha256(f'{src.name}:{src.stat().st_mtime_ns}:{src.stat().st_size}'.encode()).hexdigest()
    dest = DATA / 'cache' / gid / (key + '.mp4')
    with MOVIE_LOCK:
        if dest.is_file():
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix('.partial.mp4')
        try:
            audio = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=codec_name', '-of', 'csv=p=0', str(src)], timeout=30, text=True).strip()
            subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-i', str(src), '-map', '0:v:0', '-map', '0:a:0?', '-c:v', 'libx264', '-preset', 'veryfast', '-threads', '2', '-pix_fmt', 'yuv420p', '-c:a', 'copy' if audio == 'aac' else 'aac', '-movflags', '+faststart', str(tmp)], check=True, timeout=1800)
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
    return dest


class Handler(BaseHTTPRequestHandler):
    def json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def file(self, p):
        with p.open('rb') as f:
            stat = os.fstat(f.fileno())
            size = stat.st_size
            etag = f'"{stat.st_mtime_ns:x}-{size:x}"'
            if not self.headers.get('Range') and self.headers.get('If-None-Match') == etag:
                self.send_response(304)
                self.send_header('ETag', etag)
                self.end_headers()
                return
            start, end = 0, size - 1
            rng = self.headers.get('Range')
            if rng:
                m = re.fullmatch(r'bytes=(\d*)-(\d*)', rng)
                if m and any(m.groups()):
                    a, b = m.groups()
                    start = int(a) if a else max(0, size - int(b))
                    end = min(end, int(b)) if a and b else end
                else:
                    start = size
                if start >= size or end < start:
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.end_headers()
                    return
            self.send_response(206 if rng else 200)
            self.send_header('Content-Type', mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('ETag', etag)
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Length', str(end - start + 1))
            if rng:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            f.seek(start)
            left = end - start + 1
            while left:
                block = f.read(min(left, 262144))
                if not block:
                    break
                self.wfile.write(block)
                left -= len(block)

    def upload_body(self, limit):
        if self.headers.get('X-Pymoroost') != 'settings': raise ValueError('缺少请求标识')
        n=int(self.headers.get('Content-Length','-1'))
        if not 0<n<=limit: raise ValueError('文件大小不符合要求')
        raw=self.rfile.read(n)
        if len(raw)!=n: raise ValueError('传输不完整')
        return raw

    def settings(self, path):
        fonts=DATA/'fonts'
        def catalog():
            result=[]
            for f in sorted(fonts.glob('*.name')):
                if (fonts/f.stem).is_file(): result.append({'id':f.stem,'name':f.read_text('utf8')})
            if (DATA/'font.ttf').is_file(): result.append({'id':'custom','name':'旧版上传字体（font.ttf）'})
            return result
        if self.command=='GET':
            if path.endswith('/font'):
                fid=parse_qs(urlsplit(self.path).query).get('id',['custom'])[0]
                if fid=='custom': return self.file(DATA/'font.ttf')
                if not re.fullmatch(r'[0-9a-f]{64}',fid): raise ValueError('字体标识无效')
                return self.file(fonts/fid)
            return self.json({**preferences(),'fonts':catalog()})
        if path.endswith('/font'):
            name=unquote(self.headers.get('X-Font-Name','font.ttf'))
            if not re.fullmatch(r'[^/\\:\x00-\x1f]{1,120}\.(ttf|ttc|otf)',name,re.I): raise ValueError('字体文件名无效')
            raw=self.upload_body(32*1024*1024)
            if raw[:4] not in (b'OTTO',b'ttcf',bytes([0,1,0,0])): raise ValueError('字体格式无效')
            fid=hashlib.sha256(name.encode('utf8')).hexdigest()
            atomic(fonts/fid,raw);atomic(fonts/(fid+'.name'),name.encode('utf8'))
            return self.json({'id':fid,'name':name})
        obj=json.loads(self.upload_body(16384)); prev=preferences()
        if not isinstance(obj,dict) or type(obj.get('pages')) is not int or not 0<=obj['pages']<=8: raise ValueError('预取页数无效')
        if obj.get('font') not in ['game','builtin',*(f['id'] for f in catalog())]: raise ValueError('字体不存在')
        theme=obj.get('theme',prev['theme']);idle=obj.get('idle',prev.get('idle',False))
        perf=obj.get('performance',prev.get('performance',False))
        if theme not in ('system','light','dark') or type(idle) is not bool or type(perf) is not bool: raise ValueError('设置无效')
        pos=obj.get('barPosition',prev['barPosition']); pin=obj.get('barPinned',prev['barPinned'])
        if pos not in ('side','top') or type(pin) is not bool: raise ValueError('状态栏设置无效')
        atomic(DATA/'preferences.json',json.dumps(dict(pages=obj['pages'],font=obj['font'],theme=theme,idle=idle,performance=perf,barPosition=pos,barPinned=pin)).encode());return self.json({'ok':True})

    def dispatch(self):
        path = unquote(urlsplit(self.path).path)
        host=urlsplit('//'+self.headers.get('Host','')).hostname or ''
        local=local_address(self.client_address[0]) and (local_address(host) or host=='localhost' or host.endswith(('.local','.lan')) or ('.' not in host and ':' not in host))
        if path=='/health' and ipaddress.ip_address(self.client_address[0]).is_loopback and self.command=='GET': return self.json({'ok':GAMES.is_dir()},200 if GAMES.is_dir() else 503)
        with ACCESS_LOCK:
            cfg, recovery = access_state()
        if not cfg['enabled'] and not local: return self.json({'error':'外网访问未启用'},403)
        if cfg['enabled'] and cfg.get('hash') and not session_ok(self,cfg):
            if path=='/api/login' and self.command=='POST':
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4096: raise ValueError('登录信息无效')
                pw=parse_qs(self.rfile.read(n).decode()).get('password',[''])[0]
                if hmac.compare_digest(hashlib.scrypt(pw.encode(),salt=bytes.fromhex(cfg['salt']),n=16384,r=8,p=1).hex(),cfg['hash']):
                    token=secrets.token_urlsafe(32)
                    with AUTH_LOCK:
                        if len(AUTH_SESSIONS)>=512: AUTH_SESSIONS.pop(next(iter(AUTH_SESSIONS)))
                        AUTH_SESSIONS[(cfg['hash'],token)]=time.monotonic()+43200
                    self.send_response(303);self.send_header('Location','/');self.send_header('Set-Cookie','roost='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=43200'+('' if local else '; Secure'));self.end_headers();return
            if path.startswith('/api/') and path!='/api/login':return self.json({'error':'需要登录'},401)
            body=(WEB/'login.html').read_text('utf8').replace('<!--error-->','密码不正确，请重试。' if path=='/api/login' else '').encode()
            self.send_response(401);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        if path == '/api/login' and self.command == 'POST' and not cfg.get('hash'):
            self.send_response(303); self.send_header('Location', '/'); self.end_headers(); return
        if self.command=='POST': return self.json({'error':'unsupported'},405)
        if path=='/api/access':
            if self.command=='GET': return self.json({'enabled':cfg['enabled'],'protected':bool(cfg.get('hash')),'recovery':recovery})
            if not local: return self.json({'error':'请从局域网管理访问设置'},403)
            obj=json.loads(self.upload_body(2048)); enabled=obj.get('enabled');pw=obj.get('password','')
            if type(enabled) is not bool or not isinstance(pw,str): raise ValueError('参数无效')
            with ACCESS_LOCK:
                cfg, recovery = access_state()
                if recovery and enabled: return self.json({'error':'请先手动删除游戏库根目录中的 unlock 文件'},409)
                if enabled:
                    if len(pw)>128: raise ValueError('密码最多 128 个字符')
                    if not pw and cfg.get('hash') and obj.get('keepPassword') is True: return self.json({'enabled':True,'protected':True})
                    if pw:
                        salt=secrets.token_bytes(16); cfg={'enabled':True,'salt':salt.hex(),'hash':hashlib.scrypt(pw.encode(),salt=salt,n=16384,r=8,p=1).hex()}
                    else:
                        if obj.get('confirmNoPassword') is not True: raise ValueError('请确认免密访问')
                        cfg={'enabled':True}
                else: cfg={'enabled':False}
                atomic(DATA/'access.json',json.dumps(cfg).encode())
            return self.json({'enabled':enabled})
        if self.command == 'GET' and path in ('/','/index.html') and 'game' in parse_qs(urlsplit(self.path).query): return self.file(WEB / 'play.html')
        if self.command == 'GET' and path == '/health':
            return self.json({'ok': GAMES.is_dir()}, 200 if GAMES.is_dir() else 503)
        if path == '/api/about':
            if self.command == 'GET': return self.json({'version': VERSION})
            return self.json({'error': 'unsupported'}, 405)
        if not path.startswith('/api/') and self.command == 'GET':
            return self.file(child(WEB, path[1:] or 'index.html'))
        if path in ('/api/settings','/api/settings/font'): return self.settings(path)
        games = library()
        if self.command == 'GET' and path == '/api/games':
            return self.json([{'id': gid, 'name': title, **metadata(p), **appearance(gid), 'icon': child(p, 'icon.png').is_file()} for gid, (p, title) in games.items()])
        parts = path.split('/', 5)
        if len(parts) < 5 or parts[1:3] != ['api', 'games'] or parts[3] not in games:
            raise FileNotFoundError(path)
        gid, op = parts[3:5]
        rel = parts[5] if len(parts) > 5 else ''
        folder = games[gid][0]
        if op in ('cover','color') and not rel:
            d=DATA/'appearance'/gid; target=d/('cover.jpg' if op=='cover' else 'color')
            if self.command=='GET' and op=='cover': return self.file(target)
            if self.command!='PUT': raise ValueError('无效操作')
            if self.headers.get('X-Reset')=='1' and self.headers.get('X-Pymoroost')=='settings': target.unlink(missing_ok=True)
            else:
                raw=self.upload_body(4*1024*1024 if op=='cover' else 7)
                if op=='color' and not re.fullmatch(rb'#[0-9a-fA-F]{6}',raw): raise ValueError('颜色无效')
                if op=='cover' and not raw.startswith(bytes([255,216,255])): raise ValueError('封面需要 JPEG')
                atomic(target,raw)
            return self.json(appearance(gid))
        saves = DATA / 'saves' / gid
        if self.command == 'PUT':
            if op != 'saves' or not SAVE.fullmatch(rel) or self.headers.get('X-Pymoroost') != 'save':
                raise ValueError('invalid save request')
            n = int(self.headers['Content-Length'] or '-1')
            if not 0 < n <= MAX_SAVE:
                raise ValueError('invalid save size')
            data = self.rfile.read(n)
            if len(data) != n:
                raise ValueError('incomplete upload')
            atomic(saves / rel, data)
            return self.json({'saved': True})
        if op=='slots' and not rel: return self.json(slot_list(saves))
        if op == 'manifest' and not rel:
            return self.json({'assets': assets(folder), 'saves': sorted(p.name for p in saves.glob('*') if SAVE.fullmatch(p.name))})
        if op == 'assets' and rel.split('/')[0].lower() not in ('save', 'video') and not any(p.startswith('.') for p in rel.split('/')):
            return self.file(child(folder, rel))
        if op == 'font' and not rel:
            return self.file(Path(FONT))
        if op == 'saves' and SAVE.fullmatch(rel):
            return self.file(saves / rel)
        if op in ('movie', 'compatible'):
            src = movie(folder, rel)
            return self.file(src if op == 'movie' else compatible(src, gid))
        raise FileNotFoundError(path)

    def handle_request(self):
        try:
            self.dispatch()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
            self.json({'error': 'not found'}, 404)
        except ValueError as exc:
            self.json({'error': str(exc)}, 400)
        except (OSError, subprocess.SubprocessError) as exc:
            self.log_error('%s', exc)
            self.json({'error': 'NAS read, write or conversion failed'}, 500)

    do_POST = do_GET = do_PUT = handle_request


if __name__ == '__main__':
    ThreadingHTTPServer((os.environ.get('BIND', '0.0.0.0'), int(os.environ.get('PORT', 8765))), Handler).serve_forever()
