const sectionsEl = $('#sections');
const inner = $('#sectionsInner');
let recentGames=[];
let libGames=[];
let GRID_COLS = 6;
const isMobile = () => window.innerWidth < 900;

function tileHTML(g, attrs){
  const none = g.playedNum === 0 ? ' none' : '';
  return `<div class="tile" ${attrs} data-id="${g.id}" tabindex="0" role="button" aria-label="${escapeHTML(g.title)}">
    <div class="frame">${artHTML(g)}</div>
    <div class="label">${escapeHTML(g.title)}</div>
  </div>`;
}

function render(){
  const recentTiles = recentGames.map((g,i)=>tileHTML(g, `data-s="0" data-c="${i}" data-r="0"`)).join('');
  const libTiles = libGames.map((g,i)=>tileHTML(g, `data-s="1" data-i="${i}"`)).join('');
  inner.innerHTML = `
    <section class="sec" data-s="0">
      <div class="row-head"><h2>最近游玩</h2><span>按最近一次游玩排序</span></div>
      <div class="recentRow" id="recentRow">${recentTiles}</div>
    </section>
    <section class="sec" data-s="1">
      <div class="row-head"><h2>游戏库</h2><span>全部 ${libGames.length} 款</span></div>
      <div class="libGrid" id="libGrid">${libTiles}</div>
    </section>`;
  inner.querySelector('.sec[data-s="0"]').hidden=!recentGames.length;
  bindTiles();
  layoutCards();
}

/* 卡片尺寸与间距按屏幕自适应（测量-收缩，保证不溢出） */
let KSCALE = 1;

function applySizes(k){
  const row = $('#recentRow'), grid = $('#libGrid');
  if(!row || !grid) return;
  const homeEl = $('.home');
  const availW = sectionsEl.clientWidth - 32;
  const heroH = $('.heroText').offsetHeight;
  const padB = parseFloat(getComputedStyle(homeEl).paddingBottom) || 0;
  const availH = homeEl.clientHeight - heroH - padB - 2;

  const scale = (prefs.size === 's' ? .87 : prefs.size === 'l' ? 1.15 : 1);
  let gapR = Math.round(Math.max(8, Math.min(18, availW * 0.0102)) * scale);
  let gapG = Math.round(gapR * 0.86);
  gapR = Math.round(gapR * k);
  gapG = Math.round(gapG * k);
  const labelH = 30;

  /* 最近游玩：最多 6 个，单行等分 */
  const n = Math.max(4, recentGames.length);
  let wR = (availW - (n - 1) * gapR) / n * k;
  row.style.gridTemplateColumns = `repeat(${n}, ${wR.toFixed(2)}px)`;
  row.style.setProperty('--gap-r', gapR + 'px');
  document.documentElement.style.setProperty('--gap-r', gapR + 'px');

  /* 游戏库：优先让卡片尽量大，同时整块能放进一屏 */
  const total = libGames.length;
  let cols = 4, wG = 0;
  for(cols = 4; cols <= 12; cols++){
    const w = (availW - (cols - 1) * gapG) / cols * k;
    if(w < 96) break;
    const rows = Math.ceil(total / cols);
    if(rows * (w * 1.25 + labelH) <= availH){ wG = w; break; }
  }
  if(!wG){
    cols = Math.min(12, Math.max(4, Math.floor((availW + gapG) / 112)));
    wG = (availW - (cols - 1) * gapG) / cols * k;
  }
  GRID_COLS = cols;
  grid.style.gridTemplateColumns = `repeat(${cols}, ${wG.toFixed(2)}px)`;
  grid.style.setProperty('--gap-g', gapG + 'px');

  inner.querySelectorAll('.tile[data-s="1"]').forEach((t,i)=>{
    t.dataset.r = Math.floor(i / cols); t.dataset.c = i % cols;
  });

}

