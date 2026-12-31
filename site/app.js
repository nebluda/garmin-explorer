'use strict';
/* Fake Sporter: one page, no build step, no dependencies. Reads data.json.
   Dates are day numbers since 1970 or 'YYYY-MM-DD' strings, never local Date
   objects, so nothing shifts with time zones. ?today=2027-03-11 previews a day. */

/* ---- formatting ---- */
const MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],DOW=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
const day=s=>Date.parse(s+'T00:00:00Z')/864e5,iso=n=>new Date(n*864e5).toISOString().slice(0,10);
const dow=n=>(n+3)%7,monday=n=>n-dow(n),yearOf=s=>+s.slice(0,4);
const shortDate=s=>+s.slice(8,10)+' '+MON[+s.slice(5,7)-1];
const longDate=s=>DOW[dow(day(s))]+' '+shortDate(s);
const f0=n=>Math.round(n).toLocaleString('en-GB'),f1=n=>n.toLocaleString('en-GB',{minimumFractionDigits:1,maximumFractionDigits:1});
const hm=min=>{min=Math.round(min);return min<60?min+' min':Math.floor(min/60)+' h '+String(min%60).padStart(2,'0')};
const stamp=t=>new Date(t).toLocaleString('en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const plural=(n,w)=>`${f0(n)} ${w}${n===1?'':'s'}`;
const sum=(l,f)=>l.reduce((t,a)=>t+f(a),0);
const maxBy=(l,f)=>l.reduce((b,a)=>b===undefined||f(a)>f(b)?a:b,undefined);

/* ---- sports ---- */
const RUN=new Set(['running','treadmill_running','trail_running']);
const LABEL={running:'Run',treadmill_running:'Treadmill run',trail_running:'Trail run',backcountry_skiing:'Ski tour',windsurfing_v2:'Windsurf',kiteboarding_v2:'Kitesurf',open_water_swimming:'Open-water swim',lap_swimming:'Pool swim',hiking:'Hike',cycling:'Ride',indoor_cycling:'Indoor ride',transition_v2:'Transition'};
const typeName=t=>{if(LABEL[t])return LABEL[t];const s=t.replace(/_v\d+$/,'').replace(/_/g,' ');return s[0].toUpperCase()+s.slice(1)};
const isRun=a=>RUN.has(a.type);
const isWater=a=>/surf|kite|swim|boat|sail|kayak|paddl|row/.test(a.type); // GPS "climb" on water is noise
const km=a=>a.km,minutes=a=>a.min;
/* km effort: 100 m of climb counts as 1 km. Same formula as lib/metrics.py. */
const effort=a=>a.km+(isWater(a)?0:a.up/100);
const trainingEffort=a=>a.type==='backcountry_skiing'?a.km/2+a.up/100:effort(a);
const SPORTS=[
 {n:'Ski touring',t:['backcountry_skiing'],f:a=>a.up,u:'m climbed'},
 {n:'Windsurfing',t:['windsurfing_v2'],f:km,u:'km on the water'},
 {n:'Hiking',t:['hiking'],f:a=>a.up,u:'m climbed'},
 {n:'Swimming',t:['open_water_swimming','lap_swimming'],f:km,u:'km swum'},
 {n:'Cycling',t:['cycling','indoor_cycling'],f:km,u:'km ridden'},
 {n:'Kitesurfing',t:['kiteboarding_v2'],f:km,u:'km on the water'}];
const MEASURES={
 km:{t:'Km run',u:'km',f:km,use:isRun},
 effort:{t:'Km effort',u:'km effort',f:effort,use:isRun,note:'Km effort: distance plus 1 km for every 100 m of climb. Runs only.'},
 training:{t:'Effort with ski tours',u:'km effort',f:trainingEffort,use:a=>isRun(a)||a.type==='backcountry_skiing',note:'Runs plus ski tours. Ski tours count half the distance (the way up) and all the climb.'},
 cal:{t:'Active calories',u:'kcal',f:a=>a.active_cal,use:()=>true,note:'Calories burned during activities, all sports.'}};

/* ---- state ---- */
let D,R,NAME,TODAY,CHARTS=[];
const S={measure:'km',week:'km',f:{who:'',types:null,year:''},pick:false,sort:['start',-1],shown:50};
const COLORS=['#e76624','#338ced','#00a888','#c98500','#d55181','#9085e9'];
const color=r=>COLORS[R.indexOf(r)%COLORS.length];
const css=r=>`style="--c:${color(r)}"`;
const who=r=>`<span class="who" ${css(r)}><i class="dot"></i>${esc(NAME[r])}</span>`;
const of=(l,r)=>l.filter(a=>a.who===r),between=(l,a,b)=>l.filter(x=>x.date>=a&&x.date<=b);
const inYear=y=>D.activities.filter(a=>yearOf(a.date)===y);
const years=()=>[...new Set(D.activities.map(a=>yearOf(a.date)))].sort((a,b)=>b-a);
const nextSeason=()=>D.seasons.filter(s=>s.race_date>=TODAY).sort((a,b)=>a.race_date<b.race_date?-1:1)[0];
/* The recap in the menu: this year's from December on, otherwise last year's. */
const recapYear=()=>{const y=yearOf(TODAY),ys=years(),want=TODAY.slice(5,7)==='12'?y:y-1;return ys.includes(want)?want:ys[0]??y};
const detail=a=>[a.km>=.1?f1(a.km)+' km':'',hm(a.min),!isWater(a)&&a.up>=50?f0(a.up)+' m up':''].filter(Boolean).join(' · ');
const effortText=a=>a.km>=.1&&!isWater(a)?f1(effort(a)):'–';
const seg=(name,opts,cur)=>`<span class="seg" role="group">${opts.map(([k,t])=>`<button data-set="${name}" data-val="${esc(k)}" aria-pressed="${k===cur}">${t}</button>`).join('')}</span>`;

/* ---- line chart: one axis, crosshair, arrow keys ---- */
const nice=v=>{const p=10**Math.floor(Math.log10(Math.max(v,1)));return [1,2,4,5,8,10].map(x=>x*p).find(x=>x>=v)};
const chart=o=>{CHARTS.push(o);return `<div class="chart" tabindex="0" role="img" aria-label="${esc(o.label)}"></div>`};
function drawCharts(){document.querySelectorAll('.chart').forEach((el,i)=>{const o=CHARTS[i];
 const W=el.clientWidth,H=o.h||190,L=o.ymax>=1e4?52:40,G=8,T=12,B=24,x=v=>L+v/o.xmax*(W-L-G),y=v=>H-B-v/o.ymax*(H-T-B);
 let s=`<svg height="${H}" viewBox="0 0 ${W} ${H}">`;
 [0,o.ymax/2,o.ymax].forEach(v=>s+=`<line x1="${L}" x2="${W-G}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L-6}" y="${y(v)+4}" text-anchor="end">${v.toLocaleString('en-GB')}</text>`);
 o.xt.forEach(([v,t])=>s+=`<text x="${x(v)}" y="${H-5}">${t}</text>`);
 o.series.forEach(q=>{if(!q.pts.length)return;const P=q.pts.map(p=>x(p[0]).toFixed(1)+' '+y(p[1]).toFixed(1)),e=q.pts.at(-1);
  if(q.main&&!q.plain)s+=`<path d="M${x(q.pts[0][0])} ${y(0)}L${P.join('L')}L${x(e[0])} ${y(0)}Z" fill="${q.color}" opacity=".12"/>`;
  s+=`<path d="M${P.join('L')}" fill="none" stroke="${q.color}" stroke-width="${q.main?2.5:1.5}" stroke-linejoin="round"/>`;
  if(q.main)s+=`<circle cx="${x(e[0])}" cy="${y(e[1])}" r="5" fill="${q.color}" stroke="var(--page)" stroke-width="2"/>`});
 el.innerHTML=s+`<line class="x" y1="${T}" y2="${H-B}" stroke="var(--ink2)" visibility="hidden"/></svg>`;
 const cx=el.querySelector('.x');let cur=o.start;
 const go=(v,px,py)=>{cur=Math.max(0,Math.min(o.xmax,Math.round(v)));cx.setAttribute('x1',x(cur));cx.setAttribute('x2',x(cur));cx.setAttribute('visibility','visible');const b=el.getBoundingClientRect();tip(o.tip(cur),px??b.left+x(cur),py??b.top+20)};
 const off=()=>{cx.setAttribute('visibility','hidden');tip()};
 el.onpointermove=e=>go((e.clientX-el.getBoundingClientRect().left-L)/(W-L-G)*o.xmax,e.clientX,e.clientY);el.onpointerleave=off;el.onblur=off;
 el.onfocus=()=>{if(el.matches(':focus-visible'))go(cur)};
 el.onkeydown=e=>{const k={ArrowLeft:-1,ArrowRight:1}[e.key];if(k){e.preventDefault();go(cur+k)}}})}
/* running total per day from start to end, both included */
function cumulative(l,f,start,end){const d0=day(start),m={},p=[];l.forEach(a=>{const k=day(a.date)-d0;m[k]=(m[k]||0)+f(a)});let t=0;for(let i=0;i<=day(end)-d0;i++){t+=m[i]||0;p.push([i,t])}return p}

/* ---- tooltips: data-tip on any mark, arrow keys inside [data-rove] ---- */
const tipEl=document.getElementById('tip');
function tip(t,x,y){if(!t){tipEl.hidden=true;return}tipEl.textContent=t;tipEl.hidden=false;const b=tipEl.getBoundingClientRect();tipEl.style.left=Math.max(8,Math.min(innerWidth-b.width-8,x+14))+'px';tipEl.style.top=(y-b.height-12<8?y+18:y-b.height-12)+'px'}
const rove=(box,i)=>{const it=[...box.querySelectorAll('[data-tip]')];i=Math.max(0,Math.min(it.length-1,i));box._i=i;it.forEach((m,j)=>m.classList.toggle('on',j===i));const b=it[i].getBoundingClientRect();tip(it[i].dataset.tip,b.left,b.top)};

/* ---- Now ---- */
function ribbon(next){
 const y=yearOf(next.race_date),d0=day(y+'-01-01'),len=day(y+1+'-01-01')-d0,pos=s=>Math.max(0,(day(s)-d0)/len*100);
 const ss=D.seasons.filter(s=>yearOf(s.race_date)===y),t=pos(TODAY),on=yearOf(TODAY)===y;
 return `<div class="ribbon" role="img" aria-label="${y}: ${esc(ss.map(s=>`${s.name} ends with ${s.race} on ${shortDate(s.race_date)}`).join('. '))}">
 ${ss.map(s=>{const a=pos(s.start),b=pos(s.race_date),done=on?Math.max(0,Math.min(t,b)-a):0;return `<div class="span" style="left:${a}%;width:${b-a}%"></div><div class="past" style="left:${a}%;width:${done}%"></div><div class="span" style="left:${a}%;background:none"><b>${esc(s.name)}</b></div><div class="lab" style="left:${b}%"><b>${esc(s.race)}</b>${shortDate(s.race_date)}</div>`}).join('')}
 ${on?`<div class="today ${t<8?'first':''}" style="left:${t}%"><span>Today, ${shortDate(TODAY)}</span></div>`:''}</div>`}
/* everyone on one chart: running total over the year */
function togetherChart(y){ // the current year is drawn up to the end of the quarter
 const m=MEASURES[S.measure],start=y+'-01-01',end=y===yearOf(TODAY)?TODAY:y+'-12-31',months=y===yearOf(TODAY)?Math.ceil(+TODAY.slice(5,7)/3)*3:12,len=(months===12?day(y+1+'-01-01'):day(`${y}-${String(months+1).padStart(2,'0')}-01`))-1-day(start),l=inYear(y).filter(m.use);
 const rows=R.map(r=>({r,p:cumulative(of(l,r),m.f,start,end)})),small=innerWidth<=820;
 return `<div class="legend">${R.map(r=>`<span ${css(r)}><i class="dot"></i>${esc(NAME[r])}</span>`).join('')}</div>${chart({h:small?240:340,label:`${m.t} in ${y}, running total. `+rows.map(x=>`${NAME[x.r]} ${f0(x.p.at(-1)[1])}`).join(', '),xmax:len,ymax:nice(Math.max(10,...rows.map(x=>x.p.at(-1)[1]))),start:day(end)-day(start),
  xt:MON.map((t,i)=>[day(`${y}-${String(i+1).padStart(2,'0')}-01`)-day(start),t]).filter((_,i)=>i<months&&(!small||months<=6||i%3===0)),
  series:rows.map(x=>({pts:x.p,color:color(x.r),main:1,plain:1})),
  tip:i=>[longDate(iso(day(start)+i)),...(rows[0].p[i]?rows.map(x=>[NAME[x.r],x.p[i][1]]).sort((a,b)=>b[1]-a[1]).map(([n,v])=>`${n}: ${f0(v)} ${m.u}`):[])].join('\n')})}`}
const measureSeg=()=>seg('measure',Object.entries(MEASURES).map(([k,m])=>[k,m.t]),S.measure);
/* group totals for a year, runs only */
function groupFacts(y){
 const l=inYear(y).filter(isRun),types=[...RUN].map(t=>[t,l.filter(a=>a.type===t).length]).filter(x=>x[1]).sort((a,b)=>b[1]-a[1]),other=inYear(y).filter(a=>!isRun(a));
 const f=(v,t)=>`<div><b>${v}</b><span>${t}</span></div>`;
 return `<div class="fact">${f(f0(sum(l,km)),'km run')}${f(f0(sum(l,effort)),'km effort')}${f(f0(l.length),l.length===1?'run':'runs')}${f(f0(sum(l,minutes)/60)+' h','running')}${f(f0(sum(l,a=>a.cal)),'calories')}${f(f0(sum(l,a=>a.steps)),'steps')}${f(f0(sum(other,minutes)/60)+' h','other sports')}</div>
 ${types.length?`<p class="note tight">All of us together. Runs: ${types.map(([t,n])=>`${f0(n)} ${{running:'outdoor',treadmill_running:'treadmill',trail_running:'trail'}[t]}`).join(', ')}.</p>`:''}`}
/* one column per runner: the numbers behind the chart */
function eachOfUs(y){
 const all=inYear(y),cut=y===yearOf(TODAY)?(y-1)+TODAY.slice(4):'',before=cut?inYear(y-1).filter(a=>isRun(a)&&a.date<=cut):[];
 const started=D.seasons.filter(s=>yearOf(s.start)===y&&s.start<=TODAY),season=started.at(-1),target=season?.target_km;
 const runs=r=>of(all,r).filter(isRun),row=(t,f)=>`<tr><td>${t}</td>${R.map(r=>`<td class="n">${f(r)}</td>`).join('')}</tr>`;
 const seasonal=(r,f)=>sum(runs(r).filter(a=>!season||a.date>=season.start),f),max=Math.max(1,(target||0)*1.05,...R.map(r=>seasonal(r,effort)));
 const bar=(r,f,t,c)=>`<div class="hb"><span class="muted small">${t}</span><span class="tr"><i class="${c}" style="width:${seasonal(r,f)/max*100}%"></i></span><b class="num">${f0(seasonal(r,f))}</b></div>`;
 const several=started.length>1;
 return `<h3 style="margin:26px 0 12px">Distance and effort${several?`, ${esc(season.name)}`:''}</h3><div class="g3 dist">${R.map(r=>`<div ${css(r)}>${who(r)}<div class="hbs">${bar(r,km,'Km','')}${bar(r,effort,'Effort','o')}${target?`<div class="hb tl"><span></span><span class="tr"><u style="left:${target/max*100}%" title="Target: ${f0(target)} km"></u></span><b></b></div>`:''}</div></div>`).join('')}</div>${target?`<p class="note">White line: ${f0(target)} km target.</p>`:''}
 <table class="cmp mini"><thead><tr><th></th>${R.map(r=>`<th class="n">${who(r)}</th>`).join('')}</tr></thead><tbody>
 ${several?row(`Km run, all of ${y}`,r=>f0(sum(runs(r),km)))+row(`Km effort, all of ${y}`,r=>f0(sum(runs(r),effort))):''}
 ${target?row(`Of the ${f0(target)} km target`,r=>f0(sum(runs(r).filter(a=>a.date>=season.start),km)/target*100)+'%'):''}
 ${before.length?row(`Km by this day in ${y-1}`,r=>f0(sum(of(before,r),km))):''}
 ${row('Runs',r=>f0(runs(r).length))}${row('Time running',r=>hm(sum(runs(r),minutes)))}${row('Climb on runs',r=>f0(sum(runs(r),a=>a.up))+' m')}${row('Time on other sports',r=>hm(sum(of(all,r).filter(a=>!isRun(a)),minutes)))}${row('Active calories, all sports',r=>f0(sum(of(all,r),a=>a.active_cal)))}</tbody></table>`}
/* one row per runner, one bar per week */
const WEEK={km:['Km run','km'],effort:['Km effort','km effort'],hours:['Hours, all sports','h']};
function weekBars(y,pins=[]){
 const w0=monday(day(y+'-01-01')),months=y===yearOf(TODAY)?Math.ceil(+TODAY.slice(5,7)/3)*3:12,end=months===12?day(y+'-12-31'):day(`${y}-${String(months+1).padStart(2,'0')}-01`)-1,n=Math.floor((end-w0)/7)+1,k=S.week,h=k==='hours',all=inYear(y);
 const W=R.map(r=>{const b=Array.from({length:n},()=>[0,0]);of(all,r).forEach(a=>{const c=b[Math.floor((day(a.date)-w0)/7)];if(!c)return;if(h)c[isRun(a)?0:1]+=a.min/60;else if(isRun(a))c[0]+=k==='km'?a.km:effort(a)});return b});
 const top=Math.max(1,...W.flat().map(x=>x[0]+x[1])),pos=s=>(Math.floor((day(s)-w0)/7)+.5)/n*100,u=WEEK[k][1],small=innerWidth<=820;
 return `<div class="year">${pins.length?`<div class="pins">${pins.map((b,i)=>`<span style="left:${pos(b.d)}%" data-tip="${esc(longDate(b.d))}\nLong run on the same day">${i+1}</span>`).join('')}</div>`:''}
 ${R.map((r,j)=>{const v=W[j].map(x=>x[0]+x[1]),best=Math.max(...v),done=Math.max(1,Math.min(n,Math.floor((Math.min(day(TODAY),end)-w0)/7)+1));return `<div class="row" ${css(r)}><div class="cap">${who(r)}<span class="muted">average ${f1(v.reduce((a,b)=>a+b,0)/done)} · best ${f1(best)} ${u}</span></div><div class="wks" tabindex="0" data-rove role="group" aria-label="${esc(NAME[r])}, ${u} per week. Use arrow keys.">${W[j].map(([a,b],i)=>`<div class="w" data-tip="Week ${isoWeek(w0+i*7)}, ${weekLabel(w0+i*7)}\n${a||b?h?`Running: ${f1(a)} h\nOther sports: ${f1(b)} h`:`${f1(a)} ${u}`:'Nothing logged'}">${b?`<i class="o" style="height:${b/top*100}%"></i>`:''}${a?`<i class="${b?'':'top'}" style="height:${a/top*100}%"></i>`:''}</div>`).join('')}</div></div>`}).join('')}
 <div class="mx">${MON.slice(0,months).map((m,i)=>small&&months>6&&i%2?'':`<span style="left:${Math.max(0,(day(`${y}-${String(i+1).padStart(2,'0')}-01`)-w0)/7/n*100)}%">${m}</span>`).join('')}</div><p class="note">Same scale for everyone, tallest week ${f1(top)} ${u}.${h?' Lighter part: other sports.':''}</p></div>`}
const weekSeg=()=>seg('week',Object.entries(WEEK).map(([k,v])=>[k,v[0]]),S.week);
/* km, km effort and runs per month, with totals */
function monthTable(y){
 const runs=inYear(y).filter(isRun),last=y===yearOf(TODAY)?+TODAY.slice(5,7):12;
 const c=R.map(r=>Array.from({length:last},(_,i)=>{const l=of(runs,r).filter(a=>+a.date.slice(5,7)===i+1);return {k:sum(l,km),e:sum(l,effort),n:l.length}})),top=Math.max(1,...c.flat().map(x=>x.k));
 const cell=(x,best,bar)=>x.n?`<span class="cell ${best?'best':''}">${f0(x.k)} <small>${f0(x.e)} effort · ${plural(x.n,'run')}</small>${bar?`<i style="width:${x.k/top*100}%"></i>`:''}</span>`:'<span class="cell muted">–</span>';
 const tot=l=>({k:sum(l,x=>x.k),e:sum(l,x=>x.e),n:sum(l,x=>x.n)});
 return `<table class="heat"><thead><tr><th></th>${R.map(r=>`<th scope="col" style="color:var(--ink)">${who(r)}</th>`).join('')}</tr></thead><tbody>${MON.slice(0,last).map((m,i)=>`<tr><th scope="row">${m}</th>${R.map((r,j)=>`<td ${css(r)}>${cell(c[j][i],c[j][i].k===Math.max(...c[j].map(x=>x.k)),true)}</td>`).join('')}</tr>`).join('')}<tr class="tot"><th scope="row">Total</th>${c.map(l=>`<td>${cell(tot(l),true,false)}</td>`).join('')}</tr></tbody></table><p class="note">Large number: km run. Bold: biggest month.</p>`}
const isoWeek=m=>{const y=yearOf(iso(m+3));return Math.floor((m+3-day(y+'-01-01'))/7)+1};
function weekGrid(){
 const m0=monday(day(TODAY)),days=[0,1,2,3,4,5,6].map(i=>iso(m0+i)),small=innerWidth<=820;
 return `<div class="cal"><span></span>${days.map(d=>`<span class="h">${small?DOW[dow(day(d))][0]:longDate(d).replace(/ \w+$/,'')}</span>`).join('')}${['km','effort'].map(t=>`<span class="h" style="text-align:right">${t}</span>`).join('')}${['runs','time','active kcal'].map(t=>`<span class="h only-l" style="text-align:right">${t}</span>`).join('')}
 ${R.map(r=>{const wk=of(between(D.activities,days[0],days[6]),r),runs=wk.filter(isRun);return who(r)+days.map(d=>{const l=wk.filter(a=>a.date===d),run=l.filter(isRun),n=d===TODAY?' now':'';
  if(!l.length)return `<span class="c${d>TODAY?' fut':n}"></span>`;
  const t=esc(longDate(d)+'\n'+l.map(a=>typeName(a.type)+', '+detail(a)).join('\n'));
  return `<span class="c ${run.length?'run':'oth'}${n}" ${css(r)} data-tip="${t}" ${run.length?'':`aria-label="${esc(typeName(l[0].type))}"`}>${run.length?f0(sum(run,km)):''}</span>`}).join('')+`<span class="t num">${f0(sum(runs,km))}</span><span class="t num">${f0(sum(runs,effort))}</span><span class="t num only-l">${runs.length}</span><span class="t num only-l">${hm(sum(runs,minutes))}</span><span class="t num only-l">${f0(sum(runs,a=>a.active_cal))}</span>`}).join('')}</div>
 <div class="only-s small muted" style="margin-top:10px">${R.map(r=>{const l=of(between(D.activities,days[0],days[6]),r).filter(isRun);return l.length?`<div>${esc(NAME[r])}: ${plural(l.length,'run')}, ${hm(sum(l,minutes))}, ${f0(sum(l,a=>a.active_cal))} active kcal</div>`:''}).join('')}</div>
 <p class="note">Runs only. Outlined day: another sport. Underlined day: today.</p>`}
/* one square per day, weeks as columns, Monday on top */
function calendar(from,to){
 const w0=monday(day(from)),a=day(from),b=day(to),today=day(TODAY),n=Math.floor((b-w0)/7)+1,small=innerWidth<=820;
 const months=[];for(let d=a;d<=b;d++){const s=iso(d);if(s.slice(8)==='01')months.push([Math.floor((d-w0)/7),MON[+s.slice(5,7)-1]])}
 return `<div class="days" style="--n:${n}">${R.map(r=>{
  const by={};of(between(D.activities,from,to),r).forEach(x=>(by[day(x.date)]??=[]).push(x));
  let best=0,run=0,cells='';
  for(let d=w0;d<w0+n*7;d++){
   const l=by[d];if(d>=a&&d<=b){run=l?run+1:0;best=Math.max(best,run)}
   if(d<a||d>b){cells+='<i class="off"></i>';continue}
   if(d>today){cells+='<i class="fut"></i>';continue}
   if(!l){cells+=`<i data-tip="${longDate(iso(d))}\nRest day"></i>`;continue}
   const t=sum(l,minutes),level=t<30?1:t<60?2:t<120?3:4;
   cells+=`<i class="l${level}${l.some(isRun)?'':' oth'}" data-tip="${esc(longDate(iso(d))+'\n'+l.map(x=>typeName(x.type)+', '+detail(x)).join('\n'))}"></i>`}
  const active=Object.keys(by).length;
  return `<div class="row" ${css(r)}><div class="cap">${who(r)}<span class="muted">${plural(active,'active day')} · longest streak ${plural(best,'day')}</span></div><div class="grid" tabindex="0" data-rove="7" role="group" aria-label="${esc(NAME[r])}: ${plural(active,'active day')}. Use arrow keys to read each day.">${cells}</div></div>`}).join('')}
 <div class="mx">${months.map(([w,t],i)=>(small&&i%2)||w>n-3?'':`<span style="left:${w/n*100}%">${t}</span>`).join('')}</div></div>
 <div class="legend"><span><i class="sq" style="background:${color(R[0])}"></i>Ran that day, in each runner’s colour</span><span><i class="sq" style="background:var(--oth)"></i>Another sport only</span><span><i class="sq l1"></i><i class="sq l2"></i><i class="sq l3"></i><i class="sq l4"></i>Under 30 min, 1 h, 2 h, more</span></div>`}
function pageNow(){
 const s=nextSeason(),y=yearOf(TODAY),any=inYear(y).length>0,left=s&&day(s.race_date)-day(TODAY),later=s&&D.seasons.filter(x=>x.race_date>s.race_date)[0];
 const goals=s?R.filter(r=>s.goals[r]):[],recent=inYear(y).slice(0,10);
 return (s?`<div class="lead"><div class="d">${left||'Today'} <small>${left?`day${left===1?'':'s'} to go`:'is race day'}</small></div><div><h1>${esc(s.race)}</h1><p class="muted">${longDate(s.race_date)} ${yearOf(s.race_date)}${s.confirmed?'':', date to confirm'}.${later?` Next after that: ${esc(later.race)}, ${shortDate(later.race_date)}.`:''}</p><p class="muted">${TODAY<s.training_start?`Training starts ${shortDate(s.training_start)}.`:`Training day ${day(TODAY)-day(s.training_start)+1} of ${day(s.race_date)-day(s.training_start)+1}.`}${goals.length?'':' Race distances to be decided.'}</p>${goals.length?`<p class="muted">${goals.map(r=>`${esc(NAME[r])}: ${esc(s.goals[r])}`).join(' · ')}</p>`:''}</div></div>${ribbon(s)}`
  :'<div class="lead"><div><h1>No race planned</h1><p class="muted">The next one will show up here.</p></div></div>')+
 (any?`<section><header><h2>${y} so far</h2><a class="link small" href="#year/${y}">${y} month by month, records</a></header>${groupFacts(y)}<div class="bar"><h3>Running total</h3>${measureSeg()}</div>${togetherChart(y)}${MEASURES[S.measure].note?`<p class="note">${MEASURES[S.measure].note}</p>`:''}${eachOfUs(y)}</section>`:`<section><header><h2>${y} so far</h2></header><p class="empty"><b>Nothing logged in ${y} yet.</b> Totals and charts start with the first activity.${years().length?` Meanwhile, here is <a class="link" href="#year/${years()[0]}">all of ${years()[0]}</a>.`:''}</p></section>`)+
 `<section><header><h2>This week</h2></header>${weekGrid()}</section>
 ${any?`<section><header><h2>Week by week</h2>${weekSeg()}</header>${weekBars(y)}</section>`:''}
 <section><header><h2>Day by day</h2><span class="muted small">${y}</span></header>${calendar(y+'-01-01',y+'-12-31')}</section>
 <section><header><h2>Recent activities</h2><a class="link small" href="#activities">All activities</a></header>${recent.length?table(recent,false):`<p class="empty">The first activity of ${y} will show up here.</p>`}</section>
 <p class="note">Last sync: ${D.runners.map(r=>`${esc(r.name)} ${r.synced_at?stamp(r.synced_at):'never'}`).join(' · ')}. Garmin data is fetched every 30 minutes.</p>`}

/* ---- Activities ---- */
const COLS=[['start','When',a=>a.start],['who','Who',a=>a.who],['type','Sport',a=>typeName(a.type)],['km','Km',km],['up','Climb',a=>isWater(a)?0:a.up],['effort','Km effort',a=>effortText(a)==='–'?0:effort(a)],['min','Time',minutes],['pace','Pace',a=>isRun(a)&&a.km>=.1?a.min/a.km:Infinity],['cal','Calories',a=>a.cal]];
const pace=a=>{if(!isRun(a)||a.km<.1)return '–';const s=Math.round(a.min*60/a.km);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
function table(l,sortable){
 const multi=new Set(l.map(a=>yearOf(a.date))).size>1;
 return `<div class="acts"><table><thead><tr>${COLS.map(([k,t],i)=>{const on=sortable&&S.sort[0]===k;return `<th class="${i>2?'n':''}" ${on?`aria-sort="${S.sort[1]>0?'ascending':'descending'}"`:''}>${sortable?`<button data-sort="${k}">${t}${on?S.sort[1]>0?' ↑':' ↓':''}</button>`:t}</th>`}).join('')}</tr></thead><tbody>
 ${l.map(a=>{const when=longDate(a.date)+(multi?' '+yearOf(a.date):''),climb=isWater(a)||!a.up?'–':f0(a.up)+' m',dist=a.km>=.1?f1(a.km):'–',sport=esc(typeName(a.type))+(a.leg?' <span class="muted" title="Part of a multi-sport session">(leg)</span>':'');
  return `<tr><td class="x muted">${when} <span class="num">${a.start.slice(11)}</span></td><td>${who(a.who)}</td><td class="x">${sport}</td><td class="only-s muted" style="grid-column:auto;text-align:right">${when}</td><td class="n x">${dist}</td><td class="n x">${climb}</td><td class="n x eff">${effortText(a)}</td><td class="n x">${hm(a.min)}</td><td class="n x">${pace(a)}</td><td class="n x">${a.cal?f0(a.cal):'–'}</td>
  <td class="only-s">${sport}${dist==='–'?'':` · <b>${dist} km</b>`}${effortText(a)==='–'?'':` · <b>${effortText(a)} km effort</b>`}</td><td class="only-s muted">${[hm(a.min),climb==='–'?'':climb+' up',pace(a)==='–'?'':pace(a)+' /km',a.cal?f0(a.cal)+' kcal':''].filter(Boolean).join(' · ')}</td></tr>`}).join('')}</tbody></table></div>`}
function pageActivities(){
 const f=S.f,opt=(v,t,c)=>`<option value="${esc(v)}" ${v===c?'selected':''}>${esc(t)}</option>`;
 const types=[...new Set(D.activities.map(a=>a.type))].sort((a,b)=>typeName(a).localeCompare(typeName(b)));
 const RUNS=types.filter(t=>RUN.has(t)),l=D.activities.filter(a=>(!f.who||a.who===f.who)&&(!f.year||(f.year==='week'?a.date>=iso(monday(day(TODAY))):a.date.startsWith(f.year==='month'?TODAY.slice(0,7):f.year)))&&(!f.types||f.types.has(a.type)));
 const key=COLS.find(c=>c[0]===S.sort[0])[2],d=S.sort[1];
 l.sort((a,b)=>{const x=key(a),y=key(b);return x===y?(a.start<b.start?1:-1):x===Infinity?1:y===Infinity?-1:x>y?d:-d});
 return `<h1>Activities</h1><div class="filters">${seg('who',[['','Everyone'],...R.map(r=>[r,esc(NAME[r])])],f.who)}
 <details class="pick" ${S.pick?'open':''}><summary>${!f.types?'All sports':!f.types.size?'No sport chosen':f.types.size===RUNS.length&&RUNS.every(t=>f.types.has(t))?'All runs':f.types.size===1?esc(typeName([...f.types][0])):`${f.types.size} sports`}</summary><div class="menu"><span class="seg"><button data-types="all">All</button><button data-types="runs">All runs</button><button data-types="none">None</button></span><div class="opts">${types.map(t=>`<label><input type="checkbox" data-type="${esc(t)}" ${!f.types||f.types.has(t)?'checked':''}>${esc(typeName(t))} <span class="muted">${f0(D.activities.filter(a=>a.type===t).length)}</span></label>`).join('')}</div></div></details>
 <select data-filter="year" aria-label="Period">${opt('','All time',f.year)}${opt('week','This week',f.year)}${opt('month','This month',f.year)}${years().map(y=>opt(String(y),y,f.year)).join('')}</select>
 <select class="only-s" data-filter="sort" aria-label="Sort by">${COLS.filter(c=>c[0]!=='who').map(([k,t])=>opt(k,'Sort: '+t.toLowerCase(),S.sort[0])).join('')}</select></div>
 <div class="fact"><div><b>${f0(l.length)}</b><span>${l.length===1?'activity':'activities'}</span></div><div><b>${f0(sum(l,km))}</b><span>km</span></div><div><b>${f0(sum(l.filter(a=>!isWater(a)),effort))}</b><span>km effort</span></div><div><b>${f0(sum(l,minutes)/60)} h</b><span>time</span></div></div>
 ${l.length?table(l.slice(0,S.shown),true):'<p class="empty"><b>Nothing here.</b> Try another sport or period.</p>'}
 ${l.length>S.shown?`<button class="more" data-more>Show ${Math.min(100,l.length-S.shown)} more of ${f0(l.length-S.shown)}</button>`:''}
 <p class="note">Km effort is distance plus 1 km for every 100 m of climb. Water sports have none, because GPS invents climb on water.</p>`}

/* ---- Year recap ---- */
const weekLabel=n=>{const a=iso(n),b=iso(n+6);return a.slice(5,7)===b.slice(5,7)?`${+a.slice(8)}–${shortDate(b)}`:`${shortDate(a)} – ${shortDate(b)}`};
function pageYear(y){
 const all=inYear(y),runs=all.filter(isRun),over=y<yearOf(TODAY),other=all.filter(a=>!isRun(a));
 if(!all.length)return `<h1>${y}</h1><p class="empty">Nothing logged in ${y}.</p>`;
 const monthsOf=(l,f)=>MON.map((_,i)=>sum(l.filter(a=>+a.date.slice(5,7)===i+1),f));
 const weeksOf=l=>{const m={};l.forEach(a=>{const w=monday(day(a.date));m[w]=(m[w]||0)+a.km});return Object.entries(m).map(([w,v])=>({w:+w,v})).sort((a,b)=>b.v-a.v)};
 const Y=Object.fromEntries(R.map(r=>{const a=of(all,r),u=of(runs,r);return [r,{all:a,runs:u,months:monthsOf(u,km),weeks:weeksOf(u),days:new Set(a.map(x=>x.date)).size}]}));
 /* long runs on the same day, about the same distance: races and big days out */
 const together=[...new Set(runs.map(a=>a.date))].map(d=>({d,rows:R.map(r=>maxBy(of(runs.filter(a=>a.date===d),r),km))})).filter(x=>R.length>1&&x.rows.every(a=>a&&a.km>=15)&&Math.max(...x.rows.map(km))-Math.min(...x.rows.map(km))<2).sort((a,b)=>b.rows[0].km-a.rows[0].km).slice(0,4).sort((a,b)=>a.d<b.d?-1:1);

 /* records */
 const rec=[],add=(l,a,v)=>a&&rec.push({l,r:a.who,v:v(a),d:longDate(a.date)}),kind=t=>all.filter(a=>t.includes(a.type));
 add('Longest run',maxBy(runs,km),a=>f1(a.km)+' km');add('Most km effort in one run',maxBy(runs,effort),a=>f1(effort(a))+' km');add('Most climb in one run',maxBy(runs,a=>a.up),a=>f0(a.up)+' m');add('Longest time on a run',maxBy(runs,minutes),a=>hm(a.min));
 const bw=maxBy(R.filter(r=>Y[r].weeks.length),r=>Y[r].weeks[0].v),bmr=maxBy(R,r=>Math.max(...Y[r].months));
 if(bw)rec.push({l:'Biggest running week',r:bw,v:f1(Y[bw].weeks[0].v)+' km',d:weekLabel(Y[bw].weeks[0].w)});
 if(runs.length){const v=Math.max(...Y[bmr].months);rec.push({l:'Biggest running month',r:bmr,v:f0(v)+' km',d:MON[Y[bmr].months.indexOf(v)]})}
 add('Biggest ski tour',maxBy(kind(['backcountry_skiing']),a=>a.up),a=>f0(a.up)+' m');add('Longest open-water swim',maxBy(kind(['open_water_swimming']),km),a=>f1(a.km)+' km');
 const known=new Set(SPORTS.flatMap(s=>s.t)),rest=other.filter(a=>!known.has(a.type)),ys=years();
 const weeks=R.flatMap(r=>Y[r].weeks.slice(0,3).map((w,i)=>({...w,r,i})));
 return `<h1>${y}${over||TODAY.slice(5,7)==='12'?' Wrapped':' so far'}</h1><p class="muted" style="margin-top:6px">${over?'The whole year.':`So far, up to ${shortDate(TODAY)}.`}${ys.length>1?` Other years: ${ys.filter(x=>x!==y).map(x=>`<a class="link" href="#year/${x}">${x}</a>`).join(', ')}`:''}</p>
 <div style="height:14px"></div>${groupFacts(y)}
 <section><header><h2>Running total</h2>${measureSeg()}</header>${togetherChart(y)}${MEASURES[S.measure].note?`<p class="note">${MEASURES[S.measure].note}</p>`:''}${eachOfUs(y)}</section>
 <section><header><h2>Week by week</h2>${weekSeg()}</header>${weekBars(y,together)}</section>
 <section><header><h2>Day by day</h2></header>${calendar(y+'-01-01',y+'-12-31')}</section>
 ${together.length?`<section><header><h2>Long runs on the same day</h2><span class="muted small">Watch times, not official results</span></header><div class="g2">${together.map((b,i)=>`<div><h3>${i+1}. ${longDate(b.d)}</h3><table><tbody>${b.rows.map(a=>`<tr><td>${who(a.who)}</td><td class="n">${f1(a.km)} km</td><td class="n">${f1(effort(a))} effort</td><td class="n"><b>${hm(a.min)}</b></td></tr>`).join('')}</tbody></table></div>`).join('')}</div></section>`:''}
 <section><header><h2>Month by month</h2></header>${monthTable(y)}</section>
 <section><div class="g2"><div><h2 style="margin-bottom:14px">Records</h2><table><tbody>${rec.map(x=>`<tr><td>${x.l}<span class="muted small" style="display:block">${x.d}</span></td><td>${who(x.r)}</td><td class="n"><b>${x.v}</b></td></tr>`).join('')}</tbody></table></div><div><h2 style="margin-bottom:14px">Best three weeks each</h2><table><tbody>${weeks.map(w=>`<tr><td>${w.i?'':who(w.r)}</td><td>${weekLabel(w.w)}</td><td class="n"><b>${f1(w.v)} km</b></td></tr>`).join('')}</tbody></table><p class="note">Running km, Monday to Sunday.</p></div></div></section>
 <section><header><h2>Other sports</h2></header><div class="sp"><div class="hd"><span></span>${R.map(who).join('')}</div>${SPORTS.filter(s=>kind(s.t).length).map(s=>{const by=R.map(r=>{const l=of(kind(s.t),r);return {n:l.length,v:sum(l,s.f),m:sum(l,minutes)}}),m=Math.max(...by.map(x=>x.v)),f=m<100?f1:f0;return `<div><span><b>${s.n}</b><span class="sub">${s.u}</span></span>${by.map(x=>x.n?`<span class="v ${x.v===m?'lead_':''}">${f(x.v)}<span class="sub" style="font-weight:400">${plural(x.n,'session')}<span class="only-l" style="display:inline">, ${hm(x.m)}</span></span></span>`:'<span class="muted">–</span>').join('')}</div>`}).join('')}</div>${rest.length?`<p class="note">Another ${plural(rest.length,'session')} (gym, boats and unlabelled) add ${f0(sum(rest,minutes)/60)} hours.</p>`:''}</section>`}

/* ---- Seasons ---- */
function pageSeasons(){
 const next=nextSeason(),y=yearOf((next||D.seasons.at(-1)).race_date),ss=D.seasons.filter(s=>yearOf(s.race_date)===y),prev=s=>(yearOf(s)-1)+s.slice(4).replace('02-29','02-28');
 const runs=D.activities.filter(isRun);
 return `<h1>Seasons ${y}</h1><p class="muted" style="margin:8px 0 24px">Each season next to the same dates in ${y-1}. Runs only.</p>${ss.map(s=>{
  const a=s.start,b=s.race_date,len=day(b)-day(a),started=TODAY>=a,end=TODAY<b?TODAY:b,done=Math.min(len,day(TODAY)-day(a)),pa=prev(a),pb=iso(day(pa)+len);
  const rows=R.map(r=>{const c=started?of(between(runs,a,end),r):[],p=of(between(runs,pa,pb),r);return {r,c,p,cc:started?cumulative(c,km,a,end):[],pc:cumulative(p,km,pa,pb)}}),ymax=nice(Math.max(1,...rows.flatMap(x=>[sum(x.c,km),sum(x.p,km)])));
  const wk=(l,d)=>f1(sum(l,km)/Math.max(d,7)*7),status=!started?`Starts in ${plural(day(a)-day(TODAY),'day')}`:TODAY>b?'Finished':`Day ${done+1} of ${len+1}`;
  const line=(t,c,p)=>`<tr class="grp"><td colspan="3">${t}</td></tr>${rows.map(x=>`<tr><td>${who(x.r)}</td><td class="n">${started?c(x):'–'}</td><td class="n">${p(x)}</td></tr>`).join('')}`;
  return `<section><header><h2>${esc(s.name)}</h2><span class="muted small">${shortDate(a)} to ${shortDate(b)}, ${esc(s.race)}. ${status}.${s.target_km?` Target ${f0(s.target_km)} km each.`:''}</span></header>
  <div class="g3">${rows.map(x=>`<div class="pc"><div class="r">${who(x.r)}<span class="small muted">${started?f0(sum(x.c,km))+' km':'Not started'}</span></div>${chart({label:`${NAME[x.r]}, ${s.name}, km by day of the season`,xmax:len,ymax,start:Math.max(0,done),xt:[[0,shortDate(a)],[Math.round(len*.72),shortDate(iso(day(a)+Math.round(len*.72)))]],series:[{pts:x.pc,color:'#8a97a5'},{pts:x.cc,color:color(x.r),main:1}],tip:i=>[`Day ${i+1}, ${shortDate(iso(day(a)+i))}`,x.cc[i]?`${y}: ${f0(x.cc[i][1])} km`:'',x.pc[i]?`${y-1}: ${f0(x.pc[i][1])} km`:''].filter(Boolean).join('\n')})}</div>`).join('')}</div><p class="note">Grey line: same dates in ${y-1}.</p>
  <table class="cmp" style="margin-top:14px"><thead><tr><th></th><th class="n">${esc(s.name)}</th><th class="n">Same dates ${y-1}</th></tr></thead><tbody>${line('Km run',x=>f0(sum(x.c,km)),x=>f0(sum(x.p,km)))}${line('Km effort',x=>f0(sum(x.c,effort)),x=>f0(sum(x.p,effort)))}${line('Km a week',x=>wk(x.c,done+1),x=>wk(x.p,len+1))}${line('Runs',x=>x.c.length,x=>x.p.length)}</tbody></table></section>`}).join('')}`}

/* ---- shell ---- */
function render(){
 const [p,arg]=location.hash.slice(1).split('/'),y=recapYear(),page={activities:pageActivities,seasons:pageSeasons,year:()=>pageYear(+arg||y)}[p]?p:'now';
 CHARTS=[];tip();
 document.getElementById('nav').innerHTML=[['now','Now'],['activities','Activities'],['year/'+y,y+'<span class="only-l"> Wrapped</span>'],['seasons','Seasons']].map(([k,t])=>`<a href="#${k}" ${k.split('/')[0]===page?'aria-current="page"':''}>${t}</a>`).join('');
 document.getElementById('main').innerHTML={now:pageNow,activities:pageActivities,seasons:pageSeasons,year:()=>pageYear(+arg||y)}[page]();
 drawCharts()}
const keepFocus=(sel)=>{render();document.querySelector(sel)?.focus({preventScroll:true})};
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;const d=b.dataset;
 if(d.set){if(d.set==='who'){S.f.who=d.val;S.shown=50}else S[d.set]=d.val;keepFocus(`[data-set="${d.set}"][data-val="${d.val}"]`)}
 else if(d.sort){S.sort=[d.sort,S.sort[0]===d.sort?-S.sort[1]:['who','type','pace'].includes(d.sort)?1:-1];keepFocus(`[data-sort="${d.sort}"]`)}
 else if(d.types){S.f.types={all:null,runs:new Set(D.activities.filter(isRun).map(a=>a.type)),none:new Set()}[d.types];S.shown=50;keepFocus(`[data-types="${d.types}"]`)}
 else if('more' in d){S.shown+=100;keepFocus('[data-more]')}});
