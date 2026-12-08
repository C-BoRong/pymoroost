'use strict';
const $ = id => document.getElementById(id);
const gid = new URLSearchParams(location.search).get('game');
const base = '/api/games/' + encodeURIComponent(gid) + '/';
const enc = path => path.split('/').map(encodeURIComponent).join('/');
async function get(url, opts) {
  const res = await fetch(url, {signal:AbortSignal.timeout(opts?.method==='PUT'?30000:20000),...opts});
  if (!res.ok) throw Error('HTTP ' + res.status);
  return res;
}
function notice(msg) { $('message').textContent = msg; $('notice').hidden = !msg; $('again').hidden = true; }
function retry(msg) {
  notice(msg); $('again').hidden = false; $('leave').hidden=false;
  return new Promise(resolve => { $('again').onclick = () => { $('leave').hidden=true;notice(''); resolve(); }; });
}
let saving = false;
window.addEventListener('beforeunload', e => { if (saving) { e.preventDefault(); e.returnValue = ''; } });
window.roost = {
  async commit(name, bytes) {
    saving = true;window.roost.writing=name;
    try {
      for (;;) {
        try { await get(base + 'saves/' + enc(name), {method:'PUT',headers:{'X-Pymoroost':'save'},body:bytes}); window.roost.lastSaved=name; break; }
        catch { await retry('NAS 尚未确认 '+name+' 写入。请检查连接后重试。'); }
      }
    } finally { saving = false;window.roost.writing=null; }
  },
  async movie(name) {
    const layer = $('movie'), v = layer.querySelector('video'); layer.hidden = false;
    try {
      for (;;) {
        let done = false;
        for (const mode of ['movie','compatible']) {
          if (mode === 'compatible') notice('正在准备兼容影片…');
          const result = await new Promise(resolve => {
            let settled = false;
            const finish = ok => { if (!settled) { settled = true; resolve(ok); } };
            v.onended = () => finish(true); v.onerror = () => finish(false); $('skip').onclick = () => finish(true);
            const play = async () => {
              try { await v.play(); if (!settled) $('resume').hidden = true; }
              catch (e) { if (settled) return; if (e.name === 'NotAllowedError') { notice(''); $('resume').hidden = false; } else finish(false); }
            };
            v.onloadeddata = () => { if (!v.videoWidth) finish(false); else notice(''); }; $('resume').onclick = play;
            v.src = base + mode + '/' + enc(name); play();
          });
          v.onended = v.onerror = v.onloadeddata = null; v.pause(); v.removeAttribute('src'); v.load(); $('resume').hidden = true;
          if (result) { done = true; break; }
        }
        if (done) break;
        await retry('影片未能播放。请检查 NAS 的影片文件和转码日志。');
      }
    } finally { notice(''); layer.hidden = true; $('canvas').focus(); }
  }
};
async function loadGame() {
  $('player').hidden = false; notice('正在读取游戏…');
  const games = await (await get('/api/games')).json(); const game = games.find(g => g.id === gid);
  if (!game) throw Error('游戏不存在'); $('title').textContent = game.name; $('playingIcon').src=game.icon?base+'assets/icon.png':'/icon.png'; document.documentElement.style.setProperty('--acc',game.color || ['#5ac8fa','#30d188','#f0934a','#a790ee'][parseInt(gid.slice(-2),16)%4]);document.title=game.name+' · pymoroost';
  const manifest = await (await get(base + 'manifest')).json();
  window.roost.assetList=manifest.assets;
  const prefs=await (await get('/api/settings')).json();
  applyTheme(prefs.theme);document.documentElement.dataset.performance=String(!!prefs.performance);window.roost.prefs=prefs;applyBar(prefs);
  const pages=new RoostPages(base,prefs.pages,bytes=>{$('transfer').textContent=(bytes/1048576).toFixed(1)+' MiB';$('traffic').setAttribute('aria-label','资源传输，累计 '+$('transfer').textContent);},retry);window.roost.pages=pages;
  window.Module={canvas:$('canvas'), locateFile:p=>'/runtime/'+p,onAbort:r=>notice('引擎已停止：'+r),preRun:[()=>{
    const M=window.Module;M.addRunDependency('nas');
    (async()=>{const fs=M.FS;fs.mkdirTree('/game/save');
      const custom=!['builtin','game'].includes(prefs.font), original=manifest.assets.some(a=>['system/default.ttf','system/default.otf'].includes(a.path));
      for(const a of manifest.assets){if(prefs.font!=='game'&&['system/default.ttf','system/default.otf'].includes(a.path))continue;
        const path='/game/'+a.path;fs.mkdirTree(path.slice(0,path.lastIndexOf('/')));const node=fs.create(path,0o444);node.usedBytes=a.size;node.roostAsset=a;
      }
      if(prefs.font!=='game'||!original){notice('正在载入游戏字体…');fs.mkdirTree('/game/system');fs.writeFile('/game/system/default.ttf',new Uint8Array(await (await get(custom?'/api/settings/font?id='+encodeURIComponent(prefs.font):base+'font')).arrayBuffer()),{canOwn:true});}
      for(const s of manifest.saves)fs.writeFile('/game/save/'+s,new Uint8Array(await(await get(base+'saves/'+enc(s))).arrayBuffer()));
      notice('');$('canvas').focus();try{const old=JSON.parse(localStorage.getItem('roost.recent')||'[]');localStorage.setItem('roost.recent',JSON.stringify([gid,...(Array.isArray(old)?old:[]).filter(id=>id!==gid)].slice(0,12)));}catch{} M.removeRunDependency('nas');if(prefs.idle)pages.startIdle(manifest.assets,gid);
    })().catch(e=>notice('启动失败：'+e.message));
  }]};
  const js=document.createElement('script'); js.src='/runtime/cpymo.js'; js.onerror=()=>notice('运行时未安装或无法读取'); document.head.append(js);
}
async function leaveGame(toTitle=false){if(!window.Module?.calledRun||window.roost.ended){location.assign(toTitle?'/?game='+encodeURIComponent(gid):'/');return;}if(window.roost.exitRequested){exitOptions();return;}
 const ok=await ask(toTitle?'返回这款游戏的标题画面？不会为未保存的剧情创建新槽位。':'退出游戏并返回游戏库？尚未手动保存的剧情不会创建新的存档。',toTitle?'返回标题画面':'写回并退出','继续游玩');if(!ok)return;
 window.roost.endExternal?.();if(!$('movie').hidden)$('skip').click();window.roost.returnURL=toTitle?'/?game='+encodeURIComponent(gid):'/';window.roost.exitRequested=true;if($('again').hidden)notice('正在写回进度…');$('leave').hidden=false;window.roost.exitTimer=setTimeout(()=>{if($('again').hidden){notice('引擎仍在退出，尚未确认全部写回。');$('leave').hidden=false;}},8000);}
