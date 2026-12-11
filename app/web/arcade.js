'use strict';
const detail=$('#detail'),settingsEl=$('#settings');let curId=null,current=null;
function showGame(g){if(!g)return;current=g;const rgb=rgbOf(g);['--cr','--cg','--cb'].forEach((k,i)=>document.documentElement.style.setProperty(k,rgb[i]));$('#heroTitle').textContent=g.title;$('#heroEn').textContent='PyMO Library';$('#heroTags').replaceChildren(...[g.platform+(g.inferred?' · 推测':''),g.width?g.width+' × '+g.height:null].filter(Boolean).map(t=>{const s=document.createElement('span');s.className='hero-tag';s.textContent=t;return s;}));$('#heroMeta').textContent=g.description||'';updateBackdrop(g);}
let artGeneration=0,artKey='';
async function updateBackdrop(g){const src=posterOf(g),icon=iconOf(g),key=[g.id,src,icon].join('|');if(key===artKey)return;artKey=key;const gen=++artGeneration;const bg=$('#bg'),big=$('#bigIcon');const image=new Image();image.alt='';image.src=src||icon;try{await image.decode();}catch{if(gen!==artGeneration)return;image.src=icon;srcFailed();return;}if(gen!==artGeneration)return;
 const prev=bg.querySelector('.poster.show');if(src){const layer=document.createElement('div');layer.className='poster';layer.style.backgroundImage='url("'+src+'")';bg.insertBefore(layer,bg.querySelector('.veil'));void layer.offsetWidth;layer.classList.add('show');}else{big.replaceChildren(image);}bg.classList.toggle('poster-on',!!src);if(prev){prev.classList.remove('show');setTimeout(()=>prev.remove(),750);}
 function srcFailed(){big.replaceChildren(image);bg.classList.remove('poster-on');for(const l of bg.querySelectorAll('.poster.show')){l.classList.remove('show');setTimeout(()=>l.remove(),750);}}}

