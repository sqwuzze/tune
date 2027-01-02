const $ = s => document.querySelector(s);
/* ---------- собственные иконки: единый набор SVG, без эмодзи ---------- */
const ICON = {
  heart:    '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21.2l7.7-7.8 1.1-1.1a5.5 5.5 0 0 0 0-7.7z"/>',
  star:     '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
  play:     '<path d="M7 4.8v14.4L19 12z"/>',
  wave:     '<path d="M2 12c1.6-4.8 3.4-4.8 5 0 1.6 4.8 3.4 4.8 5 0 1.6-4.8 3.4-4.8 5 0 1.6 4.8 3.4 4.8 5 0"/>',
  zap:      '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
  save:     '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/>',
  x:        '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  plus:     '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  arrow:    '<line x1="4" y1="12" x2="20" y2="12"/><polyline points="13 5 20 12 13 19"/>',
  music:    '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  disc:     '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="3"/>',
  trash:    '<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  sliders:  '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
  list:     '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  palette:  '<circle cx="12" cy="12" r="9"/><circle cx="8.2" cy="9.6" r="1.1" fill="currentColor"/><circle cx="12" cy="7.8" r="1.1" fill="currentColor"/><circle cx="15.8" cy="9.6" r="1.1" fill="currentColor"/>',
  database: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
  globe:    '<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
  radio:    '<circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/>',
};
function ic(n, cls){ return `<svg class="ic${cls ? " " + cls : ""}" viewBox="0 0 24 24" aria-hidden="true">${ICON[n] || ""}</svg>`; }
function hydrateIcons(){   // заменяем <i data-ic="..."> в статической разметке на svg
  document.querySelectorAll("[data-ic]").forEach(el => {
    const tpl = document.createElement("template");
    tpl.innerHTML = ic(el.dataset.ic, el.dataset.cls || "");
    el.replaceWith(tpl.content.firstChild);
  });
}
hydrateIcons();
/* ---------- тема оформления: зелёная (по умолчанию), синяя или розовая ---------- */
function setTheme(name, persist){
  name = ["green", "blue", "pink"].includes(name) ? name : "green";
  document.documentElement.dataset.theme = name;
  try{ localStorage.setItem("tune-theme", name); }catch{}
  document.querySelectorAll(".theme-sw button").forEach(b => b.classList.toggle("on", b.dataset.theme === name));
  if(persist) saveSettings({theme: name});
}
const elA = new Audio(), elB = new Audio();   // два плеера: кроссфейд подмешивает следующий трек на запасном
let audio = elA;        // активный элемент — вся логика плеера работает с ним
let other = elB;        // запасной: после кроссфейда становится активным
let masterVol = 0.8;    // базовая громкость с ползунка; кроссфейд затухает вокруг неё
let xfade = null;       // {from, to, ni, dur, phase, t0, timer} — состояние идущего кроссфейда
let xfadeNo = null;     // ключ следующего трека, который не удалось подготовить — не повторяем до смены трека
let queue = [], qi = -1, playlists = [], liked = [], curTracks = [], history = [];
let src = "yt";
let likedIds = new Set();
let view = "search", currentKey = null, waveMode = false, playToken = 0, seeking = false, retryCount = 0;
let waveQueue = [], waveQi = -1, waveBuilt = false, loggedKey = null;
let settings = null;
function proxyOn(){ return !!(settings && String(settings.proxy || "").trim()); }
function streamSrc(t, refresh){       // звук через бэкенд: резолв и поток идут через один прокси-выход
  return "/api/stream?v=" + encodeURIComponent(t.url || "") +
    "&title=" + encodeURIComponent(t.title || "") + "&artist=" + encodeURIComponent(t.artist || "") +
    (refresh ? "&refresh=1" : "");
}
const MODES = [
  {label: "orig", rate: 1},
  {label: "slowed", rate: 0.85},
  {label: "sped up", rate: 1.25},
];
let modeIdx = 0;
let shuffleOn = false, repeatMode = 0;   // repeat: 0=выкл 1=один трек 2=вся очередь
let origQueue = null;                    // исходный порядок очереди для выключения шафла

function applyRate(){
  const m = MODES[modeIdx];
  const pitch = settings ? !!settings.pitch : false;
  [audio, other].forEach(el => {            // режим применяется и к активному, и к запасному плееру
    el.playbackRate = m.rate;
    el.preservesPitch = pitch;
    el.webkitPreservesPitch = pitch;
  });
  const btn = $("#rate");
  if(btn){
    btn.textContent = m.label;
    btn.classList.toggle("mod", modeIdx !== 0);
    btn.title = "Режим: " + m.label + " — нажми, чтобы переключить";
  }
}
$("#rate").onclick = () => {
  modeIdx = (modeIdx + 1) % MODES.length;
  applyRate();                  // режим живёт до обновления страницы, в настройки не пишем
};

/* ---------- шафл, повтор, горячие клавиши, Media Session ---------- */
function updateShuffleBtn(){ $("#shuffle").classList.toggle("on", shuffleOn); }
function toggleShuffle(){
  shuffleOn = !shuffleOn;
  const cur = queue[qi];
  if(shuffleOn){
    origQueue = queue.slice();
    queue = shuffle(queue.slice());
  } else if(origQueue){
    queue = origQueue.slice();
    origQueue = null;
  }
  if(cur) qi = Math.max(0, queue.indexOf(cur));   // текущий трек не прерываем
  updateShuffleBtn();
  status(shuffleOn ? "шафл включён" : "шафл выключен");
}
function updateRepeatBtn(){
  const b = $("#repeat");
  b.classList.toggle("one", repeatMode === 1);   // «1» — повтор одного трека
  b.classList.toggle("on", repeatMode !== 0);
  b.title = "Повтор (R): " + ["выключен", "один трек", "вся очередь"][repeatMode];
}
function cycleRepeat(){
  repeatMode = (repeatMode + 1) % 3;
  updateRepeatBtn();
  status(["повтор выключен", "повтор: один трек", "повтор: вся очередь"][repeatMode]);
}
$("#shuffle").onclick = toggleShuffle;
$("#repeat").onclick = cycleRepeat;

document.addEventListener("keydown", e => {
  const el = e.target, tag = (el.tagName || "").toLowerCase();
  if(tag === "input" || tag === "textarea" || el.isContentEditable || e.metaKey || e.ctrlKey || e.altKey) return;
  if(e.code === "Space"){ e.preventDefault(); if(audio.paused) audio.play().catch(()=>{}); else audio.pause(); }
  else if(e.code === "ArrowRight"){ e.preventDefault(); if(e.shiftKey && isFinite(audio.duration)) audio.currentTime = Math.min(audio.duration, audio.currentTime + 10); else next(); }
  else if(e.code === "ArrowLeft"){ e.preventDefault(); if(e.shiftKey) audio.currentTime = Math.max(0, audio.currentTime - 10); else prev(); }
  else if(e.code === "KeyL"){ const t = queue[qi]; if(t) toggleLike(t); }
  else if(e.code === "KeyM"){ const m = !audio.muted; audio.muted = m; other.muted = m; status(m ? "звук выключен" : "звук включён"); }
  else if(e.code === "KeyS"){ toggleShuffle(); }
  else if(e.code === "KeyR"){ cycleRepeat(); }
  else if(e.code === "KeyQ"){ toggleQueuePanel(); }
  else if(e.code === "KeyT"){ toggleLyrics(); }
});

if("mediaSession" in navigator){
  const ms = navigator.mediaSession;
  ms.setActionHandler("play", () => audio.play().catch(()=>{}));
  ms.setActionHandler("pause", () => audio.pause());
  ms.setActionHandler("previoustrack", () => prev());
  ms.setActionHandler("nexttrack", () => next());
  ms.setActionHandler("seekto", d => { if(d.seekTime != null && isFinite(audio.duration)) audio.currentTime = d.seekTime; });
}
function updateMediaSession(){
  if(!("mediaSession" in navigator)) return;
  const t = queue[qi];
  navigator.mediaSession.metadata = t ? new MediaMetadata({
    title: t.title || t.name || "", artist: t.artist || "", album: "tune",
    artwork: (t.thumb || t.cover) ? [{ src: t.thumb || t.cover }] : [],
  }) : null;
}

function status(msg, ms){ const el = $("#status"); el.textContent = msg; el.style.display = msg ? "block" : "none"; if(msg) setTimeout(()=>el.style.display="none", ms || 3500); }
function fmt(s){ s = Math.max(0, Math.floor(s||0)); return Math.floor(s/60)+":"+String(s%60).padStart(2,"0"); }
function fillRange(el){ const p = (el.value-el.min)/(el.max-el.min)*100; el.style.background = `linear-gradient(to right, var(--accent) ${p}%, var(--line) ${p}%)`; }
function api(path, opts){ return fetch(path, opts).then(r=>r.json()); }
function shuffle(a){ for(let i=a.length-1;i>0;i--){ const j=Math.floor(Math.random()*(i+1)); [a[i],a[j]]=[a[j],a[i]]; } return a; }

/* ---------- лайки, история, волна ---------- */
/* ключ лайка с типом трека: числовые id SoundCloud и Яндекса могут совпадать */
const likeKey = t => (t.type || "") + ":" + t.id;
async function loadLikes(){ liked = await api("/api/likes"); likedIds = new Set(liked.map(likeKey)); }
async function loadHistory(){ history = await api("/api/history"); }
async function toggleLike(t){
  if(!t.id){ status("этот трек нельзя лайкнуть"); return; }
  const k = likeKey(t);
  const i = liked.findIndex(x=>likeKey(x)===k);
  // пересобираем массив, а не мутируем на месте: liked может совпадать по ссылке со списком (curTracks) — splice сдвинул бы ему индексы
  if(i>=0){ liked = liked.filter((x,ix)=>ix!==i); likedIds.delete(k); } else { liked = liked.concat([t]); likedIds.add(k); }
  await api("/api/likes/save", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(liked)});
  document.querySelectorAll(".tr").forEach(el => { const h = el.querySelector(".heart"); if(h) h.classList.toggle("on", likedIds.has(el.dataset.like)); });
  updateLikeBtn();
  if(waveMode && t) setWaveInfo(t);       // экран волны: состояние лайка этого трека
}
function updateLikeBtn(){                    // сердечко в плеере = лайк текущего трека
  const t = queue[qi], b = $("#t-like");
  const on = !!(t && t.id && likedIds.has(likeKey(t)));
  b.classList.toggle("on", on);
  b.disabled = !(t && t.id);
  b.title = on ? "Убрать из лайков (L)" : "В лайки (L)";
}
async function startWave(){
  waveMode = true;
  showWaveScreen(true);
  status("собираю волну из лайков на всех площадках…");
  const tracks = await api("/api/wave");
  if(!Array.isArray(tracks) || !tracks.length){
    status("волны пока нет: лайкни пару треков — YT, SoundCloud и Яндекс подходят");
    return;
  }
  waveQueue = tracks; waveQi = 0; waveBuilt = true;
  setWaveInfo(tracks[0]);
  playAt(tracks, 0);
}
function markNav(v){
  const map = {wave:"nav-wave", local:"nav-local", likes:"nav-likes", history:"nav-history", top:"nav-top", new:"nav-new", dl:"nav-dl", settings:"nav-settings"};
  Object.keys(map).forEach(k => { const el = $("#" + map[k]); if(el) el.classList.toggle("on", k === v); });
}
function showWaveScreen(on){
  $("#wave-screen").style.display = on ? "flex" : "none";
  $("#tracks").style.display = on ? "none" : "";
  $(".vt-row").style.display = on ? "none" : "";
  $("#nav-wave").classList.toggle("on", on);
  if(on) markNav("wave");
}
function setWaveInfo(t){
  if(!t) return;
  $("#wave-cover").src = t.thumb || t.cover || "";
  $("#wave-title").textContent = t.title || "";
  $("#wave-artist").textContent = t.artist || "";
  $("#wave-artist").classList.toggle("lnk", !!t.artist);
  const on = likedIds.has(likeKey(t));
  const wl = $("#wave-like");
  wl.innerHTML = ic("heart") + (on ? " в лайках" : " в лайки");
  wl.classList.toggle("on", on);
}
$("#wave-artist").onclick = () => { const t = queue[qi]; if(t && t.artist) openArtist(firstArtist(t.artist)); };
$("#wave-like").onclick = () => { const t = queue[qi]; if(t) toggleLike(t); };
/* клик по «Моя волна»: уже построена — просто переключаемся, без пересборки */
$("#nav-wave").onclick = () => {
  if(waveMode) return showWaveScreen(true);
  if(!waveBuilt) return startWave();
  waveMode = true;
  showWaveScreen(true);
  playAt(waveQueue, waveQi);
};