document.addEventListener('toggle',e=>{if(e.target.matches?.('.pick'))S.pick=e.target.open},true);
document.addEventListener('click',e=>{const p=document.querySelector('.pick[open]');if(p&&e.target.isConnected&&!p.contains(e.target))p.open=false});
document.addEventListener('keydown',e=>{const p=document.querySelector('.pick[open]');if(e.key==='Escape'&&p){p.open=false;p.querySelector('summary').focus()}});
document.addEventListener('change',e=>{const t=e.target.dataset.type;if(!t)return;const all=new Set(D.activities.map(a=>a.type)),c=S.f.types?new Set(S.f.types):new Set(all);if(e.target.checked)c.add(t);else c.delete(t);S.f.types=c.size===all.size?null:c;S.shown=50;keepFocus(`[data-type="${t}"]`)});
document.addEventListener('change',e=>{const k=e.target.dataset.filter;if(!k)return;if(k==='sort')S.sort=[e.target.value,['type','pace'].includes(e.target.value)?1:-1];else S.f[k]=e.target.value;S.shown=50;keepFocus(`[data-filter="${k}"]`)});
document.addEventListener('pointermove',e=>{if(e.target.closest?.('.chart'))return;const m=e.target.closest?.('[data-tip]');tip(m?.dataset.tip,e.clientX,e.clientY)});
document.addEventListener('focusin',e=>{if(e.target.matches('[data-rove]:focus-visible'))rove(e.target,e.target._i||0)});
document.addEventListener('focusout',e=>{if(e.target.matches('[data-rove]')){e.target.querySelectorAll('.on').forEach(m=>m.classList.remove('on'));tip()}});
document.addEventListener('keydown',e=>{if(!e.target.matches('[data-rove]'))return;const w=+e.target.dataset.rove||1,k={ArrowLeft:-w,ArrowRight:w,...(w>1?{ArrowUp:-1,ArrowDown:1}:{})}[e.key];if(k){e.preventDefault();rove(e.target,(e.target._i||0)+k)}});
let width=innerWidth;addEventListener('resize',()=>{if(D&&innerWidth!==width){width=innerWidth;render()}});
addEventListener('hashchange',()=>{if(D){render();scrollTo(0,0)}});
fetch('data.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()}).then(d=>{
 d.activities=d.activities.map(a=>({...a,date:a.start.slice(0,10),km:a.m/1000,min:a.s/60}));
 D=d;R=d.runners.map(r=>r.key);NAME=Object.fromEntries(d.runners.map(r=>[r.key,r.name]));
 const now=new Date(),p=new URLSearchParams(location.search).get('today');
 TODAY=/^\d{4}-\d\d-\d\d$/.test(p)?p:`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`;
 document.getElementById('synced').textContent='Updated '+stamp(d.generated_at);
 render()}).catch(e=>{console.error(e);document.getElementById('main').innerHTML='<h1>Could not load the data</h1><p class="muted">Reload the page. If it keeps failing, the last sync may have gone wrong.</p>'});