function play(g){if(g)location.assign('/?game='+encodeURIComponent(g.id));}
function bindTiles(){for(const el of inner.querySelectorAll('.tile')){const focusTile=()=>setFocus(+el.dataset.s,+el.dataset.r||0,+el.dataset.c||0);el.onmouseenter=el.onfocus=focusTile;el.onclick=()=>openDetail(el.dataset.id);}}
function openDetail(id){const g=GAMES.find(g=>g.id===id);if(!g)return;curId=id;$('#tunePanel').classList.remove('open');$('#tuneBtn').setAttribute('aria-expanded','false');$('#artMsg').textContent='';$('#resetCover').hidden=!g.coverRev;$('#dleft').innerHTML=artHTML(g,true);$('#dTitle').textContent=g.title;$('#dTags').textContent=[g.platform,g.width?g.width+' × '+g.height:''].filter(Boolean).join(' · ');$('#dDesc').textContent=g.description||'暂无介绍';detail.classList.add('open');$('#startDetail').focus();}
function closeDetail(){detail.classList.remove('open');inner.querySelector('.tile.focus')?.focus();curId=null;}
$('#startDetail').onclick=()=>play(GAMES.find(g=>g.id===curId));detail.onclick=e=>{if(e.target.closest('[data-close]'))closeDetail();};
const media=matchMedia('(prefers-color-scheme:light)');let theme='dark';function applyTheme(t){theme=t;document.documentElement.dataset.theme=t==='system'?(media.matches?'light':'dark'):t;}media.onchange=()=>applyTheme(theme);
function section(id){
  settingsEl.querySelectorAll('[data-sec]').forEach(el=>{
    const active=el.dataset.sec===id;
    el.classList.toggle('on',active);
    if(el.matches('button')){
      if(active)el.setAttribute('aria-current','true');
      else el.removeAttribute('aria-current');
    }
  });
  $('#prefs').hidden=id==='about';
  if(id==='about')loadAboutVersion();
  if(id==='access')refreshAccess().catch(e=>$('#accessState').textContent=e.message);
}
$('#sNav').onclick=e=>{const b=e.target.closest('button');if(b)section(b.dataset.sec);};
let aboutVersionRequested=false;
async function loadAboutVersion(){
  if(aboutVersionRequested)return;
  aboutVersionRequested=true;
  const version=$('#aboutVersion');
  version.textContent='正在读取…';
  try{
    const r=await fetch('/api/about');
    if(!r.ok)throw Error('无法读取版本');
    const about=await r.json();
    if(!about.version)throw Error('缺少版本');
    version.textContent=about.version;
  }catch{
    version.textContent='无法读取版本';
    aboutVersionRequested=false;
  }
}
async function loadPrefs(){const r=await fetch('/api/settings');if(!r.ok)throw Error('无法读取设置');const p=await r.json();applyTheme(p.theme);$('#barPosition').value=p.barPosition||'top';$('#theme').value=p.theme;$('#pages').value=p.pages;$('#count').value=p.pages;const font=$('#font');while(font.options.length>2)font.remove(2);for(const f of p.fonts||[])font.add(new Option(f.name,f.id));font.value=p.font;$('#idle').checked=!!p.idle;$('#performance').checked=!!p.performance;document.documentElement.dataset.performance=String(!!p.performance);$('#saveprefs').disabled=false;}
$('#btnSettings').onclick=()=>{settingsEl.classList.add('open');const active=$('#sNav button.on');active.focus();if(active.dataset.sec==='access')refreshAccess().catch(e=>$('#accessState').textContent=e.message);};settingsEl.querySelector('[data-sclose]').onclick=()=>{settingsEl.classList.remove('open');$('#btnSettings').focus();};$('#pages').oninput=()=>$('#count').value=$('#pages').value;$('#theme').onchange=()=>applyTheme($('#theme').value);$('#chooseFonts').onclick=()=>$('#fontfile').click();
$('#fontfile').onchange=async()=>{const files=[...$('#fontfile').files];if(!files.length)return;$('#chooseFonts').disabled=$('#saveprefs').disabled=true;const msg=$('#settingmsg');let ok=0;try{for(const f of files){msg.textContent='正在上传 '+f.name;if(f.size>32*1048576)throw Error(f.name+' 超过 32 MiB');const r=await fetch('/api/settings/font',{method:'PUT',headers:{'X-Pymoroost':'settings','X-Font-Name':encodeURIComponent(f.name)},body:f});if(!r.ok)throw Error(f.name+' 上传失败');const item=await r.json();const select=$('#font');if(![...select.options].some(o=>o.value===item.id))select.add(new Option(item.name,item.id));if(ok++===0)select.value=item.id;}msg.textContent=ok+' 个字体已保存到 NAS。选择字体后点击保存设置。';}catch(e){msg.textContent='已上传 '+ok+' 个；'+e.message;}finally{$('#fontfile').value='';$('#chooseFonts').disabled=$('#saveprefs').disabled=false;}};
$('#prefs').onsubmit=async e=>{e.preventDefault();const btn=$('#saveprefs');btn.disabled=true;try{const r=await fetch('/api/settings',{method:'PUT',headers:{'X-Pymoroost':'settings'},body:JSON.stringify({barPosition:$('#barPosition').value,theme:$('#theme').value,font:$('#font').value,pages:Number($('#pages').value),idle:$('#idle').checked,performance:$('#performance').checked})});if(!r.ok)throw Error('请检查字体和设置');$('#settingmsg').textContent='设置已保存到 NAS，下次启动游戏时生效。';}catch(err){$('#settingmsg').textContent=err.message;}finally{btn.disabled=false;}};
$('#tuneBtn').onclick=()=>$('#tuneBtn').setAttribute('aria-expanded',String($('#tunePanel').classList.toggle('open')));
async function changeArt(id,op,data){const r=await fetch('/api/games/'+encodeURIComponent(id)+'/'+op,{method:'PUT',headers:{'X-Pymoroost':'settings',...(data===null?{'X-Reset':'1'}:{})},body:data});if(!r.ok)throw Error('无法保存到 NAS');const g=GAMES.find(x=>x.id===id);Object.assign(g,await r.json());const selected={...focus};render();setFocus(selected.s,selected.r,selected.c,{scroll:false});if(curId===id){$('#dleft').innerHTML=artHTML(g,true);$('#resetCover').hidden=!g.coverRev;$('#artMsg').textContent='已保存到 NAS';}}
for(const color of ['#5ac8fa','#0a84ff','#bf5af2','#ff375f','#ff8a3d','#30d158',null]){const b=document.createElement('button');b.className=color?'swatch':'mini-btn';if(color)b.style.background=color;else b.textContent='默认';b.title=b.ariaLabel=color||'默认配色';b.onclick=()=>changeArt(curId,'color',color).catch(e=>$('#artMsg').textContent=e.message);$('#colors').append(b);}
$('#uploadCover').onclick=()=>$('#coverFile').click();$('#resetCover').onclick=()=>changeArt(curId,'cover',null).catch(e=>$('#artMsg').textContent=e.message);$('#coverFile').onchange=async()=>{const id=curId,f=$('#coverFile').files[0];if(!f)return;let bitmap;try{if(f.size>16*1048576)throw Error('图片不能超过 16 MiB');bitmap=await createImageBitmap(f);const k=Math.min(1,1440/Math.max(bitmap.width,bitmap.height));const c=document.createElement('canvas');c.width=Math.max(1,Math.round(bitmap.width*k));c.height=Math.max(1,Math.round(bitmap.height*k));c.getContext('2d').drawImage(bitmap,0,0,c.width,c.height);const blob=await new Promise(resolve=>c.toBlob(resolve,'image/jpeg',.86));if(!blob)throw Error('图片转换失败');await changeArt(id,'cover',blob);}catch(e){$('#artMsg').textContent=e.message;}finally{bitmap?.close();$('#coverFile').value='';}};
function keys(k){if(settingsEl.classList.contains('open')){if(k==='Escape'){settingsEl.querySelector('[data-sclose]').click();return true;}return false;}if(detail.classList.contains('open')){if(k==='Escape'){closeDetail();return true;}return false;}const d={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[k];if(d){move(...d);return true;}if(k==='Enter'&&current&&!document.activeElement.closest('button,select,input')){openDetail(current.id);return true;}return false;}
document.addEventListener('keydown',e=>{if(keys(e.key))e.preventDefault();});
let prev=0;function pad(){let p;try{p=Array.from(navigator.getGamepads?.()||[]).find(x=>x?.connected&&x.mapping==='standard');}catch{}$('#padState').textContent=p?.id||'未连接';const b=i=>p?.buttons[i]?.pressed;const m=(b(14)||p?.axes[0]<-.55?1:0)|(b(15)||p?.axes[0]>.55?2:0)|(b(12)||p?.axes[1]<-.55?4:0)|(b(13)||p?.axes[1]>.55?8:0)|(b(0)?16:0)|(b(1)?32:0);const edge=m&~prev;prev=m;if(edge&32)keys('Escape');else if(edge&16){if(detail.classList.contains('open'))$('#startDetail').click();else if(!settingsEl.classList.contains('open')&&current)openDetail(current.id);}else ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].forEach((k,i)=>{if(edge&(1<<i))keys(k);});requestAnimationFrame(pad);}requestAnimationFrame(pad);
const tick=()=>$('#clock').textContent=new Date().toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false});tick();setInterval(tick,20000);let timer;onresize=()=>{clearTimeout(timer);timer=setTimeout(layoutCards,100);};
(async()=>{loadPrefs().catch(e=>$('#settingmsg').textContent=e.message);if(location.search==='?settings')$('#btnSettings').click();try{const r=await fetch('/api/games');if(!r.ok)throw Error('无法读取游戏库');GAMES=(await r.json()).map(g=>({...g,title:g.name}));libGames=GAMES;let ids=[];try{ids=JSON.parse(localStorage.getItem('roost.recent')||'[]');}catch{}recentGames=Array.isArray(ids)?ids.map(id=>GAMES.find(g=>g.id===id)).filter(Boolean).slice(0,6):[];render();if(GAMES.length)setFocus(recentGames.length?0:1,0,0);else throw Error('游戏库为空');}catch(err){$('#heroTitle').textContent=err.message;}})();