/* ---------- плейлисты ---------- */
async function loadPlaylists(){ playlists = await api("/api/playlists"); renderPlaylists(); }
function renderPlaylists(){
  const ul = $("#playlists"); ul.innerHTML = "";
  if(!playlists.length){ ul.innerHTML = `<li class="fav-empty">плейлистов пока нет</li>`; return; }
  playlists.forEach(pl => {
    const li = document.createElement("li");
    li.innerHTML = `<span class="nm"></span><span>${pl.tracks.length}</span><button class="exp" title="Экспорт в M3U">m3u</button><button class="del" title="Удалить">${ic("x")}</button>`;
    li.querySelector(".nm").textContent = pl.name;
    li.onclick = () => { waveMode = false; showWaveScreen(false); setViewTitle(pl.name); renderTracks(pl.tracks); };
    li.querySelector(".exp").onclick = e => {
      e.stopPropagation();
      location.href = "/api/playlists/export?name=" + encodeURIComponent(pl.name);
      status(`экспорт M3U: «${pl.name}»`);
    };
    li.querySelector(".del").onclick = async e => {
      e.stopPropagation();
      if(!confirm(`Удалить плейлист «${pl.name}»?`)) return;
      playlists = await api("/api/playlists/delete", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({name: pl.name})});
      renderPlaylists();
    };
    ul.appendChild(li);
  });
}
$("#newpl").onclick = async () => {
  const name = prompt("Название нового плейлиста:");
  if(!name) return;
  waveMode = false;
  playlists = await api("/api/playlists/save", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({name, tracks: []})});
  renderPlaylists();
};
async function addToPlaylist(t){
  const name = prompt("В какой плейлист добавить?\n(новый — просто введи название)");
  if(!name) return;
  let pl = playlists.find(p => p.name === name);
  if(!pl){ pl = {name, tracks: []}; playlists.push(pl); }
  pl.tracks.push(t);
  await api("/api/playlists/save", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({name, tracks: pl.tracks})});
  loadPlaylists(); status(`Добавлено в «${name}»`);
}

/* ---------- списки ---------- */
function setViewTitle(t){ $("#view-title").textContent = t; setSaveBtn(false); }
function setSaveBtn(on){ $("#save-list").style.display = on ? "" : "none"; $("#dl-list").style.display = on ? "" : "none"; }
function trackLi(t, i, list){
  const li = document.createElement("li");
  const key = t.id || t.url || t.path || (t.title || t.name) + "#" + i;
  li.className = "tr" + (key === currentKey ? " playing" : "");
  const lk = t.id ? likeKey(t) : "";
  li.dataset.i = i; li.dataset.id = t.id || t.path || ""; li.dataset.key = key; li.dataset.like = lk;
  const thumbSrc = t.thumb || t.cover || "";
  const img = thumbSrc ? `<img src="${thumbSrc}" loading="lazy">` : `<div class="ph">${ic("music")}</div>`;
  const heart = `<button class="act heart ${likedIds.has(lk) ? "on" : ""}" title="В лайки">${ic("heart")}</button>`;
  const radio = t.id && t.type !== "dl" ? `<button class="act rad" title="Радио от трека">${ic("wave")}</button>` : "";
  const nxt = `<button class="act nxt" title="Играть следующим"><svg viewBox="0 0 24 24"><line x1="12" y1="4" x2="12" y2="14"/><polyline points="7.5 9.5 12 14 16.5 9.5"/><line x1="6" y1="19" x2="18" y2="19"/></svg></button>`;
  const hasDl = !!t.url && t.type !== "local";
  const dlOn = hasDl && dlKeys.has(dlKeyOf(t));
  const dlb = t.type === "dl"
    ? `<button class="act dldel" title="Удалить скачанный трек">${ic("trash")}</button>`
    : hasDl ? `<button class="act dlow${dlOn ? " on" : ""}" data-k="${esc(dlKeyOf(t))}" title="${dlOn ? "уже скачано — играет с диска" : "скачать для оффлайна"}">${ic("download")}</button>` : "";
  li.innerHTML = `${img}<div class="t-info"><div class="t-title"></div><div class="t-artist${t.artist ? " lnk" : ""}"></div></div><span class="t-dur">${t.durText || ""}</span>${nxt}${radio}${heart}<button class="act add" title="В плейлист">${ic("plus")}</button>${dlb}`;
  li.querySelector(".t-title").textContent = t.title || t.name;
  const ae = li.querySelector(".t-artist");
  ae.textContent = t.artist || (t.type === "local" ? "локальный файл" : "");
  if(t.artist) ae.onclick = e => { e.stopPropagation(); openArtist(firstArtist(t.artist)); };
  li.onclick = () => {
    if(seedMode && t.id){ toggleSeed(t, li); return; }     // режим «своя волна»: клик выбирает seed
    if(waveMode){ waveMode = false; showWaveScreen(false); }
    playAt(list, i);
  };
  if(seedMode && t.id && seedSet.has(seedKey(t))) li.classList.add("seed-pick");
  li.querySelector(".add").onclick = e => { e.stopPropagation(); addToPlaylist(t); };
  li.querySelector(".heart").onclick = e => { e.stopPropagation(); toggleLike(t); };
  li.querySelector(".nxt").onclick = e => { e.stopPropagation(); playNextInQueue(t); };
  const rb = li.querySelector(".rad");
  if(rb) rb.onclick = e => { e.stopPropagation(); radioFrom(t); };
  const dlw = li.querySelector(".dlow");
  if(dlw) dlw.onclick = e => { e.stopPropagation(); downloadTracks([t]); };
  const dld = li.querySelector(".dldel");
  if(dld) dld.onclick = e => { e.stopPropagation(); deleteDownload(t); };
  return li;
}
function fillList(ul, list, emptyMsg){
  ul.innerHTML = "";
  if(!list || !list.length){ ul.innerHTML = `<li class="empty">${emptyMsg || "пусто"}</li>`; return; }
  list.forEach((t, i) => ul.appendChild(trackLi(t, i, list)));
}
function renderTracks(list){
  curTracks = list;
  setSaveBtn(!!(list && list.length));
  fillList($("#tracks"), list, "пусто — найди что-нибудь через поиск");
}
/* «Моя музыка»: группировка по альбомам (без тега альбома — «Без альбома») */
function renderLocal(list){
  curTracks = list;
  setSaveBtn(!!(list && list.length));
  const ul = $("#tracks"); ul.innerHTML = "";
  if(!list || !list.length){ ul.innerHTML = `<li class="empty">~/Music пуст — положи туда аудиофайлы</li>`; return; }
  const groups = new Map();
  list.forEach((t, i) => {
    const a = t.album || "Без альбома";
    if(!groups.has(a)) groups.set(a, []);
    groups.get(a).push([t, i]);
  });
  [...groups.entries()].sort((a, b) => a[0].localeCompare(b[0], "ru")).forEach(([album, items]) => {
    const h = document.createElement("li");
    h.className = "album-h";
    h.textContent = album + " · " + items.length;
    ul.appendChild(h);
    items.forEach(([t, i]) => ul.appendChild(trackLi(t, i, list)));   // индекс — в общем списке, playAt не ломается
  });
}