function layoutCards(){
  const row = $('#recentRow'), grid = $('#libGrid');
  if(!row || !grid) return;
  if(isMobile()){
    document.documentElement.style.removeProperty('--gap-r');
    row.style.removeProperty('--gap-r'); grid.style.removeProperty('--gap-g');
    row.style.gridTemplateColumns = ''; grid.style.gridTemplateColumns = '';
    GRID_COLS = 3;
    inner.querySelectorAll('.tile[data-s="1"]').forEach((t,i)=>{
      t.dataset.r = Math.floor(i / 3); t.dataset.c = i % 3;
    });
    return;
  }
  const homeEl = $('.home');
  const heroH = $('.heroText').offsetHeight;
  const padB = parseFloat(getComputedStyle(homeEl).paddingBottom) || 0;
  const availH = homeEl.clientHeight - heroH - padB - 2;

  KSCALE = 1;
  for(let i = 0; i < 7; i++){
    applySizes(KSCALE);
    const hs = [...inner.querySelectorAll('.sec')].map(s=>s.offsetHeight);
    if(Math.max(...hs) <= availH - 6) break;
    KSCALE *= 0.93;
  }
  syncSection();
}

/* ===================== 焦点 ===================== */
let focus = { s:0, r:0, c:0 };

function tileAt(s, r, c){
  const list = [...inner.querySelectorAll(`.tile[data-s="${s}"]`)];
  if(!list.length) return null;
  const rows = Math.max(...list.map(t=>Number(t.dataset.r))) + 1;
  const rr = Math.max(0, Math.min(r, rows - 1));
  const rowItems = list.filter(t=>Number(t.dataset.r) === rr);
  const cc = Math.max(0, Math.min(c, rowItems.length - 1));
  return rowItems[cc] || null;
}

function setFocus(s, r, c, opts){
  const scroll = !opts || opts.scroll !== false;
  const el = tileAt(s, r, c);
  if(!el) return;
  focus = { s:Number(el.dataset.s), r:Number(el.dataset.r), c:Number(el.dataset.c) };
  inner.querySelectorAll('.tile.focus').forEach(t=>t.classList.remove('focus'));
  el.classList.add('focus');
  if(scroll){
    if(isMobile()) el.scrollIntoView({ block:'nearest', inline:'nearest', behavior:'smooth' });
    else{
      const track = el.parentElement;
      const tr = track.getBoundingClientRect(), er = el.getBoundingClientRect();
      if(er.left < tr.left - 2 || er.right > tr.right + 2){
        const target = track.scrollLeft + (er.left + er.width/2) - (tr.left + tr.width/2);
        track.scrollTo({ left: Math.max(0, target), behavior:'smooth' });
      }
    }
  }
  showGame(GAMES.find(x=>x.id === el.dataset.id));
  syncSection();
}

function syncSection(){
  inner.querySelectorAll('.sec').forEach(el=>el.classList.toggle('shelf-active',Number(el.dataset.s)===focus.s));
  if(isMobile()) return;
  const secs = [...inner.querySelectorAll('.sec')];
  const sec = secs[focus.s];
  if(!sec) return;
  sectionsEl.style.height = sec.offsetHeight + 'px';
  inner.style.transform = `translateY(${-sec.offsetTop}px)`;
}

function move(dx, dy){
  if(detail.classList.contains('open') || settingsEl.classList.contains('open')) return;
  if(dy !== 0){
    if(focus.s === 0){
      if(dy > 0) setFocus(1, 0, Math.min(focus.c, GRID_COLS - 1));
      return;
    }
    if(dy < 0){
      if(focus.r > 0) setFocus(1, focus.r - 1, focus.c);
      else if(recentGames.length)setFocus(0, 0, focus.c);
      return;
    }
    const maxRow = Math.ceil(libGames.length / GRID_COLS) - 1;
    if(focus.r < maxRow) setFocus(1, focus.r + 1, focus.c);
    return;
  }
  if(focus.s === 0){
    setFocus(0, 0, Math.max(0, Math.min(focus.c + dx, recentGames.length - 1)));
    return;
  }
  setFocus(1, focus.r, focus.c + dx);
}