document.querySelector('.playbar a').onclick=e=>{e.preventDefault();leaveGame(false);};
function applyBar(p){$('player').dataset.bar=p.barPosition||'top';$('player').classList.toggle('pinned',!!p.barPinned);$('pin').setAttribute('aria-pressed',String(!!p.barPinned));$('pin').title=p.barPinned?'取消常驻':'固定状态栏';if(p.barPinned)$('player').classList.remove('bar-away');}
$('pin').onclick=async()=>{const p=window.roost.prefs;if(!p)return;$('pin').disabled=true;try{const settings=await(await get('/api/settings')).json();const next={...settings,barPinned:!p.barPinned};await get('/api/settings',{method:'PUT',headers:{'X-Pymoroost':'settings'},body:JSON.stringify(next)});Object.assign(p,next);applyBar(p);reveal();}catch(e){$('feedback').textContent='状态栏设置未保存：'+e.message;}finally{$('pin').disabled=false;}};
const canvas=$('canvas');
new MutationObserver(()=>{ if(canvas.width&&canvas.height) $('stage').style.setProperty('--ratio',String(canvas.width/canvas.height)); }).observe(canvas,{attributes:true,attributeFilter:['width','height']});
$('full').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('player').requestFullscreen();}catch{$('feedback').textContent='此窗口不支持全屏。';}};
document.addEventListener('fullscreenchange',()=>{const label=document.fullscreenElement?'退出全屏':'全屏';$('full').title=label;$('full').setAttribute('aria-label',label);});
initEngineUI(window.roost);initPlayer();loadGame().catch(e=>notice('启动失败：'+e.message));

$('floatMenu').onclick=()=>showPanel();document.addEventListener('keydown',e=>{if(e.key==='F2'&&!e.repeat){e.preventDefault();if($('panel').open)closePanel();else showPanel();}});

let barTimer;const reveal=()=>{clearTimeout(barTimer);$('player').classList.remove('bar-away');barTimer=setTimeout(()=>{if(!$('player').classList.contains('pinned')&&!document.querySelector('.playbar:hover,.playbar:focus-within')&&!$('panel').open)$('player').classList.add('bar-away');},2500);};reveal();document.addEventListener('pointermove',e=>{if(($('player').dataset.bar==='side'?e.clientX:e.clientY)<60)reveal();});document.querySelector('.playbar').addEventListener('pointerleave',reveal);document.querySelector('.playbar').addEventListener('focusout',reveal);$('panel').addEventListener('close',reveal);document.addEventListener('fullscreenchange',()=>{if(document.fullscreenElement){$('canvas').focus();$('player').classList.add('bar-away');}else reveal();});setInterval(()=>$('traffic').classList.toggle('busy',!!window.roost.pages?.active.size||!!window.roost.writing),120);