/* ---------- воспроизведение ---------- */
let pendingSeek = 0;                        // позиция для восстановления после перезагрузки
function directSrc(t){                      // src без резолва: локальный файл, оффлайн-загрузка, Яндекс Музыка
  if(t.type === "local") return "/api/localfile?p=" + encodeURIComponent(t.path);
  if(t.type === "dl") return "/api/downloads/file?f=" + encodeURIComponent(t.file);   // скачано оффлайн — играет с диска
  if(t.type === "ym") return "/api/ym/stream?id=" + encodeURIComponent(t.id);
  return null;
}
function showTrack(t, i){                   // трек становится «текущим»: позиция в очереди, UI плеера, Media Session
  qi = i;
  if(waveMode){ waveQueue = queue; waveQi = i; }
  currentKey = t.id || t.url || t.path || (t.title || t.name) + "#" + i;
  document.querySelectorAll(".tr").forEach(el => {
    const on = el.dataset.key === currentKey;
    el.classList.toggle("playing", on);
    if(on) el.scrollIntoView({block: "nearest"});
  });
  $("#t-title").textContent = t.title || t.name;
  $("#t-artist").textContent = t.artist || (t.type === "local" ? "локальный файл" : "");
  $("#t-artist").classList.toggle("lnk", !!t.artist);
  $("#cover").src = t.thumb || t.cover || "";
  updateLikeBtn();
  updateMediaSession();
  if(waveMode) setWaveInfo(t);
  retryCount = 0;
  loggedKey = null;
  xfadeNo = null;
  applyRate();
  renderQueuePanel();
  if($("#lyr-panel").classList.contains("open")) loadLyricsForCurrent();   // новый трек — новый текст
}
async function playAt(list, i, opts){
  opts = opts || {};
  if(shuffleOn && list !== queue){          // новый список при шафле — тасуем, кликнутый трек сохраняем
    const t = list[i];
    list = shuffle(list.slice());
    i = Math.max(0, list.indexOf(t));
  } else if(list !== queue){                // новый список — своя копия: queue не должен быть тем же массивом, что liked/результаты поиска, иначе toggleLike вырежет трек и из очереди
    list = list.slice();
  }
  queue = list; qi = i;
  const t = list[i]; if(!t) return;
  abortXfade();                             // новый трек — отменяем идущий кроссфейд
  showTrack(t, i);
  const my = ++playToken;
  pendingSeek = opts.seek || 0;
  const direct = directSrc(t);
  if(direct){
    if(t.type === "ym") status("получаю поток…");
    audio.src = direct;
  } else {
    status(t.type === "sc" ? "soundcloud: первый раз качаю трек в кэш…" : "получаю поток…", t.type === "sc" ? 60000 : 3500);
    if(proxyOn()){
      audio.src = streamSrc(t);             // при прокси резолвит и стримит бэкенд — браузеру до YouTube/SoundCloud ходить не нужно
    } else {
      const r = await api("/api/resolve?v=" + encodeURIComponent(t.url || "") +
        "&title=" + encodeURIComponent(t.title || "") + "&artist=" + encodeURIComponent(t.artist || ""));
      if(my !== playToken) return;            // пользователь уже кликнул другой трек
      if(!r.url){ skipBroken(); return; }
      audio.src = r.url;
    }
  }
  if(opts.noPlay) return;                   // восстановление очереди: загрузили, но не играем
  audio.play().catch(()=>{});
  $("#play").classList.add("playing");
  savePlayer();
  prefetchNext();
}
function prefetchNext(){
  const t = queue[qi + 1];
  if(!t || t.type === "local" || t.type === "ym" || !t.url) return;
  fetch("/api/warm?v=" + encodeURIComponent(t.url || "") +
        "&title=" + encodeURIComponent(t.title || "") + "&artist=" + encodeURIComponent(t.artist || "")).catch(()=>{});
}
function skipBroken(){
  status("трек не играет — пропускаю…");
  if(waveMode) return appendWave();
  if(qi < queue.length - 1) playAt(queue, qi + 1);
}
/* ключи трека: одна и та же песня не должна повторяться, даже если пришла с другой площадки */
const WAVE_NOISE = new Set(["official","video","music","audio","track","version","hd","hq","lyric","lyrics",
  "visualizer","explicit","clean","remaster","remastered","mv","4k","1080p","prod","produced","ft","feat",
  "the","a","an","of","in","on","with"]);
function tnorm(s){ return String(s == null ? "" : s).toLowerCase().replace(/[^0-9a-zа-яё]+/g, ""); }
function tkeys(t){
  let raw = String(t.title || "").toLowerCase().replace(/[\(\[][^\)\]]*[\)\]]/g, " ");
  const parts = raw.split(/\s+[-–—:]\s+/);
  if(parts.length === 2 && parts[0].length <= 40) raw = parts[1];
  const words = raw.split(/[^0-9a-zа-яё]+/).filter(Boolean);
  const loose = words.filter(w => !WAVE_NOISE.has(w)).join(" ").slice(0, 60);
  const art = tnorm(String(t.artist || "").split(",")[0].split("&")[0]);
  return [art + "|" + tnorm(t.title), art + "|" + tnorm(loose)];
}
function knownKeys(list){
  const s = new Set();
  (list || []).forEach(t => {
    tkeys(t).forEach(k => s.add(k));
    if(t.id) s.add((t.type || "") + ":" + t.id);
  });
  return s;
}
async function appendWave(){
  const cur = queue[qi];
  status("волна: добавляю треки…");
  let fresh = [];
  try{
    if(cur && cur.type === "local") fresh = await api("/api/wave");
    else if(cur && cur.id) fresh = await api(`/api/wave/more?id=${encodeURIComponent(cur.id)}&type=${encodeURIComponent(cur.type || "yt")}`);
  }catch{ fresh = []; }
  if(!Array.isArray(fresh)) fresh = [];
  const have = knownKeys(queue);
  liked.forEach(t => tkeys(t).forEach(k => have.add(k)));   // лайкнутое в волну не берём
  fresh = shuffle(fresh.filter(t => t.id && !tkeys(t).some(k => have.has(k))));
  if(fresh.length) queue.push(...fresh);
  if(qi < queue.length-1) playAt(queue, qi+1);
  else status("волна кончилась — лайкни ещё треки");
}
/* радио от произвольного трека: тот же /api/wave/more, что и продолжение волны */
async function radioFrom(t){
  if(!t.id) return;
  status("собираю радио от трека…");
  let list = [];
  try{ list = await api(`/api/wave/more?id=${encodeURIComponent(t.id)}&type=${encodeURIComponent(t.type || "yt")}`); }catch{ list = []; }
  if(!Array.isArray(list) || !list.length){ status("радио от трека ничего не нашло"); return; }
  playList(shuffle(list), 0);
  status(`радио от трека: ${list.length} треков`);
}
function next(){
  if(qi < queue.length-1) return playAt(queue, qi+1);
  if(repeatMode === 2 && queue.length) return playAt(queue, 0);
  if(waveMode) appendWave();
}
function prev(){
  if(repeatMode === 2 && qi === 0 && queue.length) return playAt(queue, queue.length-1);
  if(qi > 0) playAt(queue, qi-1);
}
$("#play").onclick = () => { if(audio.paused){ audio.play(); $("#play").classList.add("playing"); } else { audio.pause(); $("#play").classList.remove("playing"); } };
$("#next").onclick = next; $("#prev").onclick = prev;
$("#t-artist").onclick = () => { const t = queue[qi]; if(t && t.artist) openArtist(firstArtist(t.artist)); };
function playNextFromEnded(){              // что играть, когда текущий трек закончился (без кроссфейда)
  if(repeatMode === 1){ audio.currentTime = 0; audio.play().catch(()=>{}); return; }
  if(waveMode) appendWave();
  else if(qi < queue.length-1) playAt(queue, qi+1);
  else if(repeatMode === 2 && queue.length) playAt(queue, 0);
}
/* обработчики привязаны к обоим плеерам, но реагируют только когда элемент — активный (иначе guard) */
function bindPlayer(el){
  el.onended = () => {
    if(el !== audio) return;
    if(sleepAfterTrack){                     // таймер сна «после трека»
      if(xfade) abortXfade();                // трек должен закончиться — кроссфейд отменяем
      sleepAfterTrack = false; $("#sleep").value = "0";
      $("#play").classList.remove("playing");
      status("таймер сна: трек закончился — на паузе");
      return;
    }
    if(xfade){ finishXfade(); return; }      // кроссфейд не успел закончиться — переключаемся сразу
    playNextFromEnded();
  };
  el.onerror = async () => {
    if(el !== audio){ abortXfade(); return; }     // запасной плеер сломался при фейде — отменяем кроссфейд
    const t = queue[qi];
    if(!t) return;
    if(retryCount >= 2) return skipBroken();         // два ретрая не помогли — пропускаем
    retryCount++;
    if(t.type === "local") return skipBroken();
    if(t.type === "ym"){                             // прямая ссылка Яндекса живёт ~минуту
      status("обновляю ссылку…");
      audio.src = "/api/ym/stream?id=" + encodeURIComponent(t.id) + "&t=" + Date.now();
      audio.play().catch(()=>{});
      return;
    }
    status("обновляю ссылку на трек…");              // ссылка googlevideo протухла
    if(proxyOn()){
      audio.src = streamSrc(t, true);                // бэкенд перережет ссылку (через прокси) и отдаст поток сам
      audio.play().catch(()=>{});
      return;
    }
    try{
      const r = await api("/api/resolve?v=" + encodeURIComponent(t.url || "") +
        "&title=" + encodeURIComponent(t.title || "") + "&artist=" + encodeURIComponent(t.artist || "") + "&refresh=1");
      if(r.url){ audio.src = r.url; audio.play().catch(()=>{}); }
      else skipBroken();
    }catch{ skipBroken(); }
  };
  el.onplay  = () => {
    if(el !== audio) return;
    $("#play").classList.add("playing"); applyRate();
    if("mediaSession" in navigator) navigator.mediaSession.playbackState = "playing";
  };
  el.oncanplay = () => {
    if(el !== audio) return;
    applyRate();                             // новый трек загрузился — режим slowed/sped up применяется заново
    if(pendingSeek > 0){                     // восстанавливаем позицию после перезагрузки страницы
      try{ audio.currentTime = Math.min(pendingSeek, Math.max(0, (audio.duration || pendingSeek) - 1)); }catch{}
      pendingSeek = 0;
    }
  };
  el.onpause = () => {
    if(el !== audio) return;
    if(xfade) abortXfade();                  // пауза во время кроссфейда — отменяем плавный переход
    $("#play").classList.remove("playing"); savePlayer();
    if("mediaSession" in navigator) navigator.mediaSession.playbackState = "paused";
  };
  el.onplaying = () => { if(el !== audio) return; trackStarted(); };
  el.ontimeupdate = () => {
    if(el !== audio) return;
    if(seeking) return;
    $("#cur").textContent = fmt(audio.currentTime);
    $("#dur").textContent = fmt(audio.duration);
    if(audio.duration) $("#seekbar").value = audio.currentTime / audio.duration * 100;
    fillRange($("#seekbar"));
    if($("#lyr-panel").classList.contains("open")) highlightLrc(false);   // строка текста под текущую позицию
    // правило Last.fm: прослушивание отправляется на 50% трека или через 30 секунд — что раньше
    if(scrobKey === currentKey && scrobbledKey !== currentKey && !audio.paused){
      const d = audio.duration || 0;
      if(audio.currentTime >= (d > 0 ? Math.min(d / 2, 30) : 30)){
        scrobbledKey = currentKey;
        scrobTrack(queue[qi], false);
      }
    }
    maybeStartXfade();                       // не пора ли подмешивать следующий трек?
    savePlayer();                           // позиция трека сохраняется и во время воспроизведения
  };
}
bindPlayer(audio); bindPlayer(other);
$("#seekbar").oninput = () => { seeking = true; };
$("#seekbar").onchange = e => { if(audio.duration) audio.currentTime = e.target.value/100*audio.duration; seeking = false; savePlayer(); };
$("#vol").oninput = e => { masterVol = e.target.value/100; if(!xfade) audio.volume = masterVol; fillRange(e.target); };
$("#vol").onchange = e => saveSettings({volume: e.target.value/100});   // громкость запоминается
audio.volume = masterVol; other.volume = masterVol;

