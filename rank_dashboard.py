"""Local browser dashboard for the active The Spell Brigade hero.

It exposes a read-only JSON endpoint on localhost and never writes to the
game process, save files, or network.
"""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import time
import webbrowser

from watch_live_ranks import (
    HERO_NAMES,
    active_curse_wizard_rank_bonus,
    live_run_gold,
    gameassembly_base,
    live_difficulty,
    live_run_time_seconds,
    live_rank_records,
    local_player,
    projected_rank,
    rank_display_xp_per_minute,
    selected_hero_id,
)
from watch_live_sacrifice import (
    PROCESS_QUERY_INFORMATION,
    PROCESS_VM_READ,
    game_pid,
    kernel32,
)


PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Spell Brigade — Live Tracker</title>
<style>
:root { color-scheme: dark; --ink:#f7f1ff; --muted:#b9acca; --bg:#100b19; --panel:#1b1229; --line:#3a2854; --violet:#9c6cff; --cyan:#63e6ff; }
* { box-sizing:border-box } body { margin:0; min-height:100vh; display:grid; place-items:center; padding:24px; background:radial-gradient(circle at 15% 10%,#3d2160 0,transparent 32%),radial-gradient(circle at 90% 90%,#103a58 0,transparent 36%),var(--bg); font-family:Inter,Segoe UI,Arial,sans-serif; color:var(--ink) }
main { width:min(100%,620px) } .eyebrow { margin:0 0 10px; color:var(--cyan); font-size:12px; font-weight:750; letter-spacing:.14em; text-transform:uppercase }.card { overflow:hidden; border:1px solid var(--line); border-radius:24px; background:linear-gradient(145deg,rgba(35,23,52,.97),rgba(18,12,31,.97)); box-shadow:0 24px 80px rgba(0,0,0,.35) }.top { padding:26px 28px 20px; border-bottom:1px solid var(--line) }.top h1 { margin:0; font-size:clamp(27px,6vw,42px); letter-spacing:-.04em }.status { display:inline-flex; align-items:center; gap:8px; margin-top:15px; padding:7px 10px; border-radius:999px; background:#281c3b; color:var(--muted); font-size:13px }.dot { width:8px; height:8px; border-radius:50%; background:#8e819e }.dot.live { background:#6fffc0; box-shadow:0 0 14px #6fffc0 }.body { padding:28px }.hero { color:var(--cyan); font-size:20px; font-weight:760 }.rankline { display:flex; align-items:flex-end; gap:13px; margin-top:8px }.rank { font-size:76px; line-height:.86; font-weight:850; letter-spacing:-.07em; color:#fff }.ranklabel { padding-bottom:8px; color:var(--muted); font-size:16px }.track { height:14px; margin:28px 0 10px; overflow:hidden; border-radius:99px; background:#120d1c; border:1px solid #4a3169 }.bar { width:0%; height:100%; border-radius:inherit; background:linear-gradient(90deg,var(--violet),var(--cyan)); box-shadow:0 0 20px rgba(99,230,255,.5); transition:width .35s ease }.progress { display:flex; justify-content:space-between; color:var(--muted); font-size:14px }.progress strong { color:var(--ink); font-size:16px }.prestige { margin-top:25px; display:inline-flex; gap:9px; align-items:center; padding:10px 13px; border-radius:12px; background:#281a3d; border:1px solid #50316f; color:#e7d9ff }.hint { min-height:130px; display:grid; place-items:center; text-align:center; color:var(--muted); line-height:1.5 }.footer { margin:17px 3px 0; color:#8f819f; font-size:12px; text-align:center }
:root { color-scheme:light; --page:#bdbdbd; --surface:#d0d0d0; --surface-soft:#c3c3c5; --border:#a4a4a6; --ink:#222329; --muted:#65666c; --accent:#4e7fe8; --success:#218151; --shadow:rgba(30,30,34,.12); }
:root[data-theme="dark"] { color-scheme:dark; --page:#302f35; --surface:#39383e; --surface-soft:#45444a; --border:#57565c; --ink:#f3f3f4; --muted:#b4b4b8; --accent:#78a2ff; --success:#67d39d; --shadow:rgba(0,0,0,.35); }
body { background:var(--page); color:var(--ink); padding:20px; }
main { width:min(100%,560px) }
.eyebrow { color:var(--muted); font-size:11px; font-weight:650; letter-spacing:.1em; }
.card { border:1px solid var(--border); border-radius:14px; background:var(--surface); box-shadow:none; }
.top { position:relative; min-height:58px; padding:18px 24px; border-color:var(--border); }
.top h1 { font-size:28px; letter-spacing:-.03em; }
.body { padding:24px; }
.status { margin:0; padding:0; background:none; color:var(--muted); }
.dot.live { background:var(--success); box-shadow:none; }
.hero { color:var(--ink); font-size:19px; }
.rank { font-size:64px; color:var(--ink); }
.ranklabel, .progress, .footer { color:var(--muted); }
.track { position:relative; height:18px; margin:24px 0 9px; overflow:visible; border:1px solid var(--border); border-radius:6px; background:var(--page); box-shadow:inset 0 1px 2px var(--shadow); }
.bar { height:100%; border-radius:5px; background:var(--accent); box-shadow:none; transition:width .45s ease-out; }
.track.is-max .bar { width:100% !important; }
.max-label { position:absolute; inset:0; display:grid; place-items:center; color:#fff; font-size:11px; font-weight:800; letter-spacing:.12em; text-shadow:0 1px 2px rgba(0,0,0,.28); pointer-events:none; }
.bar-value { position:absolute; z-index:1; top:-43px; left:clamp(25px,var(--progress),calc(100% - 25px)); transform:translateX(-50%) translateY(3px); display:flex; flex-direction:column; align-items:center; gap:3px; padding:4px 7px; border:1px solid var(--border); border-radius:5px; background:var(--surface); color:var(--ink); font-size:11px; font-weight:750; font-variant-numeric:tabular-nums; line-height:1; pointer-events:none; white-space:nowrap; opacity:0; transition:opacity .16s ease,transform .16s ease; }
.track:hover .bar-value { opacity:1; transform:translateX(-50%) translateY(0); }
.bar-xp { color:var(--muted); font-size:10px; font-weight:650; }
.bar-value::after { content:""; position:absolute; left:50%; bottom:-4px; width:6px; height:6px; border-right:1px solid var(--border); border-bottom:1px solid var(--border); background:var(--surface); transform:translateX(-50%) rotate(45deg); }
.progress strong { color:var(--ink); }
.theme-toggle { position:absolute; right:18px; top:12px; width:34px; height:34px; border:1px solid var(--border); border-radius:8px; background:var(--surface); color:var(--ink); cursor:pointer; font-size:16px; }
.locale-toggle { position:absolute; right:60px; top:12px; min-width:42px; height:34px; padding:0 8px; border:1px solid var(--border); border-radius:8px; background:var(--surface); color:var(--ink); cursor:pointer; font-size:11px; font-weight:750; }
.projection { margin-top:24px; padding:18px; border:1px solid var(--border); border-radius:10px; background:var(--surface-soft); }
.section-label { color:var(--muted); font-size:11px; font-weight:650; letter-spacing:.08em; text-transform:uppercase; }
.metric { display:flex; justify-content:space-between; gap:16px; margin-top:11px; color:var(--muted); font-size:14px; }
.metric strong { color:var(--ink); font-weight:650; text-align:right; }
.xp-scale { margin-top:18px; }
.xp-scale .track { margin:0; }
.xp-labels { display:flex; align-items:center; justify-content:space-between; padding-top:8px; color:var(--muted); font-size:13px; font-weight:600; line-height:1; font-variant-numeric:tabular-nums; }
.timeline { margin-top:24px; padding-top:18px; border-top:1px solid var(--border); }
.timeline-switch { display:inline-flex; gap:3px; padding:3px; border:1px solid var(--border); border-radius:7px; background:var(--surface); }
.timeline-switch button { min-width:54px; padding:5px 8px; border:0; border-radius:5px; background:transparent; color:var(--muted); font:inherit; font-size:11px; font-weight:700; cursor:pointer; }
.timeline-switch button.active { background:var(--accent); color:var(--accent-ink); }
.timeline-head { display:flex; align-items:baseline; justify-content:space-between; gap:12px; }
.timeline-title { color:var(--muted); font-size:11px; font-weight:650; letter-spacing:.08em; text-transform:uppercase; }
.timeline-total { color:var(--ink); font-size:14px; font-weight:700; font-variant-numeric:tabular-nums; }
.timeline-plot { position:relative; margin-top:10px; }
.timeline-chart { display:block; width:100%; height:124px; overflow:visible; cursor:crosshair; }
.rank-timeline-chart { overflow:hidden; }
.timeline-grid { stroke:var(--border); stroke-width:1; stroke-dasharray:3 4; }
.timeline-fill { fill:var(--accent); fill-opacity:.14; }
.timeline-line { fill:none; stroke:var(--accent); stroke-width:2.5; stroke-linecap:round; stroke-linejoin:round; }
.timeline-compare-linear { fill:none; stroke:#e4b36a; stroke-width:2; stroke-dasharray:5 4; stroke-linecap:round; stroke-linejoin:round; }
.timeline-compare-game { fill:none; stroke:var(--accent); stroke-width:2.5; stroke-linecap:round; stroke-linejoin:round; }
.timeline-legend { display:flex; gap:12px; margin-top:8px; color:var(--muted); font-size:10px; font-weight:650; }
.timeline-legend span { display:inline-flex; align-items:center; gap:5px; }
.timeline-legend i { width:14px; height:2px; background:var(--accent); display:inline-block; }
.timeline-legend i.linear { background:#e4b36a; }
.timeline-sample-dot { fill:var(--accent); fill-opacity:.75; opacity:0; }
.timeline-sample-path { fill:none; stroke:var(--accent); stroke-width:1.5; stroke-opacity:.5; stroke-linecap:round; stroke-linejoin:round; }
.timeline-cumulative-path { fill:none; stroke:var(--accent); stroke-width:2.5; stroke-linecap:round; stroke-linejoin:round; }
.timeline-projection-path { fill:none; stroke:var(--accent); stroke-width:2; stroke-opacity:.65; stroke-dasharray:5 4; stroke-linecap:round; stroke-linejoin:round; }
.timeline-rank-break { stroke:var(--ink); stroke-width:1; stroke-opacity:.32; stroke-dasharray:3 3; }
.timeline-rank-label { fill:var(--muted); font-size:9px; font-weight:700; text-anchor:middle; }
.timeline-rank-threshold { stroke:var(--border); stroke-width:1; stroke-dasharray:3 3; }
.timeline-rank-threshold-label { fill:var(--muted); font-size:9px; font-weight:700; text-anchor:end; }
.timeline-current-dot { fill:var(--accent); stroke:var(--surface); stroke-width:2; }
.timeline-forecast-dot { fill:var(--surface); stroke:var(--accent); stroke-width:2; opacity:0; }
.timeline-html-dot { position:absolute; z-index:1; width:8px; height:8px; border-radius:50%; transform:translate(-50%,-50%); pointer-events:none; }
.timeline-sample-html-dot { background:var(--accent); opacity:0; }
.timeline-current-html-dot { background:var(--accent); border:2px solid var(--surface); }
.timeline-forecast-html-dot { border:2px solid var(--accent); background:var(--surface); opacity:0; }
.timeline-efficiency-break { stroke:#e4b36a; stroke-width:1.25; stroke-dasharray:4 3; }
.timeline-efficiency-label { fill:#e4b36a; font-size:9px; font-weight:700; text-anchor:middle; }
.timeline-guide { stroke:var(--ink); stroke-width:1; stroke-opacity:.45; stroke-dasharray:3 3; }
.timeline-tooltip { position:absolute; z-index:2; display:flex; flex-direction:column; align-items:center; gap:2px; padding:5px 7px; border:1px solid var(--border); border-radius:5px; background:var(--surface); color:var(--ink); font-size:11px; font-weight:700; font-variant-numeric:tabular-nums; white-space:nowrap; pointer-events:none; opacity:0; transform:translate(-50%,calc(-100% - 7px)); transition:opacity .12s ease; }
.timeline-tooltip small { color:var(--muted); font-size:10px; font-weight:650; }
.timeline-tooltip.visible { opacity:1; }
.timeline-labels { position:relative; display:flex; justify-content:space-between; margin-top:1px; color:var(--muted); font-size:11px; font-variant-numeric:tabular-nums; }
.timeline-hover-time { position:absolute; left:50%; color:var(--ink); font-weight:700; opacity:0; transform:translateX(-50%); transition:opacity .12s ease; }
.timeline-hover-time.visible { opacity:1; }
.timeline-axis-label { position:absolute; z-index:1; bottom:5px; color:var(--muted); font-size:11px; font-weight:700; white-space:nowrap; pointer-events:none; }
.timeline-axis-label.decline { top:6px; bottom:auto; color:#e4b36a; }
</style></head><body><main><section class="card"><div class="top"><div class="status"><span class="dot" id="dot"></span><span id="status">Connecting to game…</span></div></div><div class="body" id="content"><div class="hint">Checking active hero…</div></div></section></main>
<script>
const content=document.querySelector('#content'), status=document.querySelector('#status'), dot=document.querySelector('#dot');
let locale='en', lastData=null;
let timelineMetric=['xp','gold','compare','ranks'].includes(localStorage.getItem('spell-brigade-timeline-metric')) ? localStorage.getItem('spell-brigade-timeline-metric') : 'xp';
let rankZoom=Math.max(1,Math.min(4,Number(localStorage.getItem('spell-brigade-rank-axis-scale')) || 1));
const I18N={
  ru:{runActive:'Забег активен',lastConfirmed:'Временная ошибка чтения · последние подтверждённые данные',menuResult:'В меню · результат последнего забега',difficulty:'Сложность',runXp:'Опыт этого забега',runGold:'Золото этого забега',runTime:'Время забега',covenantBonus:'Преданность',finalRank:'Ранг',rank:'Ранг',xp:'XP',xpRate:'Скорость XP',gold:'Золото',xpCompare:'Накопленный XP',xpEfficiency:'Эффективность XP',xpPerSecond:'XP/с',goldPerSecond:'зол./с',goldUnit:'золота',waiting:'Ждём активный забег…',gameUnavailable:'Игра не запущена или недоступна',formulaUnavailable:'Не удалось прочитать живую формулу опыта',connectionError:'Нет соединения с локальной панелью',unknownDifficulty:'Не определена',lightTheme:'Светлая тема',darkTheme:'Тёмная тема'},
  en:{runActive:'Run active',lastConfirmed:'Temporary read issue · showing last confirmed data',menuResult:'In menu · last run result',difficulty:'Difficulty',runXp:'XP this run',runGold:'Gold this run',runTime:'Run time',covenantBonus:'Devotion',finalRank:'Rank',rank:'Rank',xp:'XP',xpRate:'XP rate',gold:'Gold',xpCompare:'Cumulative XP',xpEfficiency:'XP efficiency',xpPerSecond:'XP/s',goldPerSecond:'gold/s',goldUnit:'gold',waiting:'Waiting for an active run…',gameUnavailable:'Game is not running or is unavailable',formulaUnavailable:'Could not read the live XP formula',connectionError:'No connection to the local dashboard',unknownDifficulty:'Unknown',lightTheme:'Light theme',darkTheme:'Dark theme'}
};
const HERO_RU={'Reginald':'Регинальд','Moon Mage':'Лунный маг','Sun Mage':'Солнечный маг','Kavin':'Кавин','Ludwig':'Людвиг','Campanelli':'Кампанелли','Hatty':'Хатти','Wizard King':'Король магов','Star Mage':'Звёздный маг','Aldric':'Алдрик','Maggie':'Мэгги','Bryony':'Брайони','Pipwick':'Пипвик','Balthazar':'Бальтазар','Knelly':'Кнелли'};
const DIFFICULTY_RU={'Normal':'Обычная','Hard':'Сложная','Hardcore':'Хардкор','Unknown':'Не определена'};
function t(key){ return I18N[locale][key]; }
function rankTimelineLabel(){ return locale==='ru' ? '\u0420\u0430\u043d\u0433\u0438' : 'Ranks'; }
function xpDeclineLabel(){ return locale==='ru' ? '\u0421\u043d\u0438\u0436\u0435\u043d\u0438\u0435 XP' : 'XP decline'; }
function heroName(name){ return locale==='ru' ? (HERO_RU[name] || name) : name; }
function difficultyName(name){ return locale==='ru' ? (DIFFICULTY_RU[name] || name) : name; }
function formatRunTime(minutes){
  const seconds=Math.round(minutes*60);
  if(seconds>=3600) return String(Math.floor(seconds/3600))+':'+String(Math.floor(seconds/60)%60).padStart(2,'0');
  return String(Math.floor(seconds/60)).padStart(2,'0')+':'+String(seconds%60).padStart(2,'0');
}
function sampleTimeline(data, minute){
  let previous=data[0];
  for(let i=1;i<data.length;i++){
    const current=data[i];
    if(current.minute===minute) return current;
    if(current.minute>minute){
      const ratio=(minute-previous.minute)/Math.max(.01,current.minute-previous.minute);
      return {xp:previous.xp+(current.xp-previous.xp)*ratio,rank:previous.rank};
    }
    previous=current;
  }
  return previous;
}
function timelineConfig(){
  if(timelineMetric==='gold') return {key:'gold', rateUnit:t('goldPerSecond'), totalUnit:t('goldUnit')};
  if(timelineMetric==='compare') return {compare:true};
  return {key:'xp', rateUnit:t('xpPerSecond'), totalUnit:'XP'};
}
function timelineData(points){
  const config=timelineConfig(), samples=points && points.length ? points : [{minute:0,xp:0,gold:0,rank:0}];
  let data=samples.filter(p=>p.minute>0 && Number.isFinite(p[config.key])).map(p=>({...p,value:p[config.key],rate:p[config.key]/(p.minute*60)}));
  if(!data.length) data=[{...samples[0],value:0,rate:0}];
  const first=data[0], last=data[data.length-1], spanMinutes=Math.max(.01,last.minute-first.minute), maxRate=Math.max(1,...data.map(p=>p.rate));
  return {config,data,first,spanMinutes,maxRate};
}
function comparisonData(points){
  const samples=(points && points.length ? points : [{minute:0,xp:0,xp_linear:0}])
    .filter(p=>Number.isFinite(p.xp) && Number.isFinite(p.xp_linear));
  const data=samples.length ? samples : [{minute:0,xp:0,xp_linear:0}];
  const first=data[0], last=data[data.length-1], spanMinutes=Math.max(.01,last.minute-first.minute);
  const maxValue=Math.max(1,...data.flatMap(p=>[p.xp,p.xp_linear]));
  return {data,first,spanMinutes,maxValue};
}
function rankTimelineData(points, milestones){
  const samples=(points && points.length ? points : [{minute:0,xp:0,rank:0}])
    .filter(p=>Number.isFinite(p.minute) && Number.isFinite(p.xp));
  const data=samples.length ? samples : [{minute:0,xp:0,rank:0}];
  const thresholds=(milestones || []).filter(m=>Number.isFinite(m.rank) && Number.isFinite(m.xp) && Number.isFinite(m.seconds) && m.rank<=10)
    .map(m=>({...m,minute:m.seconds/60}));
  const first=data[0], last=data[data.length-1];
  const endMinute=Math.max(last.minute,...thresholds.map(mark=>mark.minute));
  const spanMinutes=Math.max(.01,endMinute-first.minute);
  const maxValue=Math.max(1,...data.map(p=>p.xp),...thresholds.map(m=>m.xp));
  return {data,thresholds,first,spanMinutes,maxValue};
}
function rankAxisPosition(minute, thresholds, first, endMinute){
  if(thresholds.length<2) return Math.max(0,Math.min(1,(minute-first.minute)/Math.max(.01,endMinute-first.minute)));
  for(let index=1;index<thresholds.length;index++){
    const previous=thresholds[index-1], next=thresholds[index];
    if(minute<=next.minute){
      const ratio=(minute-previous.minute)/Math.max(.01,next.minute-previous.minute);
      return Math.max(0,Math.min(1,(index-1+ratio)/(thresholds.length-1)));
    }
  }
  return 1;
}
function rankAxisMinute(position, thresholds, first, endMinute){
  if(thresholds.length<2) return first.minute+position*(endMinute-first.minute);
  const scaled=Math.max(0,Math.min(1,position))*(thresholds.length-1);
  const index=Math.min(thresholds.length-2,Math.floor(scaled));
  const ratio=scaled-index, previous=thresholds[index], next=thresholds[index+1];
  return previous.minute+ratio*(next.minute-previous.minute);
}
function projectedXpAtMinute(minute, curve){
  if(!curve || !Number.isFinite(curve.multiplier) || !Number.isFinite(curve.display_xp_per_minute)) return null;
  const raw=Math.max(0,minute)*curve.multiplier;
  const reduction=raw>36 ? 0.1+0.9/(1+0.5*((raw-36)/36)) : 1;
  return raw*reduction*curve.display_xp_per_minute;
}
function projectedXpEfficiency(minute, curve){
  if(!curve || !Number.isFinite(curve.multiplier)) return null;
  const raw=Math.max(0,minute)*curve.multiplier;
  return (raw>36 ? 0.1+0.9/(1+0.5*((raw-36)/36)) : 1)*100;
}
function projectedRankSample(thresholds, minute, curve){
  if(!thresholds.length) return {minute,xp:0,rank:1};
  const exactXp=projectedXpAtMinute(minute,curve);
  let previous=thresholds[0];
  for(let index=1;index<thresholds.length;index++){
    const next=thresholds[index];
    if(minute<=next.minute){
      const ratio=(minute-previous.minute)/Math.max(.01,next.minute-previous.minute);
      const fallbackXp=previous.xp+(next.xp-previous.xp)*Math.max(0,Math.min(1,ratio));
      return {minute,xp:Math.round(exactXp == null ? fallbackXp : exactXp),rank:previous.rank,nextRank:next.rank};
    }
    previous=next;
  }
  return {minute,xp:previous.xp,rank:previous.rank};
}
function timelineSwitch(){
  return `<div class="timeline-switch"><button type="button" data-metric="xp" class="${timelineMetric==='xp'?'active':''}">${t('xpRate')}</button><button type="button" data-metric="gold" class="${timelineMetric==='gold'?'active':''}">${t('gold')}</button><button type="button" data-metric="compare" class="${timelineMetric==='compare'?'active':''}">${t('xpCompare')}</button><button type="button" data-metric="ranks" class="${timelineMetric==='ranks'?'active':''}">${rankTimelineLabel()}</button></div>`;
}
function timelineHtml(points, milestones=[], curve=null){
  if(timelineMetric==='ranks'){
    const {data,thresholds,first,spanMinutes,maxValue}=rankTimelineData(points,milestones), width=480, top=6, bottom=70, left=0, usable=480;
    const endMinute=first.minute+spanMinutes, rawPositionFor=minute=>(minute-first.minute)/spanMinutes, positionFor=minute=>rawPositionFor(minute)*rankZoom, verticalMax=maxValue/rankZoom;
    const coords=data.map(p=>({x:left+positionFor(p.minute)*usable,y:bottom-(p.xp/verticalMax)*(bottom-top)}));
    const path=coords.map((p,i)=>`${i?'L':'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const projectionSteps=120;
    const projectedCoords=Array.from({length:projectionSteps+1},(_,index)=>{
      const minute=first.minute+(spanMinutes*index/projectionSteps);
      const fallback=projectedRankSample(thresholds,minute,null).xp;
      const xp=projectedXpAtMinute(minute,curve) ?? fallback;
      // Do not clamp the curve to the top: with zoom it would become a false plateau.
      // The SVG viewport clips the part that is genuinely outside the visible scale.
      return {x:left+positionFor(minute)*usable,y:bottom-(xp/verticalMax)*(bottom-top)};
    });
    const projectedPath=projectedCoords.map((p,i)=>`${i?'L':'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const dots=coords.map((p,index)=>`<i class="timeline-html-dot timeline-sample-html-dot" data-index="${index}" style="left:${(p.x/width*100).toFixed(2)}%;top:${(p.y/90*100).toFixed(2)}%"></i>`).join('');
    const current=coords[coords.length-1], currentDot=`<i class="timeline-html-dot timeline-current-html-dot" style="left:${(current.x/width*100).toFixed(2)}%;top:${(current.y/90*100).toFixed(2)}%"></i>`;
    const rankMarks=thresholds.filter(mark=>mark.xp>0).map(mark=>({mark,percent:(left+positionFor(mark.minute)*usable)/width*100}));
    const labelTransform=()=> 'translateX(-50%)';
    const rankBreaks=rankMarks.map(({percent})=>{ const x=percent/100*width; return `<line class="timeline-rank-break" x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${top}" y2="${bottom}"></line>`; }).join('');
    const rankLabels=rankMarks.filter(({percent})=>percent>-6 && percent<106).map(({mark,percent})=>{ const full=`${t('rank')} ${mark.rank}`; return `<span class="timeline-axis-label rank-axis-label" data-full="${full}" data-short="${mark.rank}" style="left:${percent.toFixed(2)}%;transform:${labelTransform(percent)}">${full}</span>`; }).join('');
    const declineMinute=curve && Number.isFinite(curve.multiplier) ? 36/curve.multiplier : null;
    const declineData=Number.isFinite(declineMinute) && declineMinute>first.minute && declineMinute<endMinute ? {percent:(left+positionFor(declineMinute)*usable)/width*100} : null;
    const declineBreak=declineData ? (()=>{ const x=declineData.percent/100*width; return `<line class="timeline-efficiency-break" x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${top}" y2="${bottom}"></line>`; })() : '';
    const declineLabel=declineData ? `<span class="timeline-axis-label decline" style="left:${declineData.percent.toFixed(2)}%;transform:${labelTransform(declineData.percent)}">${xpDeclineLabel()}</span>` : '';
    return `<section class="timeline" data-metric="ranks">${timelineSwitch()}<div class="timeline-plot"><svg class="timeline-chart rank-timeline-chart" viewBox="0 0 ${width} 90" preserveAspectRatio="none"><path class="timeline-grid" d="M0 ${bottom}H${width} M0 ${Math.round((top+bottom)/2)}H${width}"></path>${rankBreaks}${declineBreak}<path class="timeline-projection-path" d="${projectedPath}"></path><path class="timeline-cumulative-path" d="${path}"></path><line class="timeline-guide" x1="0" x2="0" y1="${top}" y2="${bottom}" hidden></line></svg><div class="timeline-tooltip"></div>${dots}${currentDot}<i class="timeline-html-dot timeline-forecast-html-dot"></i>${rankLabels}${declineLabel}</div><div class="timeline-labels"><span class="timeline-hover-time"></span></div></section>`;
  }
  if(timelineMetric==='compare'){
    const {data,first,spanMinutes,maxValue}=comparisonData(points), width=480, top=6, bottom=70, usable=width-4;
    const coords=data.map(p=>({x:2+((p.minute-first.minute)/spanMinutes)*usable,y:bottom-(p.xp/maxValue)*(bottom-top)}));
    const path=coords.map((p,i)=>`${i?'L':'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const dots=coords.map((p,index)=>`<circle class="timeline-sample-dot" data-index="${index}" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="2.5"></circle>`).join('');
    const rankBreaks=data.slice(1).map((point,index)=>({point,index:index+1})).filter(({point,index})=>point.rank!==data[index-1].rank).map(({point,index})=>{ const x=coords[index].x.toFixed(1); return `<line class="timeline-rank-break" x1="${x}" x2="${x}" y1="6" y2="70"></line><text class="timeline-rank-label" x="${x}" y="15">${t('rank')} ${point.rank}</text>`; }).join('');
    return `<section class="timeline" data-metric="compare">${timelineSwitch()}<div class="timeline-plot"><svg class="timeline-chart" viewBox="0 0 ${width} 78" preserveAspectRatio="none"><path class="timeline-grid" d="M0 70H${width} M0 38H${width} M0 6H${width}"></path><path class="timeline-cumulative-path" d="${path}"></path>${rankBreaks}${dots}<line class="timeline-guide" x1="0" x2="0" y1="6" y2="70" hidden></line></svg><div class="timeline-tooltip"></div></div><div class="timeline-labels"><span class="timeline-hover-time"></span></div></section>`;
  }
  const {data,first,spanMinutes,maxRate}=timelineData(points);
  const width=480, top=6, bottom=70, usable=width-4;
  const coords=data.map(p=>({x:2+((p.minute-first.minute)/spanMinutes)*usable,y:bottom-(p.rate/maxRate)*(bottom-top)}));
  const path=coords.map((p,i)=>`${i?'L':'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
  const dots=coords.map((p,index)=>`<circle class="timeline-sample-dot" data-index="${index}" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="2.5"></circle>`).join('');
  const rankBreaks=data.slice(1).map((point,index)=>({point,index:index+1})).filter(({point,index})=>point.rank!==data[index-1].rank).map(({point,index})=>{ const x=coords[index].x.toFixed(1); return `<line class="timeline-rank-break" x1="${x}" x2="${x}" y1="6" y2="70"></line><text class="timeline-rank-label" x="${x}" y="15">${t('rank')} ${point.rank}</text>`; }).join('');
  return `<section class="timeline" data-metric="${timelineMetric}">${timelineSwitch()}<div class="timeline-plot"><svg class="timeline-chart" viewBox="0 0 ${width} 78" preserveAspectRatio="none"><path class="timeline-grid" d="M0 70H${width} M0 38H${width} M0 6H${width}"></path><path class="timeline-sample-path" d="${path}"></path>${rankBreaks}${dots}<line class="timeline-guide" x1="0" x2="0" y1="6" y2="70" hidden></line></svg><div class="timeline-tooltip"></div></div><div class="timeline-labels"><span class="timeline-hover-time"></span></div></section>`;
}
function bindTimeline(section, points, milestones=[], curve=null){
  if(!section) return;
  if(timelineMetric==='ranks'){
    const {data,thresholds,first,spanMinutes,maxValue}=rankTimelineData(points,milestones), chart=section.querySelector('.timeline-chart'), guide=section.querySelector('.timeline-guide'), tooltip=section.querySelector('.timeline-tooltip'), hoverTime=section.querySelector('.timeline-hover-time'), dots=[...section.querySelectorAll('.timeline-sample-html-dot')], forecastDot=section.querySelector('.timeline-forecast-html-dot');
    const endMinute=first.minute+spanMinutes, rawPositionFor=minute=>(minute-first.minute)/spanMinutes, positionFor=minute=>rawPositionFor(minute)*rankZoom, verticalMax=maxValue/rankZoom, left=0, usable=480;
    let visibleDot=null;
    function adaptRankAxisLabels(){
      const labels=[...section.querySelectorAll('.rank-axis-label')];
      labels.forEach(label=>label.textContent=label.dataset.full);
      for(let index=1;index<labels.length;index++){
        const previous=labels[index-1], current=labels[index];
        if(previous.getBoundingClientRect().right+4>current.getBoundingClientRect().left){
          previous.textContent=previous.dataset.short;
          current.textContent=current.dataset.short;
        }
      }
    }
    adaptRankAxisLabels();
    function show(event){
      const rect=chart.getBoundingClientRect(), fraction=Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width));
      const lastReal=data[data.length-1], currentFraction=positionFor(lastReal.minute);
      const isNearCurrent=Math.abs(fraction-currentFraction)<=18/Math.max(1,rect.width);
      const targetMinute=isNearCurrent ? lastReal.minute : first.minute+Math.min(1,fraction/rankZoom)*spanMinutes;
      const isForecast=targetMinute>lastReal.minute && thresholds.length>1;
      const sample=isForecast ? projectedRankSample(thresholds,targetMinute,curve) : data.reduce((closest,point)=>Math.abs(point.minute-targetMinute)<Math.abs(closest.minute-targetMinute) ? point : closest,data[0]);
      const index=data.indexOf(sample);
      // At higher zoom a forecast may be above the visible Y range.
      // Keep its marker and tooltip on the chart edge, like the clamped dashed path.
      const position=positionFor(sample.minute), x=left+position*usable, y=70-(Math.min(verticalMax,sample.xp)/verticalMax)*64;
      guide.setAttribute('x1',x); guide.setAttribute('x2',x); guide.hidden=false;
      if(visibleDot) visibleDot.style.opacity='0'; visibleDot=isForecast ? null : dots[index]; if(visibleDot) visibleDot.style.opacity='1';
      forecastDot.style.opacity=isForecast ? '1' : '0';
      if(isForecast){ forecastDot.style.left=`${(x/480*100).toFixed(2)}%`; forecastDot.style.top=`${(y/90*100).toFixed(2)}%`; }
      tooltip.style.left=`${Math.max(8,Math.min(92,x/480*100))}%`; tooltip.style.top=`${(y/90*100).toFixed(1)}%`;
      const xpPerSecond=sample.minute>0 ? sample.xp/(sample.minute*60) : 0;
      const efficiency=isForecast ? projectedXpEfficiency(sample.minute,curve) : (Number.isFinite(sample.xp_degradation_percent) ? 100-sample.xp_degradation_percent : projectedXpEfficiency(sample.minute,curve));
      const efficiencyLine=Number.isFinite(efficiency) ? `<small>${t('xpEfficiency')}: ${efficiency.toFixed(2)}%</small>` : '';
      tooltip.innerHTML=`<span>${isForecast ? '≈' : '+'}${sample.xp} XP</span><small>${xpPerSecond.toFixed(2)} ${t('xpPerSecond')}</small>${efficiencyLine}`;
      tooltip.classList.add('visible');
      hoverTime.style.left=`${Math.max(8,Math.min(92,x/480*100))}%`; hoverTime.textContent=formatRunTime(sample.minute); hoverTime.classList.add('visible');
    }
    function hide(){ guide.hidden=true; if(visibleDot) visibleDot.style.opacity='0'; visibleDot=null; forecastDot.style.opacity='0'; tooltip.classList.remove('visible'); hoverTime.classList.remove('visible'); }
    function zoom(event){
      event.preventDefault();
      const rect=chart.getBoundingClientRect(), pointer=Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width));
      const nextZoom=Math.max(1,Math.min(4,rankZoom*(event.deltaY<0 ? 1.25 : 1/1.25)));
      rankZoom=nextZoom;
      localStorage.setItem('spell-brigade-rank-axis-scale',rankZoom);
      const parent=section.parentElement;
      section.outerHTML=timelineHtml(points,milestones,curve);
      bindTimeline(parent.querySelector('.timeline'),points,milestones,curve);
    }
    chart.addEventListener('pointermove',show); chart.addEventListener('pointerleave',hide);
    chart.addEventListener('wheel',zoom,{passive:false});
  } else if(timelineMetric==='compare'){
    const {data,first,spanMinutes,maxValue}=comparisonData(points), chart=section.querySelector('.timeline-chart'), guide=section.querySelector('.timeline-guide'), tooltip=section.querySelector('.timeline-tooltip'), hoverTime=section.querySelector('.timeline-hover-time'), dots=[...section.querySelectorAll('.timeline-sample-dot')];
    let visibleDot=null;
    function show(event){
      const rect=chart.getBoundingClientRect(), fraction=Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width)), targetMinute=first.minute+fraction*spanMinutes;
      const sample=data.reduce((closest,point)=>Math.abs(point.minute-targetMinute)<Math.abs(closest.minute-targetMinute)?point:closest,data[0]), index=data.indexOf(sample), x=2+((sample.minute-first.minute)/spanMinutes)*476;
      guide.setAttribute('x1',x); guide.setAttribute('x2',x); guide.hidden=false;
      if(visibleDot) visibleDot.style.opacity='0'; visibleDot=dots[index]; if(visibleDot) visibleDot.style.opacity='1';
      const y=70-(sample.xp/maxValue)*64;
      tooltip.style.left=`${Math.max(8,Math.min(92,((sample.minute-first.minute)/spanMinutes)*100))}%`; tooltip.style.top=`${(y/78*100).toFixed(1)}%`;
      tooltip.innerHTML=`<span>${sample.xp} XP</span>`; tooltip.classList.add('visible');
      hoverTime.style.left=`${Math.max(8,Math.min(92,((sample.minute-first.minute)/spanMinutes)*100))}%`; hoverTime.textContent=formatRunTime(sample.minute); hoverTime.classList.add('visible');
    }
    function hide(){ guide.hidden=true; if(visibleDot) visibleDot.style.opacity='0'; visibleDot=null; tooltip.classList.remove('visible'); hoverTime.classList.remove('visible'); }
    chart.addEventListener('pointermove',show); chart.addEventListener('pointerleave',hide);
  } else {
  const {config,data,first,spanMinutes,maxRate}=timelineData(points);
  const chart=section.querySelector('.timeline-chart'), guide=section.querySelector('.timeline-guide'), tooltip=section.querySelector('.timeline-tooltip'), hoverTime=section.querySelector('.timeline-hover-time'), dots=[...section.querySelectorAll('.timeline-sample-dot')];
  let visibleDot=null;
  function show(event){
    const rect=chart.getBoundingClientRect(), fraction=Math.max(0,Math.min(1,(event.clientX-rect.left)/rect.width));
    const targetMinute=first.minute+fraction*spanMinutes;
    const sample=data.reduce((closest,point)=>Math.abs(point.minute-targetMinute)<Math.abs(closest.minute-targetMinute) ? point : closest,data[0]);
    const x=2+((sample.minute-first.minute)/spanMinutes)*476, y=70-(sample.rate/maxRate)*64;
    guide.setAttribute('x1',x); guide.setAttribute('x2',x); guide.hidden=false;
    if(visibleDot) visibleDot.style.opacity='0';
    visibleDot=dots[data.indexOf(sample)];
    if(visibleDot) visibleDot.style.opacity='1';
    tooltip.style.left=`${Math.max(8,Math.min(92,((sample.minute-first.minute)/spanMinutes)*100))}%`;
    tooltip.style.top=`${(y/78*100).toFixed(1)}%`;
    const ratePrecision=timelineMetric==='gold' ? 1 : 2;
    const efficiency=timelineMetric==='xp' && Number.isFinite(sample.xp_degradation_percent) ? `<small>${t('xpEfficiency')}: ${(100-sample.xp_degradation_percent).toFixed(2)}%</small>` : '';
    tooltip.innerHTML=`<span>${sample.rate.toFixed(ratePrecision)} ${config.rateUnit}</span><small>(${sample.value} ${config.totalUnit})</small>${efficiency}`;
    tooltip.classList.add('visible');
    hoverTime.style.left=`${Math.max(8,Math.min(92,((sample.minute-first.minute)/spanMinutes)*100))}%`;
    hoverTime.textContent=formatRunTime(sample.minute);
    hoverTime.classList.add('visible');
  }
  function hide(){ guide.hidden=true; if(visibleDot) visibleDot.style.opacity='0'; visibleDot=null; tooltip.classList.remove('visible'); hoverTime.classList.remove('visible'); }
  chart.addEventListener('pointermove',show); chart.addEventListener('pointerleave',hide);
  }
  section.querySelectorAll('.timeline-switch button').forEach(button=>button.addEventListener('click',()=>{
    const next=button.dataset.metric;
    if(next===timelineMetric) return;
    timelineMetric=next; localStorage.setItem('spell-brigade-timeline-metric',next);
    const parent=section.parentElement;
    section.outerHTML=timelineHtml(points,milestones,curve);
    bindTimeline(parent.querySelector('.timeline'),points,milestones,curve);
  }));
}
const STATUS_MESSAGE_KEYS={
  'Could not open the game for reading':'gameUnavailable',
  'Game is not running or is unavailable':'gameUnavailable',
  'Could not read the live XP formula':'formulaUnavailable',
  'Waiting for an active run…':'waiting'
};
function waiting(message){ const text=t(STATUS_MESSAGE_KEYS[message] || 'waiting'); dot.classList.remove('live'); status.textContent=text; content.innerHTML=`<div class="hint">${text}</div>`; }
function render(d){
  const menuMode=d.mode==='menu';
  dot.classList.toggle('live',!menuMode);
  status.textContent=menuMode ? t('menuResult') : (d.stale ? t('lastConfirmed') : t('runActive'));
  const saved=d.progress.toFixed(1);
  let html=`<div class="hero">${heroName(d.hero)}</div>`;
  if(d.projection){
    const x=d.projection, time=formatRunTime(x.run_minutes), isMax=Boolean(x.is_max_rank), xpPercent=isMax ? 100 : Math.min(100,100*x.current_rank_xp/x.current_rank_requirement);
    const projection=content.querySelector('.projection');
    if(projection && content.dataset.hero===d.hero && content.dataset.locale===locale && projection.dataset.max===String(isMax)){
      projection.querySelector('.bar').style.width=`${xpPercent}%`;
      if(!isMax){
        const tooltip=projection.querySelector('.bar-value');
        tooltip.style.setProperty('--progress',`${xpPercent}%`);
        tooltip.children[0].textContent=`${xpPercent.toFixed(1)}%`;
        tooltip.children[1].textContent=`${x.current_rank_xp} XP`;
        projection.querySelectorAll('.xp-labels span')[1].textContent=`${x.current_rank_requirement} XP`;
      }
      const values=projection.querySelectorAll('.metric strong');
      values[0].textContent=difficultyName(d.difficulty);
      values[1].textContent=`+${x.earned_xp} XP`;
      values[2].textContent=d.gold_earned == null ? '—' : `+${d.gold_earned}`;
      values[3].textContent=time;
      values[4].textContent=`+${((x.xp_multiplier-1)*100).toFixed(0)}% (×${x.xp_multiplier.toFixed(2)})`;
      values[5].textContent=x.rank;
      const timeline=projection.querySelector('.timeline');
      if(!timeline.matches(':hover')){
        timeline.outerHTML=timelineHtml(d.timeline,x.rank_milestones || [],x.xp_curve || null);
        bindTimeline(projection.querySelector('.timeline'),d.timeline,x.rank_milestones || [],x.xp_curve || null);
      }
      return;
    }
    content.dataset.hero=d.hero;
    content.dataset.locale=locale;
    html+=`<section class="projection" data-max="${isMax}"><div class="xp-scale"><div class="track ${isMax ? 'is-max' : ''}"><div class="bar" style="width:${xpPercent}%"></div>${isMax ? '<span class="max-label">MAX</span>' : `<span class="bar-value" style="--progress:${xpPercent}%"><span>${xpPercent.toFixed(1)}%</span><span class="bar-xp">${x.current_rank_xp} XP</span></span>`}</div>${isMax ? '' : `<div class="xp-labels"><span>0 XP</span><span>${x.current_rank_requirement} XP</span></div>`}</div><div class="metric"><span>${t('difficulty')}</span><strong>${difficultyName(d.difficulty)}</strong></div><div class="metric"><span>${t('runXp')}</span><strong>+${x.earned_xp} XP</strong></div><div class="metric"><span>${t('runGold')}</span><strong>${d.gold_earned == null ? '—' : `+${d.gold_earned}`}</strong></div><div class="metric"><span>${t('runTime')}</span><strong>${time}</strong></div><div class="metric"><span>${t('covenantBonus')}</span><strong>+${((x.xp_multiplier-1)*100).toFixed(0)}% (×${x.xp_multiplier.toFixed(2)})</strong></div><div class="metric"><span>${t('finalRank')}</span><strong>${x.rank}</strong></div>${timelineHtml(d.timeline,x.rank_milestones || [],x.xp_curve || null)}</section>`;
  } else {
    html+=`<div class="hint">${locale==='en' ? 'The live XP formula could not be confirmed.' : 'Не удалось подтвердить живую формулу опыта.'}</div>`;
  }
  content.innerHTML=html;
  bindTimeline(content.querySelector('.timeline'),d.timeline,d.projection ? (d.projection.rank_milestones || []) : [],d.projection ? (d.projection.xp_curve || null) : null);
}
async function refresh(){
  try {
    const response=await fetch('/api/live',{cache:'no-store'});
    const data=await response.json();
    lastData=data;
    (data.active || data.mode==='menu') ? render(data) : waiting(data.message);
  } catch {
    waiting('connectionError');
  }
}
const themeKey='spell-brigade-theme';
const savedTheme=localStorage.getItem(themeKey);
const systemDark=window.matchMedia('(prefers-color-scheme: dark)').matches;
function applyTheme(theme){
  document.documentElement.dataset.theme=theme;
  themeButton.textContent=theme==='dark' ? '☀' : '☾';
  themeButton.title=theme==='dark' ? t('lightTheme') : t('darkTheme');
}
const themeButton=document.createElement('button');
themeButton.className='theme-toggle';
themeButton.type='button';
const localeButton=document.createElement('button');
localeButton.className='locale-toggle';
localeButton.type='button';
document.querySelector('.top').append(localeButton,themeButton);
applyTheme(savedTheme || (systemDark ? 'dark' : 'light'));
themeButton.addEventListener('click',()=>{
  const next=document.documentElement.dataset.theme==='dark' ? 'light' : 'dark';
  localStorage.setItem(themeKey,next); applyTheme(next);
});
function applyLocale(next){
  locale=next==='en' ? 'en' : 'ru';
  localeButton.textContent=locale==='ru' ? 'EN' : 'RU';
  localeButton.title=locale==='ru' ? 'Switch to English' : 'Переключить на русский';
  applyTheme(document.documentElement.dataset.theme || (systemDark ? 'dark' : 'light'));
  if(lastData){ (lastData.active || lastData.mode==='menu') ? render(lastData) : waiting(lastData.message); }
}
localeButton.addEventListener('click',async()=>{
  const next=locale==='ru' ? 'en' : 'ru';
  applyLocale(next);
  try { await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({locale:next})}); } catch {}
});
async function start(){
  try { const r=await fetch('/api/settings',{cache:'no-store'}); const settings=await r.json(); applyLocale(settings.locale); } catch { applyLocale('en'); }
  refresh(); setInterval(refresh,500);
}
start();
</script></body></html>"""


LAST_RUN = None
RUN_TIMELINE = []
LAST_RUN_SECONDS = None
RUN_BASELINE = None
RUN_FINALIZED = False
LAST_LIVE_SECONDS = None
# In the packaged application __file__ points into PyInstaller's temporary
# bundle. Keep user data next to the executable so a restart never loses it.
APP_DATA_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
TIMELINE_FILE = APP_DATA_DIR / "run_timeline.json"
CHECKPOINT_FILE = APP_DATA_DIR / "live_run_checkpoint.json"
SETTINGS_FILE = APP_DATA_DIR / "dashboard_settings.json"
DEFAULT_SETTINGS = {"locale": "en"}
CHECKPOINT_LOADED = False
LAST_CHECKPOINT_AT = 0.0
LATEST_SNAPSHOT = None
SNAPSHOT_LOCK = threading.Lock()
COLLECTOR_STOP = threading.Event()


def dashboard_settings():
    """Read the small persistent UI preference file, falling back to Russian."""
    try:
        settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if isinstance(settings, dict) and settings.get("locale") in ("ru", "en"):
            return {"locale": settings["locale"]}
    except (OSError, ValueError, TypeError):
        pass
    return DEFAULT_SETTINGS.copy()


def save_dashboard_settings(settings):
    locale = settings.get("locale") if isinstance(settings, dict) else None
    if locale not in ("ru", "en"):
        return False
    try:
        SETTINGS_FILE.write_text(
            json.dumps({"locale": locale}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def menu_snapshot():
    """Keep the final live calculation visible after returning to the menu."""
    if LAST_RUN is None:
        return None
    return {**LAST_RUN, "active": True, "mode": "menu"}


def restore_live_checkpoint():
    """Restore the last confirmed active run after a panel restart."""
    global CHECKPOINT_LOADED, LAST_RUN, RUN_BASELINE, LAST_LIVE_SECONDS
    if CHECKPOINT_LOADED:
        return
    CHECKPOINT_LOADED = True
    try:
        checkpoint = json.loads(CHECKPOINT_FILE.read_text(encoding="utf-8"))
        saved_run = checkpoint.get("last_run")
        if not isinstance(saved_run, dict) or saved_run.get("mode") not in ("run", "menu"):
            return
        load_timeline()
        LAST_RUN = {**saved_run, "timeline": public_timeline()}
        baseline = checkpoint.get("run_baseline")
        if isinstance(baseline, list) and len(baseline) == 4:
            RUN_BASELINE = tuple(baseline)
        last_seconds = checkpoint.get("last_live_seconds")
        if isinstance(last_seconds, (int, float)) and last_seconds >= 0:
            LAST_LIVE_SECONDS = float(last_seconds)
    except (OSError, ValueError, TypeError, KeyError):
        pass


def save_live_checkpoint(snapshot_data):
    """Persist a compact last-known-good snapshot; timeline has its own file."""
    global LAST_CHECKPOINT_AT
    now = time.monotonic()
    if now - LAST_CHECKPOINT_AT < 5:
        return
    LAST_CHECKPOINT_AT = now
    try:
        saved_run = {key: value for key, value in snapshot_data.items() if key != "timeline"}
        CHECKPOINT_FILE.write_text(
            json.dumps(
                {
                    "last_run": saved_run,
                    "run_baseline": list(RUN_BASELINE) if RUN_BASELINE else None,
                    "last_live_seconds": LAST_LIVE_SECONDS,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def last_confirmed_run():
    """Never label an active run as a menu merely because one read failed."""
    restore_live_checkpoint()
    if LAST_RUN and LAST_RUN.get("mode") == "run":
        return {**LAST_RUN, "active": True, "mode": "run", "stale": True}
    return None


def observe_run_state(hero_id, rank, progress, prestige, run_seconds):
    """Detect a finished run without mistaking an active long run for a menu.

    During a run the profile record can be written before the game returns to
    the menu.  A changed record alone is therefore not proof of completion:
    only freeze the last result when the live timer has also stopped.
    """
    global RUN_BASELINE, RUN_FINALIZED, LAST_LIVE_SECONDS
    record = (hero_id, rank, round(progress, 6), prestige)
    timer_reset = LAST_LIVE_SECONDS is not None and run_seconds + 1 < LAST_LIVE_SECONDS
    hero_changed = RUN_BASELINE is not None and RUN_BASELINE[0] != hero_id
    timer_advanced = LAST_LIVE_SECONDS is None or run_seconds > LAST_LIVE_SECONDS + 0.05
    if RUN_BASELINE is None or timer_reset or hero_changed:
        RUN_BASELINE = record
        RUN_FINALIZED = False
    elif RUN_FINALIZED:
        # The scene can survive a temporary reader failure.  If its timer is
        # moving again, this is unquestionably an active run; recover it.
        if timer_advanced:
            RUN_BASELINE = record
            RUN_FINALIZED = False
    elif record != RUN_BASELINE:
        if timer_advanced:
            # A save/profile refresh while playing, not a completed run.
            RUN_BASELINE = record
        else:
            RUN_FINALIZED = True
    LAST_LIVE_SECONDS = run_seconds
    return RUN_FINALIZED


def finalized_snapshot(hero_id, rank, progress, prestige, difficulty, raw_projection):
    """Keep the last run details, but use the game-saved final bar values."""
    global LAST_RUN
    previous = LAST_RUN if LAST_RUN and LAST_RUN.get("hero") == HERO_NAMES[hero_id] else None
    if previous:
        projection = previous["projection"].copy()
        for key in (
            "rank", "is_max_rank", "progress", "current_rank_xp",
            "current_rank_requirement", "xp_to_next_rank", "reaches_next_rank",
        ):
            projection[key] = raw_projection[key]
        snapshot_data = {
            **previous,
            "active": True,
            "mode": "menu",
            "rank": rank,
            "progress": round(progress * 100, 1),
            "prestige": prestige,
            "difficulty": difficulty or previous.get("difficulty", "Unknown"),
            "projection": projection,
        }
    else:
        snapshot_data = {
            "active": True,
            "mode": "menu",
            "hero": HERO_NAMES[hero_id],
            "rank": rank,
            "progress": round(progress * 100, 1),
            "prestige": prestige,
            "difficulty": difficulty or "Unknown",
            "projection": raw_projection,
            "timeline": [],
        }
    LAST_RUN = snapshot_data
    return snapshot_data


def load_timeline():
    global RUN_TIMELINE, LAST_RUN_SECONDS
    if LAST_RUN_SECONDS is not None:
        return
    try:
        points = json.loads(TIMELINE_FILE.read_text(encoding="utf-8"))
        if not isinstance(points, list) or not points:
            return
        if all(isinstance(point, dict) and "seconds" in point and "gold" in point for point in points):
            RUN_TIMELINE = points
            LAST_RUN_SECONDS = float(points[-1]["seconds"])
    except (OSError, ValueError, TypeError, KeyError):
        pass


def save_timeline():
    try:
        TIMELINE_FILE.write_text(
            json.dumps(RUN_TIMELINE, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        pass


def public_timeline():
    return [
        {
            "minute": round(point["seconds"] / 60.0, 2),
            "xp": point["xp"],
            "xp_linear": point.get("xp_linear", point["xp"]),
            "xp_degradation_percent": point.get(
                "xp_degradation_percent",
                round((1 - point["xp"] / point.get("xp_linear", point["xp"])) * 100, 6)
                if point.get("xp_linear", point["xp"]) else 0,
            ),
            "gold": point["gold"],
            "rank": point["rank"],
        }
        for point in RUN_TIMELINE
    ]


def update_timeline(run_seconds, earned_xp, earned_xp_linear, xp_degradation_percent, earned_gold, projected_rank):
    """Persist live XP and gold samples from the current run every five seconds."""
    global RUN_TIMELINE, LAST_RUN_SECONDS
    load_timeline()
    if LAST_RUN_SECONDS is None or run_seconds + 1 < LAST_RUN_SECONDS:
        RUN_TIMELINE = []
    point = {
        "seconds": round(run_seconds, 1),
        "xp": earned_xp,
        "xp_linear": earned_xp_linear,
        "xp_degradation_percent": xp_degradation_percent,
        "gold": earned_gold,
        "rank": projected_rank,
    }
    if not RUN_TIMELINE or run_seconds - RUN_TIMELINE[-1]["seconds"] >= 5:
        RUN_TIMELINE.append(point)
        save_timeline()
    LAST_RUN_SECONDS = run_seconds
    return public_timeline()


def repair_saved_run_projection(process, player, hero_id, rank, progress, prestige, curse_bonus, display_xp_per_minute):
    """Upgrade a saved run from the former linear XP model to the game curve."""
    global LAST_RUN, RUN_TIMELINE, LAST_RUN_SECONDS, LAST_CHECKPOINT_AT
    if (
        not LAST_RUN
        or not RUN_BASELINE
        or RUN_BASELINE[0] != hero_id
        or LAST_RUN.get("hero") != HERO_NAMES[hero_id]
    ):
        return None
    saved_projection = LAST_RUN.get("projection")
    run_minutes = saved_projection.get("run_minutes") if isinstance(saved_projection, dict) else None
    load_timeline()
    timeline_has_linear_model = bool(RUN_TIMELINE) and all("xp_linear" in point for point in RUN_TIMELINE)
    if (
        not isinstance(run_minutes, (int, float))
        or run_minutes < 0
        or ("diminishing_multiplier" in saved_projection and timeline_has_linear_model)
    ):
        return None

    start_rank, start_progress, start_prestige = RUN_BASELINE[1:]
    corrected = projected_rank(
        process, player, start_rank, start_progress, start_prestige,
        run_minutes * 60.0, curse_bonus, display_xp_per_minute,
    )
    if not corrected:
        return None

    corrected_points = []
    for point in RUN_TIMELINE:
        point_projection = projected_rank(
            process, player, start_rank, start_progress, start_prestige,
            float(point["seconds"]), curse_bonus, display_xp_per_minute,
        )
        if point_projection:
            point = {
                **point,
                "xp": point_projection["earned_xp"],
                "xp_linear": point_projection["earned_xp_linear"],
                "xp_degradation_percent": point_projection["xp_degradation_percent"],
                "rank": point_projection["rank"],
            }
        corrected_points.append(point)
    RUN_TIMELINE = corrected_points
    LAST_RUN_SECONDS = float(RUN_TIMELINE[-1]["seconds"]) if RUN_TIMELINE else None
    save_timeline()

    LAST_RUN = {
        **LAST_RUN,
        "active": True,
        "mode": "menu",
        "rank": rank,
        "progress": round(progress * 100, 1),
        "prestige": prestige,
        "projection": corrected,
        "timeline": public_timeline(),
    }
    LAST_CHECKPOINT_AT = 0.0
    save_live_checkpoint(LAST_RUN)
    return LAST_RUN


def snapshot():
    global LAST_RUN
    restore_live_checkpoint()
    try:
        pid = game_pid()
        process = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
        if not process:
            return {"active": False, "message": "Could not open the game for reading"}
        try:
            assembly_base = gameassembly_base(process)
            player = local_player(process, assembly_base)
            records = live_rank_records(process, player) if player else None
            hero_id = selected_hero_id(process, player) if player else None
            if not records or hero_id is None or hero_id not in records:
                return last_confirmed_run() or menu_snapshot() or {"active": False, "message": "Waiting for an active run…"}
            rank, progress, prestige = records[hero_id]
            # Network objects are modified while the game runs.  Retry a
            # short-lived partial read before falling back to saved data.
            run_seconds = difficulty = None
            for _ in range(3):
                run_seconds = live_run_time_seconds(process, assembly_base)
                difficulty = live_difficulty(process, assembly_base)
                if run_seconds is not None:
                    break
                time.sleep(0.05)
            curse_bonus = active_curse_wizard_rank_bonus(process, player, assembly_base)
            display_xp_per_minute = rank_display_xp_per_minute(process, assembly_base)
            if run_seconds is None:
                if curse_bonus is not None and display_xp_per_minute is not None:
                    corrected_saved_run = repair_saved_run_projection(
                        process, player, hero_id, rank, progress, prestige,
                        curse_bonus, display_xp_per_minute,
                    )
                    if corrected_saved_run:
                        return corrected_saved_run
                return last_confirmed_run() or menu_snapshot() or {"active": False, "message": "Waiting for an active run…"}
            if curse_bonus is None or display_xp_per_minute is None:
                return {"active": False, "message": "Could not read the live XP formula"}
            # A changed saved record with an unreset timer means the run has
            # already been committed by the game.  Use that record as-is.
            if observe_run_state(hero_id, rank, progress, prestige, run_seconds):
                raw_projection = projected_rank(
                    process, player, rank, progress, prestige, 0,
                    curse_bonus, display_xp_per_minute,
                )
                if raw_projection:
                    return finalized_snapshot(
                        hero_id, rank, progress, prestige, difficulty, raw_projection
                    )
            projection = projected_rank(process, player, rank, progress, prestige, run_seconds, curse_bonus, display_xp_per_minute)
            if not projection:
                return {"active": False, "message": "Could not read the live XP formula"}
            gold_earned = live_run_gold(process, player, assembly_base, run_seconds, difficulty)
            timeline = update_timeline(
                run_seconds, projection["earned_xp"], projection["earned_xp_linear"],
                projection["xp_degradation_percent"], gold_earned, projection["rank"]
            )
            LAST_RUN = {
                "active": True, "mode": "run", "hero": HERO_NAMES[hero_id], "rank": rank,
                "progress": round(progress * 100, 1), "prestige": prestige,
                "difficulty": difficulty or "Unknown",
                "projection": projection,
                "gold_earned": gold_earned,
                "timeline": timeline,
            }
            save_live_checkpoint(LAST_RUN)
            return LAST_RUN
        finally:
            kernel32.CloseHandle(process)
    except Exception:
        return {"active": False, "message": "Game is not running or is unavailable"}


def refresh_cached_snapshot():
    """Read the game once in the background; browser requests never read memory."""
    global LATEST_SNAPSHOT
    with SNAPSHOT_LOCK:
        LATEST_SNAPSHOT = snapshot()
        return LATEST_SNAPSHOT


def cached_snapshot():
    with SNAPSHOT_LOCK:
        if LATEST_SNAPSHOT is not None:
            return LATEST_SNAPSHOT
        return last_confirmed_run() or {"active": False, "message": "Waiting for an active run…"}


def collector_loop():
    """Keep recording even when the browser tab is closed or throttled."""
    while not COLLECTOR_STOP.is_set():
        started = time.monotonic()
        refresh_cached_snapshot()
        # The individual observations are still written every five seconds by
        # update_timeline; a shorter refresh only makes recovery faster.
        COLLECTOR_STOP.wait(max(0.5, 2.0 - (time.monotonic() - started)))


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body, content_type = PAGE.encode("utf-8"), "text/html; charset=utf-8"
        elif self.path == "/api/live":
            body, content_type = json.dumps(cached_snapshot(), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
        elif self.path == "/api/settings":
            body, content_type = json.dumps(dashboard_settings(), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/settings":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not save_dashboard_settings(payload):
                raise ValueError
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self.send_error(400)
            return
        body = json.dumps(dashboard_settings(), ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description="Local live-rank dashboard")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), DashboardHandler)
    refresh_cached_snapshot()
    collector = threading.Thread(target=collector_loop, name="live-run-collector", daemon=True)
    collector.start()
    print(f"Open in browser: http://127.0.0.1:{args.port}", flush=True)
    # A double-clicked packaged build should be usable without a separate
    # launcher or a terminal command.
    if getattr(sys, "frozen", False):
        threading.Timer(0.35, lambda: webbrowser.open(f"http://127.0.0.1:{args.port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        COLLECTOR_STOP.set()
        server.server_close()


if __name__ == "__main__":
    main()