let protectedAccess=false,recoveryMode=false;
function syncAccess(){const on=$('#remote').checked;$('#remote').disabled=recoveryMode;$('#setAccess').disabled=recoveryMode;$('#pwMode').disabled=!on;$('#pwRow').hidden=!on||$('#pwMode').value==='open';$('#pass').placeholder=protectedAccess?'留空保留现有密码':'输入访问密码';}
async function refreshAccess(){
  const r=await fetch('/api/access');if(!r.ok)throw Error('无法读取访问策略');
  const v=await r.json();
  $('#remote').checked=v.enabled;$('#pwMode').value=v.enabled&&!v.protected?'open':'password';
  protectedAccess=v.protected;recoveryMode=v.recovery;
  if(recoveryMode)$('#pass').value='';
  $('#accessState').textContent=recoveryMode?'密码恢复中：请手动删除游戏库根目录中的 unlock 文件，然后刷新页面。':v.enabled?(v.protected?'当前：密码访问':'当前：免密访问'):'当前：仅局域网';
  syncAccess();
}
$('#remote').onchange=$('#pwMode').onchange=syncAccess;
$('#setAccess').onclick=async()=>{const enabled=$('#remote').checked,open=enabled&&$('#pwMode').value==='open',pw=open?'':$('#pass').value;if(enabled&&!open&&!pw&&!protectedAccess){$('#settingmsg').textContent='请输入密码，或明确选择免密访问。';return;}if(open&&!await ask('允许免密访问？任何能连接的人都可以查看游戏和修改数据。','启用免密访问'))return;try{const r=await fetch('/api/access',{method:'PUT',headers:{'X-Pymoroost':'settings'},body:JSON.stringify({enabled,password:pw,keepPassword:!open&&protectedAccess&&!pw,confirmNoPassword:open})});if(r.status===409){await refreshAccess();throw Error('请先手动删除游戏库根目录中的 unlock 文件。');}if(!r.ok)throw Error('保存失败，请通过局域网地址修改访问策略');$('#pass').value='';if(enabled&&!open&&pw){location.reload();return;}await refreshAccess();$('#settingmsg').textContent='访问策略已保存。';}catch(e){$('#settingmsg').textContent=e.message;}};
$('#performance').onchange=()=>document.documentElement.dataset.performance=String($('#performance').checked);