/* ---------- скробблинг: Last.fm + ListenBrainz (настраивается в «Настройках»; без настройки — ничего) ---------- */
let scrobEnabled = false;        // настроен ли хоть один сервис — проверяется при загрузке и после настроек
let scrobKey = null;             // трек, для которого уже отправлено «сейчас играет»
let scrobbledKey = null;         // трек, для которого уже отправлено прослушивание (правило 50%/30 с)
let scrobStartedAt = 0;          // момент начала текущего трека (unix-секунды) — timestamp для скроббла
async function refreshScrob(){ const s = await api("/api/scrobble/status").catch(() => ({})); scrobEnabled = !!(s && (s.lfm || s.lb)); return s; }
function scrobTrack(t, nowPlaying){
  if(!scrobEnabled || !t) return;
  const body = {title: t.title || t.name || "", artist: t.artist || "",
    duration: Math.round(t.duration || audio.duration || 0),
    timestamp: Math.floor(scrobStartedAt), nowPlaying: !!nowPlaying};
  if(t.album) body.album = t.album;
  api("/api/scrobble", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(body)}).catch(()=>{});
}
function trackStarted(){                  // трек реально заиграл — пишем в историю и «сейчас играет» в скробблинг
  const t = queue[qi];
  if(!t) return;
  if(loggedKey !== currentKey){
    loggedKey = currentKey;
    api("/api/history/add", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify([t])})
      .then(h => { if(Array.isArray(h)) history = h; });
  }
  if(scrobKey !== currentKey){            // новый трек — старые скробблы забываем, шлём now playing один раз
    scrobKey = currentKey;
    scrobbledKey = null;
    scrobStartedAt = Date.now() / 1000;
    scrobTrack(t, true);
  }
}

/* ---------- кроссфейд: плавный переход на следующий трек (Настройки → «Воспроизведение») ----------
   Следующий трек заранее грузится на запасном плеере (тихо, с паузы); за XFADE_PREP секунд до конца
   текущего начинается подготовка, а за sec секунд — плавное перетекание громкости. По окончании
   плееры меняются местами: следующий трек становится активным. */
const XFADE_PREP = 6;                     // за сколько секунд до фейда начать готовить следующий трек
function xfadeSec(){ return settings ? Math.max(0, +settings.crossfade || 0) : 0; }
function fadeGain(p){ p = Math.min(1, Math.max(0, p)); return p * p * (3 - 2 * p); }   // плавная кривая затухания
const xfadeKey = i => { const t = queue[i]; return i + ":" + ((t && (t.id || t.url || t.path)) || ""); };
function maybeStartXfade(){               // вызывается из ontimeupdate активного плеера
  const sec = xfadeSec();
  const d = audio.duration;
  const left = isFinite(d) && d > 0 ? d - audio.currentTime : Infinity;
  if(sec <= 0 || sleepAfterTrack || repeatMode === 1 || waveMode){
    if(xfade) abortXfade();               // условия изменились — отменяем идущий переход
    return;
  }
  if(xfade){                              // уже готовим или затекаем: начинаем фейд вовремя
    if(xfadeKey(xfade.ni) !== xfade.key){ abortXfade(); return; }   // очередь изменилась — отменяем переход
    if(xfade.phase !== "prep" || xfade.to.readyState < 3 || left > sec) return;
    beginXfadeRamp();
    return;
  }
  if(left > sec + XFADE_PREP) return;     // ещё рано
  let ni = -1;
  if(qi < queue.length - 1) ni = qi + 1;
  else if(repeatMode === 2 && queue.length) ni = 0;
  if(ni < 0 || xfadeNo === xfadeKey(ni)) return;
  startXfade(ni);
}
async function startXfade(ni){
  if(xfade) return;
  const sec = xfadeSec();
  const t = queue[ni];
  if(!t || sec <= 0) return;
  const from = audio, to = other;
  const my = playToken;                      // если пользователь кликнет другой трек — отстанем
  xfade = {from, to, ni, dur: sec, phase: "prep", t0: 0, timer: null, key: xfadeKey(ni)};
  let src = directSrc(t);
  if(!src){
    if(proxyOn()) src = streamSrc(t);     // при прокси бэкенд сам резолвит и стримит трек
    else {
      try{
        const r = await api("/api/resolve?v=" + encodeURIComponent(t.url || "") +
          "&title=" + encodeURIComponent(t.title || "") + "&artist=" + encodeURIComponent(t.artist || ""));
        src = r && r.url ? r.url : null;
      }catch{ src = null; }
    }
  }
  if(!xfade || xfade.from !== from || my !== playToken) return;   // пока резолвили, трек сменился
  if(!src){ xfadeNo = xfadeKey(ni); xfade = null; return; }
  to.src = src;                            // грузим следующий трек на запасном плеере: тихо и на паузе
  to.playbackRate = MODES[modeIdx].rate;
  const pitch = settings ? !!settings.pitch : false;
  to.preservesPitch = pitch;
  to.webkitPreservesPitch = pitch;
  to.volume = 0;
}
function beginXfadeRamp(){
  const x = xfade;
  if(!x || x.phase !== "prep") return;
  x.phase = "fade";
  x.t0 = performance.now();
  x.timer = setInterval(xfadeTick, 50);
  x.to.play().catch(()=>{});               // если не получится — onerror/ended разберутся
}
function xfadeTick(){
  const x = xfade;
  if(!x || x.phase !== "fade") return;
  const p = Math.min(1, (performance.now() - x.t0) / (x.dur * 1000));
  const g = fadeGain(p);
  x.from.volume = masterVol * (1 - g);
  x.to.volume = masterVol * g;
  if(p >= 1 || x.from.ended) finishXfade();   // трек кончился раньше — переключаемся сразу
}
function finishXfade(){
  const x = xfade;
  if(!x) return;
  if(xfadeKey(x.ni) !== x.key){          // очередь успела измениться — отменяем и играем как обычно
    abortXfade();
    playNextFromEnded();
    return;
  }
  xfade = null;
  clearInterval(x.timer);
  const from = x.from, to = x.to;
  audio = to; other = from;                // меняем плееры местами: следующий трек становится активным
  to.volume = masterVol;
  from.volume = 0;
  from.pause();                            // его onpause игнорируется: el !== audio
  if(to.paused) to.play().catch(()=>{});   // если воспроизведение прервалось — запускаем заново
  const t = queue[x.ni];
  if(t) showTrack(t, x.ni);
  trackStarted();                          // история и «сейчас играет» — для нового трека
  savePlayer();
  prefetchNext();
}
function abortXfade(){
  if(!xfade) return;
  const x = xfade;
  xfade = null;
  clearInterval(x.timer);
  x.to.pause();
  x.to.volume = masterVol;
  x.from.volume = masterVol;
}

/* ---------- оффлайн-загрузки: скачивание треков и плейлистов на диск ---------- */
let dlState = {items: [], active: {}, queued: [], errors: {}};   // состояние бэкенда: манифест, очередь, активное, ошибки
let dlKeys = new Set();          // ключи уже скачанных треков — чтобы кнопка «скачать» подсвечивалась
let dlTimer = null;              // опрос прогресса, пока открыта вкладка «Загрузки»
let dlLastSig = "";              // подпись последнего кадра — не перерисовываем без изменений
const dlKeyOf = t => {           // как _cache_key на бэкенде: id видео из ссылки, иначе вся ссылка
  const m = /(?:v=|\/videos\/|embed\/|youtu\.be\/)([A-Za-z0-9_-]{11})/.exec(t.url || "");
  return m ? m[1] : (t.url || "");
};
async function loadDlState(){
  try{
    dlState = await api("/api/downloads");
    dlKeys = new Set((dlState.items || []).map(i => i.key));
  }catch{
    dlState = {items: [], active: {}, queued: [], errors: {}};
    dlKeys = new Set();
  }
}
function refreshDlBtns(){        // подсветка «уже скачано» в текущем списке — без полной перерисовки
  document.querySelectorAll("#tracks .dlow").forEach(b => {
    const on = dlKeys.has(b.dataset.k);
    b.classList.toggle("on", on);
    b.title = on ? "уже скачано — играет с диска" : "скачать для оффлайна";
  });
}
async function downloadTracks(tracks){
  tracks = (tracks || []).filter(t => t && t.url && t.type !== "local");
  if(!tracks.length){ status("в этом списке нечего скачивать — только YouTube/SoundCloud"); return; }
  const todo = tracks.filter(t => !dlKeys.has(dlKeyOf(t)));
  if(!todo.length){ status("всё из списка уже скачано"); return; }
  let r = null;
  try{ r = await api("/api/downloads", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({tracks: todo})}); }catch{}
  await loadDlState();
  status(r && r.queued ? `в очереди на скачивание: ${r.queued}` : "скачивание не поставилось");
  if(view === "dl") renderDownloads();
  else refreshDlBtns();
}
async function deleteDownload(t){
  if(!confirm(`Удалить скачанный трек «${t.title || t.artist || t.id}» с диска?`)) return;
  await api("/api/downloads/delete", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({key: t.id})}).catch(()=>{});
  await loadDlState();
  status("скачивание удалено");
  if(view === "dl") renderDownloads();
  else refreshDlBtns();
}
async function renderDownloads(){
  clearTimeout(dlTimer);
  if(view !== "dl") return;
  setViewTitle("Загрузки");
  await loadDlState();
  const st = dlState;
  const sig = JSON.stringify([st.active && st.active.key || "", st.queued.length,
                              st.items.map(i => i.key + ":" + (i.size || 0)), st.errors]);
  if(sig !== dlLastSig){
    dlLastSig = sig;
    const ul = $("#tracks");
    ul.innerHTML = "";
    const bits = [];
    if(st.active && st.active.key) bits.push(`⬇ качается: ${st.active.title || st.active.artist || st.active.key}`);
    if(st.queued.length) bits.push(`в очереди ещё: ${st.queued.length}`);
    if(bits.length){
      const h = document.createElement("li");
      h.className = "dl-head";
      h.innerHTML = bits.map(esc).join("<br>");
      ul.appendChild(h);
    }
    Object.entries(st.errors || {}).forEach(([k, e]) => {
      const h = document.createElement("li");
      h.className = "dl-head dl-err";
      h.textContent = `ошибка скачивания (${k}): ${e}`;
      ul.appendChild(h);
    });
    const list = (st.items || []).map(e => ({
      id: e.key, type: "dl", title: e.title, artist: e.artist, album: e.album,
      duration: e.duration, durText: e.duration ? fmt(e.duration) : "", file: e.file,
    }));
    if(list.length) fillList(ul, list, "");
    else if(!bits.length && !Object.keys(st.errors || {}).length)
      ul.innerHTML = `<li class="empty">пока ничего не скачано — нажми ⬇ у трека или «скачать список», и трек уедет на диск: играть можно будет без интернета</li>`;
  }
  if((st.active && st.active.key) || st.queued.length) dlTimer = setTimeout(renderDownloads, 2500);
}

/* ---------- импорт по ссылке и сохранение списков ---------- */
$("#imp-go").onclick = async () => {
  const url = $("#imp-url").value.trim();
  if(!url) return;
  status("разбираю ссылку…");
  const tracks = await api("/api/import?url=" + encodeURIComponent(url));
  if(!Array.isArray(tracks) || !tracks.length){ status("по ссылке ничего не нашлось"); return; }
  waveMode = false;
  showWaveScreen(false);
  setViewTitle(`Импорт · ${tracks.length} треков`);
  renderTracks(tracks);
  $("#imp-url").value = "";
  status("список открыт — жми «сохранить список», чтобы убрать в плейлист");
};
$("#save-list").onclick = async () => {
  if(!curTracks.length){ status("список пуст"); return; }
  const name = prompt("Сохранить список в плейлист «название»:");
  if(!name) return;
  playlists = await api("/api/playlists/save", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({name, tracks: curTracks})});
  renderPlaylists(); status(`Сохранено в «${name}»`);
};
$("#dl-list").onclick = () => downloadTracks(curTracks);

/* ---------- поиск, источники, виды ---------- */
let deb;
$("#q").oninput = e => { clearTimeout(deb); const v = e.target.value.trim(); deb = setTimeout(()=>{ if(v) doSearch(v); }, 600); };
$("#q").onkeydown = e => { if(e.key === "Enter" && e.target.value.trim()) doSearch(e.target.value.trim()); };
document.querySelectorAll(".src button").forEach(b => b.onclick = () => {
  src = b.dataset.src;
  document.querySelectorAll(".src button").forEach(x => x.classList.toggle("on", x === b));
  if(waveMode || view !== "search" || !$("#q").value.trim()) return;
  doSearch($("#q").value.trim());
});
async function doSearch(v){
  waveMode = false;
  showWaveScreen(false);
  view = "search";
  markNav("search");
  setViewTitle(`Поиск (${src === "sc" ? "SoundCloud" : src === "ym" ? "Яндекс Музыка" : "YT Music"})`);
  $("#tracks").innerHTML = `<li class="empty">ищу…</li>`;
  try{
    const data = await api(`/api/search?q=${encodeURIComponent(v)}&src=${src}`);
    if(data && data.error === "auth"){ showYmLogin(); return; }
    renderTracks(Array.isArray(data) ? data : []);
  }catch{ $("#tracks").innerHTML = `<li class="empty">ошибка поиска</li>`; }
}
function showYmLogin(){
  $("#tracks").innerHTML = `<li class="empty"><div id="ymbox">Яндекс Музыка требует входа.<br><br><button id="ymgo" class="ymgo">войти через Яндекс</button></div></li>`;
  $("#ymgo").onclick = () => ymLoginBox($("#ymbox"), () => doSearch($("#q").value.trim()));
}
/* вход через Яндекс: device flow — ссылка + код, опрос статуса; el — контейнер для отрисовки */
function ymLoginBox(el, onDone){
  api("/api/ym/login", {method:"POST"}).then(st => pollYmBox(el, st, onDone))
    .catch(() => { el.innerHTML = `не удалось начать вход`; });
}
function pollYmBox(el, st, onDone){
  if(!el || !el.isConnected) return;
  if(st.state === "pending"){
    el.innerHTML = `открой <a href="${st.url}" target="_blank" style="color:var(--accent)">${st.url}</a> и введи код: <b style="font-size:22px;letter-spacing:2px">${st.user_code}</b><br><br><i>жду подтверждения… (нет аккаунта Яндекса? зарегистрируйся на этой странице)</i>`;
    setTimeout(async () => {
      const s = await api("/api/ym/status");
      if(s.authed) return onDone && onDone(s);
      pollYmBox(el, s.login || {state:"pending"}, onDone);
    }, 3000);
  } else if(st.state === "ok"){
    onDone && onDone();
  } else {
    el.innerHTML = `вход не удался: ${st.err || "таймаут"}`;
  }
}
/* вход в Last.fm: ссылка подтверждения, фоновый опрос auth.getSession бэкендом; el — контейнер для отрисовки */
function lfmLoginBox(el, onDone){
  api("/api/scrobble/lfm/login", {method:"POST"}).then(st => pollLfmBox(el, st, onDone))
    .catch(() => { el.innerHTML = `не удалось начать вход`; });
}
function pollLfmBox(el, st, onDone){
  if(!el || !el.isConnected) return;
  if(st.state === "pending"){
    el.innerHTML = `открой <a href="${st.url}" target="_blank" style="color:var(--accent)">${st.url}</a> и нажми «Allow access»<br><br><i>жду подтверждения…</i>`;
    setTimeout(async () => {
      const s = await api("/api/scrobble/status").catch(() => ({}));
      const lg = s.login || {};
      if(lg.state === "ok"){ scrobEnabled = true; return onDone && onDone(); }
      pollLfmBox(el, lg.state === "pending" ? {state: "pending", url: st.url} : lg, onDone);
    }, 3000);
  } else if(st.state === "ok"){
    scrobEnabled = true;
    onDone && onDone();
  } else {
    el.innerHTML = `вход не удался: ${st.err || "таймаут"}`;
  }
}
/* ---------- избранное: исполнители и альбомы ---------- */
let favorites = [];
async function loadFavs(){ favorites = await api("/api/favorites"); renderFavs(); }
function esc(s){ return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function firstArtist(s){ return String(s || "").split(",")[0].trim(); }
function renderFavs(){
  [["#fav-artists", "artist"], ["#fav-albums", "album"]].forEach(([sel, kind]) => {
    const ul = $(sel);
    const items = favorites.filter(f => f.kind === kind);
    ul.innerHTML = "";
    if(!items.length){
      ul.innerHTML = `<li class="fav-empty">ничего нет — добавь исполнителя или альбом через профиль</li>`;
      return;
    }
    items.forEach(f => {
      const li = document.createElement("li");
      const img = f.cover ? `<img src="${esc(f.cover)}" loading="lazy">` : `<div class="ph">${kind === "artist" ? ic("star") : ic("disc")}</div>`;
      li.innerHTML = `${img}<span class="nm"></span><button class="del" title="Убрать из избранного">${ic("x")}</button>`;
      li.querySelector(".nm").textContent = f.name || f.key;
      li.title = f.sub ? `${f.name} — ${f.sub}` : (f.name || "");
      li.onclick = () => {
        if(kind === "album") openAlbum(String(f.key).replace(/^ym:/, ""));
        else openArtist(f.name, String(f.key).indexOf("ym:") === 0 ? String(f.key).slice(3) : null);
      };
      li.querySelector(".del").onclick = async e => {
        e.stopPropagation();
        favorites = await api("/api/favorites/toggle", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({kind: f.kind, key: f.key})});
        renderFavs();
      };
      ul.appendChild(li);
    });
  });
}
async function toggleFav(item){
  favorites = await api("/api/favorites/toggle", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(item)});
  renderFavs();
  const on = favorites.some(f => f.kind === item.kind && f.key === item.key);
  status(on ? "добавил в избранное" : "убрал из избранного");
  return on;
}
function setFavBtn(btn, on){
  if(!btn) return;
  btn.innerHTML = ic("star") + (on ? " в избранном" : " в избранное");
  btn.classList.toggle("on", !!on);
}
function playList(list, i){
  waveMode = false;
  showWaveScreen(false);
  playAt(list, i || 0);
}

/* ---------- профиль исполнителя: сначала альбомы, треки — по кнопкам справа ---------- */
let curArtist = null, curAlbum = null, profTab = "albums";
const PROF_TABS = [["albums", "альбомы"], ["top", "популярное"], ["ym", "Яндекс"], ["yt", "YouTube"], ["sc", "SoundCloud"]];
const PROF_NAMES = {albums: "альбомы", top: "популярное · все площадки", ym: "Яндекс Музыка", yt: "YouTube", sc: "SoundCloud"};

async function openArtist(name, ymId){
  if(!name && !ymId) return;
  waveMode = false;
  showWaveScreen(false);
  view = "artist";
  markNav(null);
  setViewTitle("Исполнитель");
  curArtist = null;
  profTab = "albums";                 // по умолчанию треки скрыты, видны только альбомы
  $("#tracks").innerHTML = `<li class="empty">загружаю профиль…</li>`;
  const p = await api("/api/artist?name=" + encodeURIComponent(name || "") + (ymId ? "&id=" + encodeURIComponent(ymId) : ""));
  if(!p || p.error){ $("#tracks").innerHTML = `<li class="empty">${esc((p && p.error) || "профиль не открылся")}</li>`; return; }
  curArtist = p;
  renderArtist(p);
}
function profCover(p){
  return p.cover ? `<img src="${esc(p.cover)}">`
    : `<div class="ph" style="width:130px;height:130px;border-radius:14px;background:var(--panel2);display:flex;align-items:center;justify-content:center;color:var(--dim)">${ic("music")}</div>`;
}
function profHead(p, sub, btns){
  return `<div class="prof-head">${profCover(p)}<div class="prof-info">
      <div class="prof-name"></div>
      <div class="prof-sub">${sub}</div>
      <div class="prof-btns">${btns}</div>
    </div></div>`;
}
function profTabList(p, id){
  if(id === "top") return p.top || [];
  if(id === "ym") return p.popular || [];
  if(id === "yt") return p.yt || [];
  if(id === "sc") return p.sc || [];
  return [];
}
function renderArtist(p){
  const isFav = favorites.some(f => f.kind === "artist" && f.key === p.key);
  const genres = (p.genres || []).join(" · ");
  const have = {albums: p.albums.length, top: (p.top || []).length, ym: p.popular.length, yt: p.yt.length, sc: p.sc.length};
  const tabs = PROF_TABS.filter(([id]) => have[id] > 0);
  if(!tabs.some(([id]) => id === profTab)) profTab = tabs.length ? tabs[0][0] : "albums";
  const sub = esc([genres,
    p.albums.length && p.albums.length + " альбом(ов)",
    (p.top || []).length && (p.top || []).length + " треков"].filter(Boolean).join(" · ") || "исполнитель");
  $("#tracks").innerHTML = `<div class="prof">
      <div class="prof-head">
        ${profCover(p)}
        <div class="prof-info">
          <div class="prof-name"></div>
          <div class="prof-sub">${sub}</div>
          <div class="prof-btns">
            <button id="afav" class="set-btn"></button>
            ${(p.top || []).length ? `<button id="aplay" class="set-btn">${ic("play")}играть всё</button>` : ""}
          </div>
        </div>
        <div class="prof-side">
          ${tabs.map(([id, nm]) => `<button class="ptab${id === profTab ? " on" : ""}" data-tab="${id}">${nm}</button>`).join("")}
        </div>
      </div>
      <div id="prof-body"></div>
      ${(p.similar || []).length ? `<div class="sec-h">Похожие исполнители</div><div class="chips" id="p-sim"></div>` : ""}
    </div>`;
  $(".prof-name").textContent = p.name;
  renderProfBody(p);
  document.querySelectorAll(".ptab").forEach(b => {
    b.onclick = () => { profTab = b.dataset.tab; renderArtist(curArtist); };
  });
  const sim = $("#p-sim");
  if(sim) p.similar.forEach(s => {
    const c = document.createElement("span");
    c.className = "chip";
    c.innerHTML = `${s.cover ? `<img src="${esc(s.cover)}" loading="lazy">` : ""}<span></span>`;
    c.querySelector("span").textContent = s.name || "";
    c.onclick = () => openArtist(s.name, s.id);
    sim.appendChild(c);
  });
  const b = $("#afav");
  setFavBtn(b, isFav);
  b.onclick = () => toggleFav({kind:"artist", key:p.key, name:p.name, cover:p.cover || "", sub:genres}).then(on => setFavBtn(b, on));
  const ap = $("#aplay");
  if(ap) ap.onclick = () => playList(p.top || p.popular || p.yt || [], 0);
}
function renderProfBody(p){
  const box = $("#prof-body");
  if(profTab === "albums"){
    if(!p.albums.length){ box.innerHTML = `<div class="empty">альбомов нет</div>`; return; }
    box.innerHTML = `<div class="plist-head"><span>альбомы · ${p.albums.length} · новые сверху</span></div><div class="agrid" id="p-alb"></div>`;
    const alb = $("#p-alb");
    p.albums.forEach(a => {
      const d = document.createElement("div");
      d.className = "acard";
      d.innerHTML = `${a.cover ? `<img src="${esc(a.cover)}" loading="lazy">` : `<div class="ph" style="width:128px;height:128px;border-radius:12px;background:var(--panel2);display:flex;align-items:center;justify-content:center">${ic("disc")}</div>`}<div class="anm"></div><div class="ayr">${a.year || ""}</div>`;
      d.querySelector(".anm").textContent = a.title || "";
      d.title = `${a.title || ""}${a.year ? " · " + a.year : ""}`;
      d.onclick = () => openAlbum(a.id);
      alb.appendChild(d);
    });
    return;
  }
  const list = profTabList(p, profTab);
  box.innerHTML = `<div class="plist-head"><span>${PROF_NAMES[profTab]} · ${list.length} треков по популярности</span>`
    + `<button id="pplay" class="set-btn">${ic("play")}играть всё</button></div><ul id="p-list" class="plist"></ul>`;
  fillList($("#p-list"), list, "треков нет");
  $("#pplay").onclick = () => playList(list, 0);
}

/* ---------- альбом ---------- */
async function openAlbum(id){
  if(!id) return;
  waveMode = false;
  showWaveScreen(false);
  view = "album";
  markNav(null);
  setViewTitle("Альбом");
  curAlbum = null;
  $("#tracks").innerHTML = `<li class="empty">загружаю альбом…</li>`;
  const a = await api("/api/album?id=" + encodeURIComponent(id));
  if(!a || a.error){ $("#tracks").innerHTML = `<li class="empty">${esc((a && a.error) || "альбом не открылся")}</li>`; return; }
  curAlbum = a;
  renderAlbum(a);
}
function renderAlbum(a){
  const isFav = favorites.some(f => f.kind === "album" && f.key === a.key);
  const extra = [a.year, a.genre, a.track_count + " треков"].filter(Boolean).join(" · ");
  const sub = `<span id="al-artist" class="lnk"></span>` + (extra ? " · " + esc(extra) : "");
  const btns = `<button id="bfav" class="set-btn"></button><button id="bplay" class="set-btn">${ic("play")}играть альбом</button>`;
  $("#tracks").innerHTML = `<div class="prof">`
    + profHead(a, sub, btns)
    + `<ul id="a-tr" class="plist"></ul></div>`;
  $(".prof-name").textContent = a.title || "";
  const ar = $("#al-artist");
  ar.textContent = a.artist || "";
  if(firstArtist(a.artist)) ar.onclick = () => openArtist(firstArtist(a.artist));
  fillList($("#a-tr"), a.tracks, "в альбоме нет доступных треков");
  const b = $("#bfav");
  setFavBtn(b, isFav);
  b.onclick = () => toggleFav({kind:"album", key:a.key, name:a.title, cover:a.cover || "", sub:a.artist || ""}).then(on => setFavBtn(b, on));
  $("#bplay").onclick = () => playList(a.tracks, 0);
}

/* ---------- настройки ---------- */
async function saveSettings(patch){
  settings = await api("/api/settings", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(patch)});
  return settings;
}
async function renderSettings(){
  setViewTitle("Настройки");
  const [st, stats, yms, ssc] = await Promise.all([api("/api/settings"), api("/api/stats"), api("/api/ym/status").catch(() => ({authed:false})), api("/api/scrobble/status").catch(() => ({}))]);
  settings = st;
  const p = st.wave_platforms;
  const acc = yms.account || {};
  const who = yms.authed ? (acc.name || acc.login || "пользователь Яндекс") : "";
  const xfSec = Math.max(0, Math.min(12, Math.round(+st.crossfade || 0)));
  $("#tracks").innerHTML = `
    <div class="set">
      <div class="set-sec">
        <div class="set-h">${ic("palette")}Оформление</div>
        <div class="set-row">Цвет темы:
          <div class="theme-sw">
            <button data-theme="green" class="${(st.theme || "green") === "green" ? "on" : ""}">зелёная</button>
            <button data-theme="blue" class="${st.theme === "blue" ? "on" : ""}">синяя</button>
            <button data-theme="pink" class="${st.theme === "pink" ? "on" : ""}">розовая</button>
          </div>
        </div>
        <div class="set-note">Зелёная — спокойная, синяя — прохладная, розовая — тёплая. Выбор сохраняется и применяется сразу.</div>
      </div>
      <div class="set-sec">
        <div class="set-h">${ic("music")}Яндекс Музыка</div>
        <div id="ym-sec" class="set-row">
          ${yms.authed
            ? `<span>${ic("heart")} вошли как <b>${esc(who)}</b></span><button id="ym-out" class="set-btn">выйти</button>`
            : `<button id="ym-in" class="set-btn">войти через Яндекс</button>`}
        </div>
        <div class="set-note">Вход по коду: откроешь страницу Яндекса, введёшь код — аккаунт подключится. Нужен для треков Яндекса, «Новинок» от избранных артистов и синхронизированного текста. Нет аккаунта — зарегистрируйся на странице входа.</div>
      </div>
      <div class="set-sec">
        <div class="set-h">${ic("radio")}Скробблинг</div>
        <div class="set-row">Last.fm:
          ${ssc.lfm
            ? `<span>вошли как <b>${esc(ssc.lfm_name || "пользователь")}</b></span><button id="lfm-out" class="set-btn">выйти</button>`
            : `<button id="lfm-in" class="set-btn">войти в Last.fm</button>`}
        </div>
        <div class="set-row">
          <input type="text" id="set-lfm-key" placeholder="Last.fm API key" value="${esc(st.lfm_key || "")}" spellcheck="false">
          <input type="password" id="set-lfm-secret" placeholder="API secret" value="${esc(st.lfm_secret || "")}" spellcheck="false">
        </div>
        <div class="set-row">ListenBrainz:
          ${ssc.lb_name
            ? `<span>подключён как <b>${esc(ssc.lb_name)}</b></span>`
            : ssc.lb
              ? `<span>токен задан, не проверен</span><button id="lb-check" class="set-btn">проверить</button>`
              : `<span>не подключён</span>`}
        </div>
        <div class="set-row"><input type="password" id="set-lb-token" placeholder="токен пользователя ListenBrainz" value="${esc(st.lb_token || "")}" spellcheck="false"></div>
        <div id="lfm-box"></div>
        <div class="set-note">Отправляет прослушанное в Last.fm и ListenBrainz. Для Last.fm нужны ключ и секрет приложения — зарегистрируй бесплатно на last.fm/api/account/create (callback URL не нужен), вставь сюда и войди. Токен ListenBrainz — на странице профиля listenbrainz.org. Трек засчитывается как прослушанный на 50% или через 30 секунд — что раньше (правило Last.fm); в «сейчас играет» уходит сразу при старте.</div>
      </div>
      <div class="set-sec">
        <div class="set-h">${ic("globe")}Доступ через прокси</div>
        <div class="set-row"><input type="text" id="set-proxy" placeholder="http://127.0.0.1:10809 или socks5://127.0.0.1:10808" value="${esc(st.proxy || "")}" spellcheck="false"></div>
        <div class="set-note">Если YouTube Music и SoundCloud не открываются — укажи адрес прокси (v2ray/xray или свой сервер): поиск и воспроизведение пойдут через него, браузеру прокси не нужен. Пусто — выключено. Яндекс Музыка и локальные файлы работают без прокси. Формат: <b>http://хост:порт</b> или <b>socks5://[логин:пароль@]хост:порт</b>.</div>
      </div>
      <div class="set-sec">
        <div class="set-h">${ic("heart")}Моя волна</div>
        <div class="set-row">Площадки:
          <label><input type="checkbox" data-plat="yt" ${p.yt ? "checked" : ""}> YT Music</label>
          <label><input type="checkbox" data-plat="sc" ${p.sc ? "checked" : ""}> SoundCloud</label>
          <label><input type="checkbox" data-plat="ym" ${p.ym ? "checked" : ""}> Яндекс</label>
        </div>
        <div class="set-row">Slowed / sped up версии:
          <select id="set-versions">
            <option value="all" ${st.versions === "all" ? "selected" : ""}>показывать все</option>
            <option value="no_mods" ${st.versions === "no_mods" ? "selected" : ""}>исключить slowed·sped up</option>
            <option value="only_mods" ${st.versions === "only_mods" ? "selected" : ""}>только slowed·sped up</option>
          </select>
        </div>
        <div class="set-note">Волна строится из твоих лайков: лайки YT → радио по мотивам, лайки SoundCloud → похожие треки SC, лайки Яндекса → похожие Яндекс. Настройки применятся при следующей сборке волны.</div>
      </div>
      <div class="set-sec">
        <div class="set-h">${ic("play")}Воспроизведение</div>
        <div class="set-row"><label><input type="checkbox" id="set-pitch" ${st.pitch ? "checked" : ""}> сохранять высоту голоса (без slowed/nightcore-эффекта)</label></div>
        <div class="set-row">Кроссфейд между треками: <input type="number" id="set-xfade" min="0" max="12" step="1" value="${xfSec}"> сек (0 — выключен)</div>
        <div class="set-note">Кнопка в плеере переключает режимы: orig → slowed → sped up. Режим держится при смене треков и сбрасывается на orig при обновлении страницы; громкость запоминается. Без галочки тон меняется вместе со скоростью — как в настоящих slowed-версиях.
          <br><br>Кроссфейд — плавный переход: следующий трек подмешивается за указанное число секунд до конца текущего. В волне, при повторе одного трека и с таймером сна «после трека» не работает.
          <br><br>Горячие клавиши: <b>Space</b> — плей/пауза · <b>← / →</b> — трек назад/вперёд · <b>Shift+←/→</b> — перемотка ±10 c · <b>L</b> — лайк · <b>M</b> — звук · <b>S</b> — шафл · <b>R</b> — повтор · <b>Q</b> — очередь · <b>T</b> — текст песни. Работает и Media Session: клавиши наушников и управление из уведомления Linux.</div>
      </div>
      <div class="set-sec">
        <div class="set-h">${ic("database")}Данные</div>
        <div class="set-row">История: ${stats.history} · Лайки: ${stats.likes} · Плейлисты: ${stats.playlists}</div>
        <div class="set-row">Кэш треков: ${stats.cache_files} файлов (${stats.cache_mb} МБ) · ссылок потоков: ${stats.url_cache}</div>
        <div class="set-row">Скачано оффлайн: ${stats.downloads} файлов (${stats.downloads_mb} МБ) · вкладка «Загрузки»</div>
        <div class="set-row">
          <button id="clr-hist" class="set-btn">${ic("trash")}очистить историю</button>
          <button id="clr-cache" class="set-btn">${ic("trash")}очистить кэш</button>
        </div>
      </div>
    </div>`;
  document.querySelectorAll("[data-plat]").forEach(cb => {
    cb.onchange = () => saveSettings({wave_platforms: {...settings.wave_platforms, [cb.dataset.plat]: cb.checked}});
  });
  $("#set-versions").onchange = e => saveSettings({versions: e.target.value});
  const proxyIn = $("#set-proxy");
  if(proxyIn) proxyIn.onchange = () => {          // onchange — по потере фокуса/Enter, а не на каждый символ
    const v = proxyIn.value.trim();
    saveSettings({proxy: v}).then(() => status(v ? "прокси включён: " + v : "прокси выключен"));
  };
  document.querySelectorAll(".theme-sw button").forEach(b => {
    b.onclick = () => { setTheme(b.dataset.theme, true); status("тема: " + ({green: "зелёная", blue: "синяя", pink: "розовая"})[b.dataset.theme]); };
  });
  $("#set-pitch").onchange = e => saveSettings({pitch: e.target.checked}).then(applyRate);
  const xfIn = $("#set-xfade");
  if(xfIn) xfIn.onchange = () => {
    const v = Math.max(0, Math.min(12, Math.round(+xfIn.value || 0)));
    xfIn.value = v;
    saveSettings({crossfade: v}).then(() => status(v ? "кроссфейд: " + v + " сек" : "кроссфейд выключен"));
  };
  const ymIn = $("#ym-in");
  if(ymIn) ymIn.onclick = () => ymLoginBox($("#ym-sec"), () => {
    status("вход в Яндекс Музыку выполнен");
    renderSettings();
  });
  const ymOut = $("#ym-out");
  if(ymOut) ymOut.onclick = async () => {
    if(!confirm("Выйти из аккаунта Яндекса? Треки Яндекса и новинки перестанут работать.")) return;
    let r = null;
    try{ r = await api("/api/ym/logout", {method:"POST"}); }catch{}
    if(r && r.authed === false){
      status("вышли из Яндекс Музыки");
      renderSettings();
    } else {
      status("выйти не вышло: похоже, сервер запущен до обновления — перезапусти tune.py");
    }
  };
  const lfmKeyIn = $("#set-lfm-key"), lfmSecretIn = $("#set-lfm-secret"), lbTokenIn = $("#set-lb-token");
  if(lfmKeyIn) lfmKeyIn.onchange = () => saveSettings({lfm_key: lfmKeyIn.value.trim()}).then(() => status("ключ Last.fm API сохранён"));
  if(lfmSecretIn) lfmSecretIn.onchange = () => saveSettings({lfm_secret: lfmSecretIn.value.trim()}).then(() => status("секрет Last.fm API сохранён"));
  const checkLb = async () => {
    status("проверяю токен ListenBrainz…");
    let r = null;
    try{ r = await api("/api/scrobble/lb/check", {method:"POST"}); }catch{}
    status(r && r.user_name ? `ListenBrainz: ${r.user_name}` : "токен не принят — проверь его на listenbrainz.org");
    renderSettings();
  };
  if(lbTokenIn) lbTokenIn.onchange = async () => {
    const v = lbTokenIn.value.trim();
    await saveSettings({lb_token: v});
    await refreshScrob();
    if(!v){ status("токен ListenBrainz очищен"); return renderSettings(); }
    await checkLb();
  };
  const lfmIn = $("#lfm-in");
  if(lfmIn) lfmIn.onclick = () => {
    if(!(lfmKeyIn && lfmKeyIn.value.trim()) || !(lfmSecretIn && lfmSecretIn.value.trim())){ status("сначала укажи API key и secret Last.fm"); return; }
    lfmLoginBox($("#lfm-box"), () => { status("вход в Last.fm выполнен"); renderSettings(); });
  };
  const lfmOut = $("#lfm-out");
  if(lfmOut) lfmOut.onclick = async () => {
    if(!confirm("Выйти из Last.fm? Прослушивания перестанут отправляться.")) return;
    await api("/api/scrobble/logout", {method:"POST"});
    await refreshScrob();
    status("вышли из Last.fm");
    renderSettings();
  };
  const lbCheck = $("#lb-check");
  if(lbCheck) lbCheck.onclick = checkLb;
  $("#clr-hist").onclick = async () => {
    if(!confirm("Очистить историю прослушивания?")) return;
    await api("/api/clear/history", {method:"POST"});
    history = [];
    status("История очищена");
    renderSettings();
  };
  $("#clr-cache").onclick = async () => {
    if(!confirm("Очистить кэш треков? SoundCloud-треки скачаются заново при следующем прослушивании.")) return;
    const r = await api("/api/clear/cache", {method:"POST"});
    status(`Кэш очищен, освобождено ${r.freed_mb} МБ`);
    renderSettings();
  };
}

$("#nav-local").onclick  = () => { waveMode = false; setView("local"); };
$("#nav-likes").onclick  = () => { waveMode = false; setView("likes"); };
$("#nav-history").onclick = () => { waveMode = false; setView("history"); };
$("#nav-top").onclick    = () => { waveMode = false; setView("top"); };
$("#nav-new").onclick    = () => { waveMode = false; setView("new"); };
$("#nav-dl").onclick     = () => { waveMode = false; setView("dl"); };
$("#nav-settings").onclick = () => { waveMode = false; setView("settings"); };
async function setView(v){
  showWaveScreen(false);
  markNav(v);
  view = v;
  if(v !== "likes") exitSeedMode();
  $("#seed-btn").style.display = v === "likes" ? "" : "none";
  if(v === "local"){ setViewTitle("Моя музыка"); renderLocal(await api("/api/local")); }
  else if(v === "likes"){ await loadLikes(); setViewTitle("Лайки"); renderTracks(liked); }
  else if(v === "history"){ await loadHistory(); setViewTitle("История · последние 50"); renderTracks(history); }
  else if(v === "top"){ await renderTop(); }
  else if(v === "new"){ setViewTitle("Новинки от избранных"); await renderNew(); }
  else if(v === "dl"){ await renderDownloads(); }
  else if(v === "settings"){ await renderSettings(); }
  else { setViewTitle("Поиск"); $("#tracks").innerHTML = `<li class="empty">введи запрос сверху</li>`; setSaveBtn(false); }
}

/* ---------- панель очереди ---------- */
let qpDrag = -1;
function qpRow(t, i, isCur){
  const li = document.createElement("li");
  li.className = "qrow" + (isCur ? " cur" : "");
  li.draggable = !isCur;
  li.dataset.i = i;
  li.innerHTML = `<span class="q-n">${isCur ? ic("play") : i + 1}</span><span class="q-t"></span><span class="q-a"></span>`;
  li.querySelector(".q-t").textContent = t.title || t.name || "";
  li.querySelector(".q-a").textContent = t.artist || "";
  li.title = "Играть";
  li.onclick = () => playAt(queue, i);
  li.addEventListener("dragstart", e => { qpDrag = i; li.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; });
  li.addEventListener("dragend", () => { qpDrag = -1; li.classList.remove("dragging"); });
  li.addEventListener("dragover", e => { if(qpDrag >= 0 && !isCur){ e.preventDefault(); li.classList.add("over"); } });
  li.addEventListener("dragleave", () => li.classList.remove("over"));
  li.addEventListener("drop", e => {
    e.preventDefault(); li.classList.remove("over");
    if(qpDrag < 0 || qpDrag === i) return;
    const curT = queue[qi];                       // текущий трек никуда не денется
    const [mv] = queue.splice(qpDrag, 1);
    queue.splice(i, 0, mv);
    qi = Math.max(0, queue.indexOf(curT));
    qpDrag = -1;
    renderQueuePanel(); savePlayer();
  });
  return li;
}
function renderQueuePanel(){
  const cur = $("#qp-cur"), nxt = $("#qp-next");
  cur.innerHTML = ""; nxt.innerHTML = "";
  const t = queue[qi];
  if(!t){
    cur.innerHTML = `<li class="qp-empty">ничего не играет</li>`;
    nxt.innerHTML = `<li class="qp-empty">очередь пуста</li>`;
    return;
  }
  cur.appendChild(qpRow(t, qi, true));
  if(qi + 1 >= queue.length){ nxt.innerHTML = `<li class="qp-empty">это последний трек</li>`; return; }
  queue.slice(qi + 1).forEach((tt, k) => nxt.appendChild(qpRow(tt, qi + 1 + k, false)));
}
function toggleQueuePanel(on){
  const p = $("#queue-panel");
  const open = on === undefined ? !p.classList.contains("open") : on;
  if(open){ $("#lyr-panel").classList.remove("open"); renderQueuePanel(); }   // боковые панели не пересекаются
  p.classList.toggle("open", open);
}
$("#queue-btn").onclick = () => toggleQueuePanel();
$("#t-like").onclick = () => { const t = queue[qi]; if(t && t.id) toggleLike(t); };
$("#qp-close").onclick = () => toggleQueuePanel(false);
/* «играть следующим»: вставить трек сразу за текущий */
function playNextInQueue(t){
  if(!queue.length || qi < 0){ playAt([t], 0); return; }
  queue.splice(qi + 1, 0, t);
  if(waveMode && Array.isArray(waveQueue)) waveQueue.splice(waveQi + 1, 0, t);
  renderQueuePanel(); savePlayer();
  status("будет играть следующим: " + (t.title || t.name));
}

/* ---------- состояние плеера: сохранение и восстановление ---------- */
let playerSaveT = null;
function savePlayer(){
  clearTimeout(playerSaveT);
  playerSaveT = setTimeout(savePlayerNow, 800);   // дебаунс: не спамим сервером
}
function savePlayerNow(){
  clearTimeout(playerSaveT);
  if(!queue.length || qi < 0) return;
  const body = JSON.stringify({queue, qi, time: audio.currentTime || 0, waveMode: !!waveMode});
  try{
    if(navigator.sendBeacon) navigator.sendBeacon("/api/player", new Blob([body], {type: "application/json"}));
    else fetch("/api/player", {method:"POST", headers:{"Content-Type":"application/json"}, body, keepalive:true}).catch(()=>{});
  }catch{}
}
window.addEventListener("pagehide", savePlayerNow);
async function restorePlayer(){
  let st;
  try{ st = await api("/api/player"); }catch{ return; }
  if(!st || !Array.isArray(st.queue) || !st.queue.length) return;
  queue = st.queue;
  qi = Math.max(0, Math.min(st.qi | 0, queue.length - 1));
  waveMode = !!st.waveMode;
  if(waveMode){ waveQueue = queue; waveQi = qi; }
  await playAt(queue, qi, {noPlay: true, seek: st.time || 0});
  const t = queue[qi];
  status(`плеер восстановлен: ${(t && (t.title || t.name)) || "трек"} — нажми «играть», чтобы продолжить`);
}

/* ---------- таймер сна ---------- */
let sleepT = null, sleepAfterTrack = false;
$("#sleep").onchange = () => {
  clearTimeout(sleepT); sleepT = null; sleepAfterTrack = false;
  const v = $("#sleep").value;
  if(v === "track"){
    sleepAfterTrack = true;
    status("таймер сна: пауза в конце текущего трека");
  } else if(v !== "0"){
    const min = Math.round(+v / 60);
    sleepT = setTimeout(() => { audio.pause(); status("таймер сна: пауза — сладких снов"); }, +v * 1000);
    status(`таймер сна: пауза через ${min} мин`);
  } else {
    status("таймер сна: выключен");
  }
};

/* ---------- M3U: импорт файла ---------- */
$("#imp-m3u").onclick = () => $("#imp-m3u-file").click();
$("#imp-m3u-file").onchange = async e => {
  const f = e.target.files && e.target.files[0];
  e.target.value = "";
  if(!f) return;
  const text = await f.text();
  let list = [];
  try{
    list = await api("/api/import/m3u", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({text})});
  }catch{ list = []; }
  if(!Array.isArray(list) || !list.length){ status("в M3U не нашлось треков со ссылками"); return; }
  waveMode = false; showWaveScreen(false);
  setViewTitle("M3U: " + f.name);
  renderTracks(list);
  status(`M3U: ${list.length} треков — сохрани список в плейлист кнопкой сверху`);
};

/* ---------- своя волна: ручной выбор seed-треков ---------- */
let seedMode = false;
const seedSet = new Set();
const seedKey = t => (t.type || "") + ":" + t.id;
function updateSeedBar(){
  $("#seed-n").textContent = "выбрано: " + seedSet.size;
  $("#seed-go").style.opacity = seedSet.size ? "1" : ".45";
}
function exitSeedMode(){
  seedMode = false; seedSet.clear();
  $("#seed-bar").style.display = "none";
  document.querySelectorAll(".tr.seed-pick").forEach(el => el.classList.remove("seed-pick"));
}
function toggleSeed(t, li){
  const k = seedKey(t);
  if(seedSet.has(k)){ seedSet.delete(k); li.classList.remove("seed-pick"); }
  else { seedSet.add(k); li.classList.add("seed-pick"); }
  updateSeedBar();
}
$("#seed-btn").onclick = () => {
  seedMode = true; updateSeedBar();
  $("#seed-bar").style.display = "flex";
  status("кликай треки — выберешь seed-треки для своей волны");
};
$("#seed-x").onclick = () => exitSeedMode();
$("#seed-go").onclick = async () => {
  if(!seedSet.size){ status("выбери хотя бы один трек"); return; }
  const seeds = liked.filter(t => seedSet.has(seedKey(t)));
  exitSeedMode();
  waveMode = true;
  showWaveScreen(true);
  status("собираю волну из выбранных треков…");
  let tracks = [];
  try{
    tracks = await api("/api/wave", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({seeds})});
  }catch{}
  if(!Array.isArray(tracks) || !tracks.length){ status("из этих seed-треков волну собрать не вышло"); return; }
  waveQueue = tracks; waveQi = 0; waveBuilt = true;
  setWaveInfo(tracks[0]);
  playAt(tracks, 0);
};

/* ---------- топ прослушиваний ---------- */
let topPeriod = "week";
async function renderTop(period){
  topPeriod = period || topPeriod;
  setViewTitle("Топ · " + (topPeriod === "week" ? "неделя" : "всё время"));
  const ul = $("#tracks");
  ul.innerHTML = `<li class="empty">собираю статистику…</li>`;
  let data = {tracks: [], artists: []};
  try{ data = await api("/api/top?period=" + topPeriod); }catch{}
  ul.innerHTML = "";
  const sw = document.createElement("li");
  sw.className = "top-sw";
  sw.innerHTML = `<button data-p="week" class="${topPeriod === "week" ? "on" : ""}">неделя</button><button data-p="all" class="${topPeriod === "all" ? "on" : ""}">всё время</button>`;
  sw.querySelectorAll("button").forEach(b => b.onclick = () => renderTop(b.dataset.p));
  ul.appendChild(sw);
  const tracks = (data.tracks || []).filter(t => t.url || t.path || t.id);
  const arts = data.artists || [];
  if(!tracks.length && !arts.length){
    const em = document.createElement("li");
    em.className = "empty";
    em.textContent = "пока нечего показать — включи музыку, и статистика соберётся";
    ul.appendChild(em);
    return;
  }
  if(tracks.length){
    const h1 = document.createElement("li"); h1.className = "album-h"; h1.textContent = "треки"; ul.appendChild(h1);
    tracks.forEach((t, i) => ul.appendChild(trackLi(t, i, tracks)));
  }
  if(arts.length){
    const h2 = document.createElement("li"); h2.className = "album-h"; h2.textContent = "артисты"; ul.appendChild(h2);
    arts.forEach((a, i) => {
      const li = document.createElement("li");
      li.className = "top-art";
      li.innerHTML = `<span class="ta-n">${i + 1}</span><span class="ta-a"></span><span class="ta-c">${a.n} ${ic("play")}</span>`;
      li.querySelector(".ta-a").textContent = a.artist || "";
      li.title = "Открыть исполнителя";
      li.onclick = () => openArtist(firstArtist(a.artist));
      ul.appendChild(li);
    });
  }
}

/* ---------- новинки от избранных артистов ---------- */
async function renderNew(){
  const ul = $("#tracks");
  ul.innerHTML = `<li class="empty">смотрю, что выходят у избранных…</li>`;
  let rel = [];
  try{ rel = await api("/api/new_releases?months=6"); }catch{}
  if(!Array.isArray(rel) || !rel.length){
    ul.innerHTML = `<li class="empty">пока пусто: нужен вход в Яндекс Музыку и пара артистов в избранном<br><br><button id="go-ym" class="ymgo">подключить Яндекс в настройках</button></li>`;
    const b = $("#go-ym");
    if(b) b.onclick = () => setView("settings");
    return;
  }
  ul.innerHTML = "";
  const wrap = document.createElement("li");
  wrap.className = "rel-wrap";
  const grid = document.createElement("div");
  grid.className = "rel-grid";
  rel.forEach(a => {
    const card = document.createElement("div");
    card.className = "rel-card";
    const img = a.cover ? `<img src="${esc(a.cover)}" loading="lazy">` : `<div class="ph">${ic("disc")}</div>`;
    card.innerHTML = `${img}<div class="rc-t"></div><div class="rc-a"></div>`;
    card.querySelector(".rc-t").textContent = (a.title || "") + (a.year ? " · " + a.year : "");
    card.querySelector(".rc-a").textContent = a.artist || "";
    card.title = "Открыть альбом";
    card.onclick = () => openAlbum(a.id);
    grid.appendChild(card);
  });
  wrap.appendChild(grid);
  ul.appendChild(wrap);
}

/* ---------- текст песни ---------- */
let lyrLines = [], lyrHi = -1;
function toggleLyrics(on){
  const p = $("#lyr-panel");
  const open = on === undefined ? !p.classList.contains("open") : on;
  if(open){ $("#queue-panel").classList.remove("open"); loadLyricsForCurrent(); }
  p.classList.toggle("open", open);
}
$("#lyr-btn").onclick = () => toggleLyrics();
$("#lyr-close").onclick = () => toggleLyrics(false);
function parseLrc(text){
  const out = [];
  String(text).split(/\r?\n/).forEach(line => {
    const clean = line.replace(/\[[^\]]*\]/g, "").trim();
    if(!clean) return;
    const ms = [...line.matchAll(/\[(\d{1,2}):(\d{2})(?:[.:](\d{1,2}))?\]/g)];
    if(ms.length){
      ms.forEach(m => out.push({time: +m[1] * 60 + +m[2] + (m[3] ? +("0." + m[3]) : 0), text: clean}));
    } else {
      out.push({time: -1, text: clean});
    }
  });
  out.sort((a, b) => a.time - b.time);
  return out;
}
async function loadLyricsForCurrent(){
  const t = queue[qi];
  const body = $("#lyr-body");
  const my = playToken;                       // если трек сменился, пока грузились — не рисуем
  lyrLines = []; lyrHi = -1;
  if(!t){ body.innerHTML = `<span class="empty">ничего не играет</span>`; return; }
  body.innerHTML = `<span class="empty">ищу текст…</span>`;
  let d = null;
  try{
    d = await api("/api/lyrics?id=" + encodeURIComponent(t.id || "") +
      "&type=" + encodeURIComponent(t.type || "") +
      "&title=" + encodeURIComponent(t.title || t.name || "") +
      "&artist=" + encodeURIComponent(t.artist || "") +
      "&dur=" + encodeURIComponent(t.duration || 0));
  }catch{}
  if(my !== playToken || !$("#lyr-panel").classList.contains("open")) return;
  if(!d || (!d.synced && !d.plain)){
    body.innerHTML = `<span class="empty">текст не найден</span>`;
    return;
  }
  if(d.synced){
    lyrLines = parseLrc(d.synced);
    body.innerHTML = "";
    lyrLines.forEach(ln => {
      const sp = document.createElement("span");
      sp.className = "lrc";
      sp.textContent = ln.text;
      if(ln.time >= 0) sp.onclick = () => { audio.currentTime = ln.time + 0.05; audio.play().catch(()=>{}); };
      body.appendChild(sp);
    });
    highlightLrc(true);
  } else {
    body.textContent = d.plain;
  }
}
function highlightLrc(force){
  if(!lyrLines.length) return;
  const ct = audio.currentTime;
  let k = -1;
  for(let i = 0; i < lyrLines.length; i++){ if(lyrLines[i].time <= ct + 0.3) k = i; else break; }
  if(k === lyrHi && !force) return;
  lyrHi = k;
  const body = $("#lyr-body");
  body.querySelectorAll(".lrc.on").forEach(el => el.classList.remove("on"));
  const el = body.children[k];
  if(el){ el.classList.add("on"); el.scrollIntoView({block: "center", behavior: force ? "auto" : "smooth"}); }
}

loadLikes(); loadPlaylists(); loadFavs(); refreshScrob(); loadDlState();
restorePlayer();
api("/api/settings").then(st => {
  settings = st;
  setTheme(st.theme, false);   // тема из серверных настроек
  modeIdx = 0;                       // при обновлении страницы режим сбрасывается на orig
  applyRate();
  const v = typeof st.volume === "number" ? Math.min(1, Math.max(0, st.volume)) : 0.8;
  masterVol = v;
  audio.volume = v; other.volume = v;      // громкость — единственное, что запоминается
  $("#vol").value = Math.round(v * 100);
  fillRange($("#vol"));
});
setView("search");
