(async()=>{
const TOKEN=document.querySelector('meta[name="ss-token"]').content;
const PID=new URLSearchParams(location.search).get('id')||'sample-KGS';
const H={headers:{'X-SS-Token':TOKEN}};
const D=await (await fetch('/api/pitch?id='+encodeURIComponent(PID),H)).json();
const AU=f=>`/api/pitch/audio?id=${encodeURIComponent(PID)}&f=${f}`;
const M=D.meta,WHO=D.analyst||'mia';
const S=D.slides;
const NAMES={mia:"Mia",ava:"Ava",rosa:"Rosa",quinn:"Quinn",theo:"Theo"};
const $=x=>document.getElementById(x),log=$('log'),dots=$('dots'),cap=$('cap');
let i=0,sound=true,tok=0;
dots.innerHTML=S.map(()=>'<i></i>').join('');
function say(who,txt,me){const d=document.createElement('div');if(me)d.className='me';const b=document.createElement('b');b.textContent=who+' ';d.append(b,txt);log.append(d);log.scrollTop=log.scrollHeight}

/* ---------- 3D room ---------- */
const stage=$('stage'),cv=$('cv');let R=null,scene,cam,boardTex,boardCv,speaking=null,yaw=0,pitch=.03,tyaw=0,tpitch=.03,fov=60,tfov=60,focus=true;const ppl={};
const reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;
function wrap(c,t,x,y,w,lh){const ws=t.split(' ');let l='';for(const wd of ws){const tt=l?l+' '+wd:wd;if(c.measureText(tt).width>w&&l){c.fillText(l,x,y);y+=lh;l=wd}else l=tt}c.fillText(l,x,y);return y+lh}
const rr=(c,x,y,w,h,r)=>{c.beginPath();c.moveTo(x+r,y);c.arcTo(x+w,y,x+w,y+h,r);c.arcTo(x+w,y+h,x,y+h,r);c.arcTo(x,y+h,x,y,r);c.arcTo(x,y,x+w,y,r);c.closePath()};
function drawText(c,s,W,H){const G='#d4ad55',N='#0f1c3f',GR='#1f9d6b',RD='#d0473f',M='#5b6685';
 c.save();c.globalAlpha=.05;c.strokeStyle=N;c.lineWidth=1;for(let x=0;x<W;x+=40){c.beginPath();c.moveTo(x,86);c.lineTo(x,H);c.stroke()}for(let y=86;y<H;y+=40){c.beginPath();c.moveTo(0,y);c.lineTo(W,y);c.stroke()}c.restore();
 const LW=760;c.font='700 20px Inter, sans-serif';const ew=c.measureText(s.k||'').width+36;c.fillStyle='rgba(212,173,85,.16)';rr(c,70,120,ew,38,19);c.fill();c.fillStyle='#9a7726';c.fillText(s.k||'',88,146);
 c.fillStyle=N;c.font='800 52px Inter, sans-serif';let y=wrap(c,s.h,70,222,LW,62);
 c.fillStyle=G;c.fillRect(70,y-26,80,6);y+=22;c.font='400 29px Inter, sans-serif';
 for(const p of s.p){c.fillStyle=G;c.beginPath();c.arc(80,y-10,6,0,7);c.fill();c.fillStyle='#2c3756';y=wrap(c,p,102,y,LW-32,41)+14}
 const px=880,py=120,pw=W-px-70,ph=530;const g=c.createLinearGradient(px,py,px+pw,py+ph);g.addColorStop(0,'#14275a');g.addColorStop(1,'#0b1530');c.fillStyle=g;c.shadowColor='rgba(15,28,63,.3)';c.shadowBlur=30;c.shadowOffsetY=10;rr(c,px,py,pw,ph,26);c.fill();c.shadowColor='transparent';
 c.save();rr(c,px,py,pw,ph,26);c.clip();c.globalAlpha=.07;c.strokeStyle='#fff';for(let k=0;k<9;k++){c.beginPath();c.arc(px+pw+40,py-40,120+k*70,0,7);c.stroke()}c.restore();
 VIS[s.v]&&VIS[s.v](c,px+40,py+40,pw-80,ph-80,s);
 const n=s.t.length,gw=(W-140-(n-1)*22)/n,ty=H-205;s.t.forEach((t,k)=>{const x=70+k*(gw+22),hi=k==0;c.fillStyle=hi?N:'#fff';c.shadowColor='rgba(15,28,63,.14)';c.shadowBlur=22;c.shadowOffsetY=6;rr(c,x,ty,gw,124,20);c.fill();c.shadowColor='transparent';c.fillStyle=G;c.fillRect(x+28,ty+24,40,5);
  let fs=48;c.font=`800 ${fs}px Inter, sans-serif`;while(c.measureText(t[0]).width>gw-56&&fs>26){fs-=2;c.font=`800 ${fs}px Inter, sans-serif`}c.fillStyle=hi?'#fff':N;c.fillText(t[0],x+28,ty+80);c.fillStyle=hi?'#c9d1e6':M;c.font='500 24px Inter, sans-serif';c.fillText(t[1],x+28,ty+110)});
 c.fillStyle='#8a94ad';c.font='italic 400 21px Inter, sans-serif';c.fillText('Source: '+s.src,70,H-36)}
const SAMPLE_VD={nrr:{title:'One customer, two years',a:['Last year',100],b:['This year',118],caption:'+18%, no new customers',ring:{pct:.97,label:'renew each year'}},
 rpo:{title:'Signed work waiting to be billed',items:[['Last year',237,'#5a6c9c'],['This year',310,'#d4ad55'],['Revenue, 1 yr',214,'#1f9d6b']],caption:'$310M ÷ $214M ≈ 1.5 years of revenue'}};
const vdOf=s=>s.vd||(D.sample?SAMPLE_VD[s.v]:null)||{};
const money0=v=>'$'+(Math.abs(v)>=100?Math.round(v):(+v).toFixed(2).replace(/\.00$/,''));
const VIS={
 cover(c,x,y,w,h,s){const v=vdOf(s),lbl=(t,X,Y,col,f)=>{c.fillStyle=col;c.font=f;c.fillText(t,X,Y)};
  lbl(D.ticker,x,y+60,'#d4ad55','800 76px Inter, sans-serif');lbl(D.company,x,y+100,'#c9d1e6','500 26px Inter, sans-serif');
  const R=(M.rating||'').toUpperCase(),rc=R=='OUTPERFORM'?'#1f9d6b':R=='UNDERPERFORM'?'#d0473f':'#b08a2e';
  c.font='800 24px Inter, sans-serif';const bw=c.measureText(R).width+40;c.fillStyle=rc;rr(c,x+w-bw,y+22,bw,46,23);c.fill();c.fillStyle='#fff';c.fillText(R,x+w-bw+20,y+53);
  lbl('Where the price could go in 12 months',x,y+180,'#fff','700 26px Inter, sans-serif');
  const bear=v.bear??M.scenarios.bear.price,bull=v.bull??M.scenarios.bull.price,today=v.today??M.price,tgt=v.target??M.target;
  const lo=Math.min(bear,today)*0.85,hi=Math.max(bull,tgt)*1.06,X=q=>x+30+(q-lo)/(hi-lo)*(w-60),ly=y+320;
  const gr=c.createLinearGradient(X(bear),0,X(bull),0);gr.addColorStop(0,'#d0473f');gr.addColorStop(.45,'#d4ad55');gr.addColorStop(1,'#1f9d6b');c.fillStyle=gr;rr(c,X(bear),ly-6,X(bull)-X(bear),12,6);c.fill();
  c.fillStyle='#fff';c.beginPath();c.arc(X(today),ly,13,0,7);c.fill();c.fillStyle='#d4ad55';c.beginPath();c.arc(X(tgt),ly,16,0,7);c.fill();
  c.textAlign='center';[[bear,'Bear','#fff'],[today,'Today','#fff'],[tgt,'Target','#d4ad55'],[bull,'Bull','#fff']].forEach(([q,t,col])=>{lbl(money0(q),X(q),ly+50,col,'800 28px Inter, sans-serif');lbl(t,X(q),ly+78,'#9aa6c4','500 20px Inter, sans-serif')});
  c.strokeStyle='#d4ad55';c.lineWidth=4;c.setLineDash([8,8]);c.beginPath();c.moveTo(X(today),ly-22);c.quadraticCurveTo((X(today)+X(tgt))/2,ly-120,X(tgt)-4,ly-26);c.stroke();c.setLineDash([]);
  c.fillStyle='#d4ad55';c.beginPath();c.moveTo(X(tgt)-4,ly-20);c.lineTo(X(tgt)-16,ly-38);c.lineTo(X(tgt)+6,ly-38);c.fill();
  const up=tgt/today-1;lbl((up>=0?'+':'')+Math.round(up*100)+'%',(X(today)+X(tgt))/2,ly-82,'#d4ad55','800 30px Inter, sans-serif');c.textAlign='left';
  const wv=v.weighted??M.scenarios.weighted;if(wv)lbl('Weighted value of all 3 cases: '+money0(wv),x,y+h-10,'#9aa6c4','500 22px Inter, sans-serif')},
 nrr(c,x,y,w,h,s){const v=vdOf(s);c.fillStyle='#fff';c.font='700 26px Inter, sans-serif';c.fillText(v.title||'Before and after',x,y+30);
  const items=[[...(v.a||['Before',0]),'#5a6c9c'],[...(v.b||['After',0]),'#d4ad55']],mx=Math.max(1,...items.map(t=>+t[1])),base=y+h-70,bw=120;
  items.forEach(([t,val,col],k)=>{const bx=x+20+k*170,bh=val/mx*(h-170);const g=c.createLinearGradient(0,base-bh,0,base);g.addColorStop(0,col);g.addColorStop(1,col+'99');c.fillStyle=g;rr(c,bx,base-bh,bw,bh,12);c.fill();
   c.fillStyle='#fff';c.font='800 30px Inter, sans-serif';c.textAlign='center';c.fillText(String(v.fmt?v.fmt.replace('{}',val):val),bx+bw/2,base-bh-14);c.fillStyle='#9aa6c4';c.font='500 21px Inter, sans-serif';c.fillText(t,bx+bw/2,base+30);c.textAlign='left'});
  if(v.caption){c.fillStyle='#d4ad55';c.font='800 26px Inter, sans-serif';c.fillText(v.caption,x+20,base+70)}
  if(v.ring){const cx=x+w-110,cy=y+170,r=86;c.lineWidth=20;c.strokeStyle='rgba(255,255,255,.12)';c.beginPath();c.arc(cx,cy,r,0,7);c.stroke();c.strokeStyle='#1f9d6b';c.lineCap='round';c.beginPath();c.arc(cx,cy,r,-Math.PI/2,-Math.PI/2+Math.PI*2*Math.min(1,v.ring.pct));c.stroke();c.lineCap='butt';
   c.fillStyle='#fff';c.font='800 40px Inter, sans-serif';c.textAlign='center';c.fillText(Math.round(v.ring.pct*100)+'%',cx,cy+14);c.fillStyle='#9aa6c4';c.font='500 21px Inter, sans-serif';c.fillText(v.ring.label||'',cx,cy+r+48);c.textAlign='left'}},
 rpo(c,x,y,w,h,s){const v=vdOf(s);c.fillStyle='#fff';c.font='700 26px Inter, sans-serif';c.fillText(v.title||'',x,y+30);
  const items=v.items||[],mx=v.max||Math.max(1,...items.map(t=>+t[1]))*1.1,bx=x+175,bw=w-185;const cols=['#5a6c9c','#d4ad55','#1f9d6b','#7fb2f0'];
  items.forEach(([t,val,col],k)=>{const yy=y+90+k*92,ww=val/mx*bw;c.fillStyle='#9aa6c4';c.font='500 21px Inter, sans-serif';c.fillText(t,x,yy+30);c.fillStyle=col||cols[k%4];rr(c,bx,yy,Math.max(ww,8),44,10);c.fill();c.fillStyle='#fff';c.font='800 26px Inter, sans-serif';c.fillText(v.fmt?v.fmt.replace('{}',val):'$'+val+'M',bx+Math.max(ww,8)+14,yy+31)});
  if(v.caption){c.fillStyle='#d4ad55';c.font='800 30px Inter, sans-serif';c.fillText(v.caption,x,y+h-20)}},
 risk(c,x,y,w,h,s){const z=M.size,v=vdOf(s);c.fillStyle='#fff';c.font='700 26px Inter, sans-serif';c.fillText('What the bear case costs you',x,y+40);
  c.fillStyle='#d0473f';c.font='800 64px Inter, sans-serif';c.fillText('−$'+Math.abs(Math.round(z.bear_loss)).toLocaleString(),x,y+130);
  c.fillStyle='#9aa6c4';c.font='500 22px Inter, sans-serif';c.fillText(`at ${(z.pct*100).toFixed(1)}% ($${Math.round(z.dollars).toLocaleString()}) if it falls to $${M.scenarios.bear.price}`,x,y+170);
  (v.lines||['Small caps can fall 50% or more','Harder to sell quickly','Fewer analysts watching']).forEach((t,k)=>{const yy=y+250+k*56;c.fillStyle='#d4ad55';c.beginPath();c.arc(x+10,yy-8,7,0,7);c.fill();c.fillStyle='#dfe5f3';c.font='500 26px Inter, sans-serif';c.fillText(t,x+30,yy)})},
 rec(c,x,y,w,h,s){const R=(M.rating||'').toUpperCase(),rc=R=='OUTPERFORM'?'#1f9d6b':R=='UNDERPERFORM'?'#d0473f':'#b08a2e',z=M.size;
  c.save();c.translate(x+w-120,y+70);c.rotate(-.12);c.strokeStyle=rc;c.lineWidth=5;c.font='800 30px Inter, sans-serif';const bw=c.measureText(R).width+44;rr(c,-bw/2,-38,bw,76,12);c.stroke();c.fillStyle=rc;c.textAlign='center';c.fillText(R,0,11);c.restore();
  c.fillStyle='#fff';c.font='700 26px Inter, sans-serif';c.fillText('Proposed size',x,y+40);
  const mw=w-300,my=y+80;c.fillStyle='rgba(255,255,255,.1)';rr(c,x,my,mw,30,15);c.fill();c.fillStyle='#d4ad55';rr(c,x,my,mw*Math.min(1,z.pct/z.cap),30,15);c.fill();c.fillStyle='#fff';c.font='800 30px Inter, sans-serif';c.fillText((z.pct*100).toFixed(1)+'%',x,my+72);c.fillStyle='#9aa6c4';c.font='500 22px Inter, sans-serif';c.fillText(`of a ${(z.cap*100).toFixed(0)}% cap · $${Math.round(z.dollars).toLocaleString()}`,x+90,my+70);
  c.fillStyle='#fff';c.font='700 26px Inter, sans-serif';c.fillText('Sell or review if',x,y+232);
  M.sell_if.slice(0,3).forEach((t,k)=>{const yy=y+272+k*46;c.strokeStyle='#d0473f';c.lineWidth=3;rr(c,x,yy-24,28,28,6);c.stroke();c.fillStyle='#dfe5f3';c.font='500 24px Inter, sans-serif';c.fillText(t.length>46?t.slice(0,44)+'…':t,x+44,yy)});
  [['Add','#1f9d6b'],['Watch','#d4ad55'],['Pass','#d0473f']].forEach(([t,col],k)=>{const bx=x+k*150,by=y+h-36;c.fillStyle=col;rr(c,bx,by,132,46,23);c.fill();c.fillStyle='#fff';c.font='800 24px Inter, sans-serif';c.textAlign='center';c.fillText(t,bx+66,by+31);c.textAlign='left'});
  c.fillStyle='#9aa6c4';c.font='500 21px Inter, sans-serif';c.fillText('Your call',x+460,y+h-5)}};
VIS.bars=VIS.nrr;VIS.ring=VIS.nrr;VIS.hbars=VIS.rpo;
function drawBoard(){const c=boardCv.getContext('2d'),s=S[i],W=1600,H=900;c.setTransform(1.6,0,0,1.6,0,0);
 const g=c.createLinearGradient(0,0,0,H);g.addColorStop(0,'#ffffff');g.addColorStop(1,'#eef1f7');c.fillStyle=g;c.fillRect(0,0,W,H);
 c.fillStyle='#0f1c3f';c.fillRect(0,0,W,86);c.fillStyle='#d4ad55';c.font='700 30px Inter, sans-serif';c.fillText('SWIFT & STEADY CAPITAL',70,56);
 c.fillStyle='#cfd6ea';c.font='500 28px Inter, sans-serif';c.textAlign='right';c.fillText(`Equity research · ${i+1} / ${S.length}`,W-70,56);c.textAlign='left';
 c.fillStyle='#0f1c3f';c.font='800 66px Inter, sans-serif';if(s.sheet){drawSheet(c,s,W,H);c.fillStyle='#d4ad55';c.fillRect(0,H-10,W*(i+1)/S.length,10);boardTex.needsUpdate=true;const sv=$('sv');if(sv){const x=sv.getContext('2d');x.clearRect(0,0,sv.width,sv.height);x.drawImage(boardCv,0,0,sv.width,sv.height)}return}
 drawText(c,s,W,H);
 c.fillStyle='#d4ad55';c.fillRect(0,H-10,W*(i+1)/S.length,10);boardTex.needsUpdate=true;const sv=$('sv');if(sv){const x=sv.getContext('2d');x.clearRect(0,0,sv.width,sv.height);x.drawImage(boardCv,0,0,sv.width,sv.height)}}
function drawSheet(c,s,W,H){const sh=s.sheet;c.fillStyle='#0f1c3f';c.font='800 50px Inter, sans-serif';c.fillText(s.h,70,160);
 // excel window
 const X=70,Y=200,WW=W-140,HH=H-300;c.fillStyle='#fff';c.strokeStyle='#c9cfdd';c.lineWidth=2;c.fillRect(X,Y,WW,HH);c.strokeRect(X,Y,WW,HH);
 c.fillStyle='#1d6f42';c.fillRect(X,Y,WW,40);c.fillStyle='#fff';c.font='600 24px Inter, sans-serif';c.fillText(D.ticker+' model.xlsx',X+16,Y+28);
 const n=sh.cols.length,num=k=>sh.rows.every(r=>!r[k]||/^[-+$]?[0-9.,]+[%xBMK]?$/.test(r[k].replace(/^[-+]?\$/,''))||/^\(.*\)$/.test(r[k])===false&&/^[-+$0-9.,%x]+$/.test(r[k]));
 let fs=30;c.font='700 24px Inter, sans-serif';const need=sh.cols.map((h,k)=>{let m=c.measureText(h).width;c.font=(k==1?'500 ':'600 ')+fs+'px Inter, sans-serif';for(const r of sh.rows)m=Math.max(m,c.measureText(r[k]||'').width);c.font='700 24px Inter, sans-serif';return m+40});
 const tot=need.reduce((a,b)=>a+b,0);if(tot>WW)fs=Math.max(19,Math.floor(fs*WW/tot));const sc=WW/need.reduce((a,b)=>a+b*(tot>WW?fs/30:1),0);const cw=need.map(w=>w*(tot>WW?fs/30:1)*sc);
 const colX=[X];for(let k=1;k<=n;k++)colX.push(colX[k-1]+cw[k-1]);const right=sh.cols.map((h,k)=>k>0&&num(k));
 let y=Y+40;c.fillStyle='#eef1f5';c.fillRect(X,y,WW,48);c.fillStyle='#4a5677';c.font='700 24px Inter, sans-serif';sh.cols.forEach((h,k)=>{c.textAlign=right[k]?'right':'left';c.fillText(h,right[k]?colX[k+1]-18:colX[k]+16,y+32)});
 y+=48;const rh=Math.min(70,(HH-40-48-56)/sh.rows.length);
 sh.rows.forEach((r,ri)=>{c.fillStyle=ri%2?'#fafbfc':'#fff';c.fillRect(X,y,WW,rh);c.strokeStyle='#e3e7f0';c.beginPath();c.moveTo(X,y+rh);c.lineTo(X+WW,y+rh);c.stroke();
  r.forEach((v,k)=>{const hl=sh.hl[0]==ri&&sh.hl[1]==k;if(hl){c.fillStyle='rgba(212,173,85,.25)';c.fillRect(colX[k]+2,y+2,colX[k+1]-colX[k]-4,rh-4);c.strokeStyle='#d4ad55';c.lineWidth=5;c.strokeRect(colX[k]+2,y+2,colX[k+1]-colX[k]-4,rh-4);c.lineWidth=2}
   const blue=right[k]&&/[0-9]/.test(v)&&!/%/.test(v)&&/A$/.test(sh.cols[k]);c.fillStyle=(k==0&&sh.cols[0]=='Row')?'#8a94ad':blue?'#1a4fd6':'#0f1c3f';c.font=(k==0?'600 ':right[k]?'600 ':'500 ')+fs+'px Inter, sans-serif';c.textAlign=right[k]?'right':'left';c.fillText(v,right[k]?colX[k+1]-18:colX[k]+16,y+rh/2+fs/3)});y+=rh});
 // tabs
 const ty=Y+HH-46;c.fillStyle='#eef1f5';c.fillRect(X,ty,WW,46);let tx=X+10;c.font='600 22px Inter, sans-serif';c.textAlign='left';
 sh.tabs.forEach((t,k)=>{const w=c.measureText(t).width+36;if(k==sh.on){c.fillStyle='#fff';c.fillRect(tx,ty,w,46);c.fillStyle='#1d6f42';c.fillRect(tx,ty+42,w,4)}c.fillStyle=k==sh.on?'#0f1c3f':'#5b6685';c.fillText(t,tx+18,ty+30);tx+=w+4});
 c.fillStyle='#5b6685';c.font='italic 400 24px Inter, sans-serif';c.textAlign='left';wrap(c,'Source: '+(sh.src||s.src),70,H-58,W-140,28)}
function tex(w,h,f,rep){const c=document.createElement('canvas');c.width=w;c.height=h;f(c.getContext('2d'),w,h);const t=new THREE.CanvasTexture(c);t.encoding=THREE.sRGBEncoding;t.anisotropy=8;if(rep){t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(rep[0],rep[1])}return t}
let seed=7;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
const woodT=()=>tex(2048,512,(c,w,h)=>{const g=c.createLinearGradient(0,0,0,h);g.addColorStop(0,'#5e3c27');g.addColorStop(.5,'#6a4630');g.addColorStop(1,'#573722');c.fillStyle=g;c.fillRect(0,0,w,h);for(let k=0;k<420;k++){c.strokeStyle=`rgba(${25+rnd()*40|0},${14+rnd()*18|0},8,${.05+rnd()*.16})`;c.lineWidth=.6+rnd()*2.6;const y=rnd()*h,ph=rnd()*9;c.beginPath();c.moveTo(0,y);for(let x=0;x<=w;x+=48)c.lineTo(x,y+Math.sin(x/170+ph)*5+Math.sin(x/37+k)*1.2);c.stroke()}for(let k=0;k<6;k++){const x=rnd()*w,y=rnd()*h;c.strokeStyle='rgba(30,16,8,.25)';for(let r=4;r<40;r+=5){c.beginPath();c.ellipse(x,y,r*3,r*.8,0,0,7);c.stroke()}}});
const fabricT=(base)=>tex(256,256,(c,w,h)=>{c.fillStyle=base;c.fillRect(0,0,w,h);for(let y=0;y<h;y+=2){c.fillStyle=`rgba(255,255,255,${y%4?.03:.0})`;c.fillRect(0,y,w,1)}for(let k=0;k<2500;k++){c.fillStyle=`rgba(0,0,0,${rnd()*.06})`;c.fillRect(rnd()*w,rnd()*h,1,1)}},[4,4]);
const carpetT=()=>tex(512,512,(c,w,h)=>{c.fillStyle='#1a2344';c.fillRect(0,0,w,h);for(let k=0;k<26000;k++){const v=rnd();c.fillStyle=`rgba(${v<.5?190:10},${v<.5?200:15},${v<.5?240:40},${rnd()*.06})`;c.fillRect(rnd()*w,rnd()*h,2,2)}c.strokeStyle='rgba(212,173,85,.06)';for(let x=0;x<w;x+=64){c.beginPath();c.moveTo(x,0);c.lineTo(x,h);c.stroke()}},[10,12]);
const slatT=()=>tex(1024,512,(c,w,h)=>{for(let x=0;x<w;x+=32){const g=c.createLinearGradient(x,0,x+26,0);g.addColorStop(0,'#5a3c28');g.addColorStop(.5,'#74503a');g.addColorStop(1,'#5a3c28');c.fillStyle=g;c.fillRect(x,0,26,h);c.fillStyle='#1c120b';c.fillRect(x+26,0,6,h)}for(let k=0;k<900;k++){c.fillStyle=`rgba(30,15,5,${rnd()*.12})`;c.fillRect(rnd()*w,rnd()*h,1,6+rnd()*20)}},[5,1]);
const cityT=()=>tex(4096,1280,(c,w,h)=>{const g=c.createLinearGradient(0,0,0,h);g.addColorStop(0,'#040817');g.addColorStop(.5,'#13214f');g.addColorStop(.78,'#4a3a66');g.addColorStop(.92,'#a8665a');g.addColorStop(1,'#d48a52');c.fillStyle=g;c.fillRect(0,0,w,h);
 for(let k=0;k<160;k++){c.fillStyle=`rgba(255,255,255,${.3+rnd()*.6})`;c.fillRect(rnd()*w,rnd()*h*.35,1.6,1.6)}
 c.fillStyle='rgba(255,240,210,.9)';c.beginPath();c.arc(w*.82,h*.16,26,0,7);c.fill();
 for(const L of [[.42,'#1d2a55',.18,10],[.62,'#121c3d',.3,13],[.5,'#0a1129',.5,16]]){let x=-20;while(x<w){const bw=60+rnd()*190,bh=h*(L[0]*.45+rnd()*L[0]);c.fillStyle=L[1];c.fillRect(x,h-bh,bw,bh);if(rnd()<.25){c.fillRect(x+bw/2-3,h-bh-40,6,40);c.fillStyle='#ff4040';c.fillRect(x+bw/2-3,h-bh-44,6,5);c.fillStyle=L[1]}
  for(let yy=h-bh+L[3];yy<h-8;yy+=L[3]+4)for(let xx=x+8;xx<x+bw-8;xx+=L[3])if(rnd()<L[2]){c.fillStyle=rnd()<.75?`rgba(255,${200+rnd()*40|0},${130+rnd()*60|0},.92)`:'rgba(190,220,255,.85)';c.fillRect(xx,yy,L[3]*.45,L[3]*.6)}x+=bw+3+rnd()*12}}
 const hz=c.createLinearGradient(0,h*.75,0,h);hz.addColorStop(0,'rgba(255,170,110,0)');hz.addColorStop(1,'rgba(255,170,110,.18)');c.fillStyle=hz;c.fillRect(0,h*.75,w,h*.25)});
const glowT=(col)=>tex(128,128,(c)=>{const g=c.createRadialGradient(64,64,0,64,64,64);g.addColorStop(0,col);g.addColorStop(1,'rgba(0,0,0,0)');c.fillStyle=g;c.fillRect(0,0,128,128)});
const chartT=()=>tex(512,320,(c,w,h)=>{c.fillStyle='#0b1228';c.fillRect(0,0,w,h);c.strokeStyle='#1d2a55';for(let y=40;y<h;y+=50){c.beginPath();c.moveTo(20,y);c.lineTo(w-20,y);c.stroke()}c.lineWidth=5;c.strokeStyle='#d4ad55';c.beginPath();let v=220;for(let x=20;x<=w-20;x+=12){v+=(rnd()-.56)*22;v=Math.max(50,Math.min(280,v));x==20?c.moveTo(x,v):c.lineTo(x,v)}c.stroke();c.strokeStyle='#8fa2d6';c.lineWidth=3;c.beginPath();v=230;for(let x=20;x<=w-20;x+=12){v+=(rnd()-.53)*14;x==20?c.moveTo(x,v):c.lineTo(x,v)}c.stroke();c.fillStyle='#fff';c.font='700 26px Inter, sans-serif';c.fillText('Fund vs SPY',24,32)});
function plate(name,on){return tex(256,96,(c)=>{c.fillStyle=on?'#d4ad55':'#f7f5ef';c.fillRect(0,0,256,96);c.strokeStyle=on?'#8a6a22':'#d8d2c2';c.lineWidth=4;c.strokeRect(2,2,252,92);c.fillStyle='#0f1c3f';c.font='700 40px Inter, sans-serif';c.textAlign='center';c.fillText(name,128,62)})}
function build(){
 R=new THREE.WebGLRenderer({canvas:cv,antialias:true});R.setPixelRatio(Math.min(devicePixelRatio,2));R.outputEncoding=THREE.sRGBEncoding;R.toneMapping=THREE.ACESFilmicToneMapping;R.toneMappingExposure=1.15;R.shadowMap.enabled=true;R.shadowMap.type=THREE.PCFSoftShadowMap;R.physicallyCorrectLights=false;
 scene=new THREE.Scene();scene.background=new THREE.Color('#0b1430');
 if(THREE.RoomEnvironment){const pm=new THREE.PMREMGenerator(R);scene.environment=pm.fromScene(new THREE.RoomEnvironment(),.04).texture}
 cam=new THREE.PerspectiveCamera(60,1,.05,60);cam.position.set(0,1.56,4.4);cam.rotation.order='YXZ';
 scene.add(new THREE.HemisphereLight('#b8c6ff','#3a2a1e',.32));
 const spot=(x,z,tx,tz,int,sh)=>{const sp=new THREE.SpotLight('#fff1dc',int,12,.62,1,1.3);sp.position.set(x,3.9,z);sp.target.position.set(tx,.78,tz);if(sh){sp.castShadow=true;sp.shadow.mapSize.set(2048,2048);sp.shadow.bias=-.0003;sp.shadow.radius=5;sp.shadow.camera.near=.5;sp.shadow.camera.far=8}scene.add(sp,sp.target)};
 spot(0,.2,0,-.6,1.05,1);spot(0,-2.6,0,-2.6,.55,0);spot(1.8,-3.6,2.45,-4.3,.6,0);
 const scr=new THREE.PointLight('#dfe7ff',.9,7,2);scr.position.set(0,2.2,-4.2);scene.add(scr);
 const city=new THREE.PointLight('#ff9e6a',.45,10,2);city.position.set(-4.5,1.3,-1);scene.add(city);
 const M=(c,o={})=>new THREE.MeshStandardMaterial(Object.assign({color:c,roughness:.75,metalness:0},o));
 const RB=(w,h,d,r)=>THREE.RoundedBoxGeometry?new THREE.RoundedBoxGeometry(w,h,d,3,r):new THREE.BoxGeometry(w,h,d);
 const add=(geo,m,x,y,z,o={})=>{const b=new THREE.Mesh(geo,m);b.position.set(x,y,z);if(o.cast)b.castShadow=true;if(o.recv!==false)b.receiveShadow=true;(o.p||scene).add(b);return b};
 const box=(w,h,d,m,x,y,z,o)=>add(new THREE.BoxGeometry(w,h,d),m,x,y,z,o);
 const glow=(col,s,x,y,z)=>{const sp=new THREE.Sprite(new THREE.SpriteMaterial({map:glowT(col),blending:THREE.AdditiveBlending,depthWrite:false,transparent:true}));sp.scale.set(s,s,1);sp.position.set(x,y,z);scene.add(sp);return sp};
 // shell
 const fl=box(10,.1,12,M('#ffffff',{map:carpetT(),roughness:.97}),0,-.05,0);{const L=new THREE.TextureLoader(),T=(f,srgb)=>{const t=L.load('/static/three/'+f);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(5,6);t.anisotropy=8;if(srgb)t.encoding=THREE.sRGBEncoding;return t};fl.material=new THREE.MeshStandardMaterial({map:T('hardwood2_diffuse.jpg',1),roughnessMap:T('hardwood2_roughness.jpg'),bumpMap:T('hardwood2_bump.jpg'),bumpScale:.012,color:'#6e625a',roughness:1,metalness:0});const rug=new THREE.Mesh(new THREE.PlaneGeometry(3.4,7.2),M('#ffffff',{map:carpetT(),roughness:.97}));rug.rotation.x=-Math.PI/2;rug.position.set(0,.002,-.7);rug.receiveShadow=true;scene.add(rug)}
 box(10,4,.1,M('#1a2752',{roughness:.9}),0,2,-5.05);
 box(5.9,3.96,.04,M('#ffffff',{map:slatT(),roughness:.65}),0,1.98,-5);
 box(.1,4,12,M('#1b2852',{roughness:.9}),5,2,0);box(10,.1,12,M('#131d40'),0,4,0);box(10,4,.1,M('#1b2852'),0,2,6);
 box(10,.12,.06,M('#2a3766'),0,.06,-4.98);box(.06,.12,12,M('#2a3766'),4.97,.06,0);
 // ceiling: recessed downlights + cove
 for(const z of [-3.6,-2,-.4,1.2,2.8])for(const x of [-2,2]){add(new THREE.CylinderGeometry(.09,.09,.02,24),M('#fff',{emissive:'#fff4e0',emissiveIntensity:1.5}),x,3.94,z,{recv:false})}
 for(const z of [-3.2,-1,1.2])add(RB(1.4,.03,.5,.01),M('#fff',{emissive:'#fff3dd',emissiveIntensity:1.1}),0,3.94,z,{recv:false});
 // left glass wall with city
 const cty=new THREE.Mesh(new THREE.PlaneGeometry(22,7.5),new THREE.MeshBasicMaterial({map:cityT()}));cty.position.set(-9,2.1,0);cty.rotation.y=Math.PI/2;scene.add(cty);
 const gl=new THREE.Mesh(new THREE.PlaneGeometry(12,4),new THREE.MeshStandardMaterial({color:'#8fb0ff',transparent:true,opacity:.07,roughness:.05,metalness:.9}));gl.position.set(-4.96,2,0);gl.rotation.y=Math.PI/2;scene.add(gl);
 for(let z=-5;z<=6;z+=1.6)box(.08,4,.08,M('#0b1228',{metalness:.7,roughness:.35}),-4.97,2,z);
 box(.12,.14,12,M('#0b1228',{metalness:.5}),-4.97,.07,0);box(.12,.14,12,M('#0b1228',{metalness:.5}),-4.97,3.93,0);box(.12,.05,12,M('#0b1228',{metalness:.5}),-4.97,1.05,0);
 // right wall: logo, sconces, clock, credenza
 const logoT=tex(512,512,(c)=>{c.fillStyle='#0f1c3f';rr(c,0,0,512,512,110);c.fill();c.lineCap='round';c.lineJoin='round';c.lineWidth=30;c.strokeStyle='#fff';c.beginPath();c.moveTo(94,393);c.bezierCurveTo(205,376,299,299,410,128);c.stroke();c.strokeStyle='#d4ad55';c.beginPath();[[94,333],[162,256],[205,299],[273,196],[316,230],[410,128]].forEach((p,k)=>k?c.lineTo(...p):c.moveTo(...p));c.stroke();c.fillStyle='#d4ad55';c.beginPath();c.arc(410,128,34,0,7);c.fill()});
 const lg=new THREE.Mesh(new THREE.PlaneGeometry(1.1,1.1),M('#fff',{map:logoT,roughness:.35,metalness:.25}));lg.position.set(4.94,2.4,-.8);lg.rotation.y=-Math.PI/2;scene.add(lg);
 const word=tex(1024,160,(c)=>{c.fillStyle='#d4ad55';c.font='800 92px Inter, sans-serif';c.textAlign='center';c.fillText('SWIFT & STEADY',512,110)});
 const wd=new THREE.Mesh(new THREE.PlaneGeometry(2,.31),new THREE.MeshStandardMaterial({map:word,transparent:true,metalness:.6,roughness:.3}));wd.position.set(4.94,1.62,-.8);wd.rotation.y=-Math.PI/2;scene.add(wd);
 for(const z of [-2.4,.8]){add(new THREE.CylinderGeometry(.09,.06,.28,20),M('#f6ecd4',{emissive:'#ffd9a0',emissiveIntensity:.9}),4.88,2.5,z,{recv:false});glow('rgba(255,214,150,.55)',1.2,4.8,2.5,z)}
 const clk=tex(256,256,(c)=>{c.fillStyle='#f4f1ea';c.beginPath();c.arc(128,128,124,0,7);c.fill();c.strokeStyle='#0f1c3f';c.lineWidth=8;c.stroke();for(let k=0;k<12;k++){c.save();c.translate(128,128);c.rotate(k*Math.PI/6);c.fillStyle='#0f1c3f';c.fillRect(-3,-112,6,18);c.restore()}c.lineCap='round';c.lineWidth=8;c.beginPath();c.moveTo(128,128);c.lineTo(128+55*Math.cos(-.9),128+55*Math.sin(-.9));c.stroke();c.lineWidth=5;c.beginPath();c.moveTo(128,128);c.lineTo(128,40);c.stroke();c.strokeStyle='#d4ad55';c.lineWidth=2;c.beginPath();c.moveTo(128,128);c.lineTo(190,170);c.stroke()});
 const ck=new THREE.Mesh(new THREE.CircleGeometry(.28,48),M('#fff',{map:clk,roughness:.4}));ck.position.set(4.94,2.6,2.6);ck.rotation.y=-Math.PI/2;scene.add(ck);
 // credenzas by the screen
 const credM=M('#ffffff',{map:woodT(),roughness:.4});
 for(const sx of [-1,1]){const x=sx*3.75;add(RB(1.9,.78,.5,.02),credM,x,.39,-4.7,{cast:true});add(new THREE.BoxGeometry(1.92,.03,.52),M('#0f1c3f',{roughness:.3,metalness:.4}),x,.79,-4.7);
  for(let k=0;k<7;k++){const h=.22+rnd()*.08;const bk=add(new THREE.BoxGeometry(.045,h,.17),M(['#0f1c3f','#7a2a2a','#d4ad55','#2f4b3a','#e9e4da'][k%5],{roughness:.7}),x-.75+k*.055,.8+h/2,-4.7,{cast:true})}
  if(sx<0){const mon=add(RB(.62,.38,.03,.01),M('#0a0f1e',{metalness:.5,roughness:.3}),x+.35,1.12,-4.8,{cast:true});const mc=new THREE.Mesh(new THREE.PlaneGeometry(.58,.34),new THREE.MeshBasicMaterial({map:chartT(),toneMapped:false}));mc.position.set(x+.35,1.12,-4.782);scene.add(mc);add(new THREE.CylinderGeometry(.015,.015,.12,10),M('#8b93a8',{metalness:.9}),x+.35,.86,-4.82)}
  else{add(new THREE.CylinderGeometry(.05,.07,.16,20),M('#d4ad55',{metalness:.95,roughness:.2}),x+.3,.88,-4.7,{cast:true});add(new THREE.CylinderGeometry(.11,.05,.22,24,1,true),M('#d4ad55',{metalness:.95,roughness:.2,side:THREE.DoubleSide}),x+.3,1.07,-4.7,{cast:true});add(new THREE.BoxGeometry(.2,.04,.14),M('#0f1c3f'),x+.3,.81,-4.7)}}
 // plants
 const plant=(x,z,s)=>{add(new THREE.CylinderGeometry(.26*s,.2*s,.56*s,28),M('#e9e4da',{roughness:.5}),x,.28*s,z,{cast:true});add(new THREE.CylinderGeometry(.24*s,.24*s,.02,28),M('#3a2a1e'),x,.55*s,z);
  for(let k=0;k<22;k++){const a=rnd()*Math.PI*2,r=rnd()*.25*s,h=.6*s+rnd()*1.1*s;const lf=add(new THREE.SphereGeometry(.09*s,8,6),M(['#2f6b45','#3b7d52','#25583a'][k%3],{roughness:.7}),x+Math.cos(a)*r,h,z+Math.sin(a)*r,{cast:true});lf.scale.set(1.6,.35,.8);lf.rotation.set(rnd(),a,rnd()-.5)}
  add(new THREE.CylinderGeometry(.015,.02,1.1*s,6),M('#4a3a22'),x,.55*s+.5*s,z)};
 plant(4.35,-4.35,1);plant(-4.35,3.6,1.1);plant(4.35,4.6,.9);
 // screen
 add(RB(5.4,3.12,.12,.06),M('#0a0f1e',{roughness:.2,metalness:.7}),0,2.3,-4.9,{cast:true});
 boardCv=document.createElement('canvas');boardCv.width=2560;boardCv.height=1440;boardTex=new THREE.CanvasTexture(boardCv);boardTex.encoding=THREE.sRGBEncoding;boardTex.anisotropy=8;
 const bp=new THREE.Mesh(new THREE.PlaneGeometry(5.2,2.925),new THREE.MeshBasicMaterial({map:boardTex,toneMapped:false}));bp.position.set(0,2.3,-4.83);scene.add(bp);
 const sg=glow('rgba(190,210,255,.18)',7.5,0,2.3,-4.95);
 // table
 const wood=M('#ffffff',{map:woodT(),roughness:.32,metalness:.05});
 add(RB(1.9,.07,5.6,.03),wood,0,.77,-.7,{cast:true});
 add(new THREE.BoxGeometry(.05,.005,5.5),M('#d4ad55',{metalness:.95,roughness:.25}),0,.806,-.7);
 for(const z of [-2.6,1.2]){add(new THREE.CylinderGeometry(.1,.16,.72,24),M('#1a1f2e',{metalness:.8,roughness:.3}),0,.37,z,{cast:true});add(new THREE.CylinderGeometry(.45,.45,.03,32),M('#1a1f2e',{metalness:.8,roughness:.3}),0,.015,z)}
 // chairs + props
 const chairM=new THREE.MeshStandardMaterial({color:'#ffffff',map:fabricT('#151d38'),roughness:.85}),metal=M('#9aa2b6',{metalness:.95,roughness:.22});
 const chair=(x,z,ry)=>{const g=new THREE.Group();g.position.set(x,0,z);g.rotation.y=ry;scene.add(g);add(RB(.56,.1,.54,.045),chairM,0,.47,0,{cast:true,p:g});add(RB(.54,.7,.09,.045),chairM,0,.88,-.28,{cast:true,p:g});for(const sx of [-.29,.29]){add(RB(.05,.04,.36,.015),metal,sx,.66,-.02,{cast:true,p:g});add(new THREE.CylinderGeometry(.012,.012,.16,8),metal,sx,.58,-.12,{p:g})}add(new THREE.CylinderGeometry(.03,.03,.4,10),metal,0,.24,0,{p:g});for(let k=0;k<5;k++){const a=add(new THREE.BoxGeometry(.04,.03,.32),metal,Math.sin(k*1.256)*.16,.045,Math.cos(k*1.256)*.16,{p:g});a.rotation.y=k*1.256;add(new THREE.SphereGeometry(.025,8,6),M('#111'),Math.sin(k*1.256)*.31,.025,Math.cos(k*1.256)*.31,{p:g})}};
 const glass=new THREE.MeshStandardMaterial({color:'#d8e8ff',transparent:true,opacity:.28,roughness:.04,metalness:.2});const water=new THREE.MeshStandardMaterial({color:'#a8c8ff',transparent:true,opacity:.35,roughness:.1});
 const cup=(x,z)=>{add(new THREE.CylinderGeometry(.04,.032,.09,24),M('#f4f1ea',{roughness:.3}),x,.85,z,{cast:true});const h=add(new THREE.TorusGeometry(.022,.007,8,16,Math.PI),M('#f4f1ea',{roughness:.3}),x+.04,.855,z);h.rotation.z=-Math.PI/2;add(new THREE.CylinderGeometry(.075,.075,.008,24),M('#f4f1ea',{roughness:.3}),x,.807,z);add(new THREE.CircleGeometry(.034,20),M('#3a2212',{roughness:.2}),x,.89,z).rotation.x=-Math.PI/2};
 const wglass=(x,z)=>{add(new THREE.CylinderGeometry(.036,.03,.13,24,1,true),glass,x,.87,z);add(new THREE.CylinderGeometry(.032,.028,.08,24),water,x,.845,z)};
 const laptop=(x,z,ry)=>{const g=new THREE.Group();g.position.set(x,.81,z);g.rotation.y=ry;scene.add(g);add(RB(.34,.015,.23,.006),M('#b8bec9',{metalness:.85,roughness:.3}),0,0,0,{cast:true,p:g});const lid=new THREE.Group();lid.position.set(0,.008,-.115);lid.rotation.x=-.32;g.add(lid);add(RB(.34,.22,.01,.006),M('#b8bec9',{metalness:.85,roughness:.3}),0,.11,0,{cast:true,p:lid});const scn=new THREE.Mesh(new THREE.PlaneGeometry(.31,.19),new THREE.MeshBasicMaterial({map:chartT(),toneMapped:false}));scn.position.set(0,.11,.006);lid.add(scn)};
 // people
 const mk=(key,o)=>{const g=new THREE.Group();g.position.set(o.x,0,o.z);scene.add(g);g.lookAt(o.fx,0,o.fz);if(o.ry)g.rotation.y+=o.ry;
  const suit=new THREE.MeshStandardMaterial({color:'#ffffff',map:fabricT(o.suit),roughness:.78}),skin=new THREE.MeshStandardMaterial({color:o.skin,roughness:.48}),hairM=M(o.hair,{roughness:.55}),shirt=M(o.shirt||'#f4f4f6',{roughness:.55}),dark=M('#141414',{roughness:.3}),white=M('#f8f8f8',{roughness:.2});
  const base=o.stand?.98:.5;
  if(o.stand){for(const sx of [-.1,.1]){add(new THREE.CylinderGeometry(.078,.066,.92,18),M(o.pants||'#262b3d',{roughness:.8}),sx,.47,0,{cast:true,p:g});add(RB(.12,.08,.27,.035),M('#1a1210',{roughness:.3}),sx,.04,.05,{cast:true,p:g})}}
  else{for(const sx of [-.1,.1]){const th=add(new THREE.CylinderGeometry(.085,.078,.44,18),M(o.pants||'#262b3d',{roughness:.8}),sx,.54,.18,{cast:true,p:g});th.rotation.x=Math.PI/2}}
  const prof=[[0,0],[.17,0],[.19,.12],[.195,.28],[.24,.46],[.27,.55],[.25,.6],[.14,.65],[.07,.67],[0,.67]].map(p=>new THREE.Vector2(p[0],p[1]));
  const tor=add(new THREE.LatheGeometry(prof,40),suit,0,base,0,{cast:true,p:g});tor.scale.set(1.12,1,.72);
  const v=add(new THREE.CircleGeometry(.075,3),shirt,0,base+.55,.14,{p:g});v.rotation.z=-Math.PI/2;v.scale.set(1.05,.8,1);
  for(const sx of [-1,1]){const lp=add(new THREE.BoxGeometry(.05,.2,.012),suit,sx*.05,base+.52,.142,{p:g});lp.rotation.z=sx*.35}
  for(const sx of [-1,1]){const cl=add(new THREE.BoxGeometry(.045,.035,.006),shirt,sx*.035,base+.61,.13,{p:g});cl.rotation.z=sx*.6}for(const by of [.3,.38])add(new THREE.SphereGeometry(.009,10,8),M('#141414',{roughness:.3}),0,base+by,.155,{p:g});add(new THREE.BoxGeometry(.04,.018,.006),M('#d4ad55',{roughness:.5}),-.11,base+.5,.13,{p:g}).rotation.z=.1;
  if(o.tie){add(new THREE.BoxGeometry(.036,.22,.008),M(o.tie,{roughness:.4}),0,base+.45,.146,{p:g});add(new THREE.BoxGeometry(.04,.03,.012),M(o.tie,{roughness:.4}),0,base+.57,.146,{p:g})}
  add(new THREE.CylinderGeometry(.052,.058,.11,18),skin,0,base+.71,0,{p:g});
  const head=new THREE.Group();head.position.set(0,base+.87,0);g.add(head);
  const hd=add(new THREE.SphereGeometry(.13,48,36),skin,0,0,0,{cast:true,p:head});hd.scale.set(.9,1.14,1);
  const jaw=add(new THREE.SphereGeometry(.1,32,20),skin,0,-.07,.025,{p:head});jaw.scale.set(.95,.75,1);
  const eyes=[],lids=[];for(const sx of [-.043,.043]){add(new THREE.SphereGeometry(.019,16,12),white,sx,.02,.106,{p:head});eyes.push(add(new THREE.SphereGeometry(.0105,16,12),M(o.eye||'#3a2615',{roughness:.15}),sx,.02,.122,{p:head}));add(new THREE.SphereGeometry(.005,10,8),M('#050505',{roughness:.1}),sx,.02,.131,{p:head});add(new THREE.SphereGeometry(.0018,6,6),new THREE.MeshBasicMaterial({color:'#ffffff'}),sx+.003,.024,.1335,{p:head});const lash=add(new THREE.TorusGeometry(.019,.0022,6,16,Math.PI),M('#1a1210',{roughness:.6}),sx,.021,.112,{p:head});lash.rotation.x=-.35;const ck=add(new THREE.SphereGeometry(.03,16,12),new THREE.MeshStandardMaterial({color:o.skin,roughness:.5,emissive:'#7a2a20',emissiveIntensity:.06}),sx*1.15,-.028,.085,{p:head});ck.scale.set(1,.7,.6);
   const lid=add(new THREE.SphereGeometry(.021,16,12,0,Math.PI*2,0,Math.PI/2),skin,sx,.021,.106,{p:head});lid.scale.y=.25;lids.push(lid);
   const br=add(new THREE.BoxGeometry(.04,.008,.012),hairM,sx,.05,.121,{p:head});br.rotation.z=sx>0?-.12:.12}
  const nose=add(new THREE.SphereGeometry(.018,12,10),skin,0,-.012,.128,{p:head});nose.scale.set(.85,1.3,1);
  const mouth=new THREE.Group();mouth.position.set(0,-.062,.117);head.add(mouth);
  const inner=add(new THREE.SphereGeometry(.02,20,12),M('#2a0c0c',{roughness:.6}),0,0,-.004,{p:mouth});inner.scale.set(1.45,.3,.45);const teeth=add(new THREE.BoxGeometry(.03,.006,.006),M('#f3efe6',{roughness:.3}),0,.006,-.001,{p:mouth});
  const ul=add(new THREE.CylinderGeometry(.0085,.0085,.046,14),M(o.lip||'#a0544c',{roughness:.4}),0,.006,0,{p:mouth});ul.rotation.z=Math.PI/2;
  const ll=add(new THREE.CylinderGeometry(.0095,.0095,.042,14),M(o.lip||'#a0544c',{roughness:.4}),0,-.006,0,{p:mouth});ll.rotation.z=Math.PI/2;
  for(const sx of [-.118,.118]){const ear=add(new THREE.SphereGeometry(.026,12,10),skin,sx,0,-.005,{p:head});ear.scale.set(.45,1,.8)}
  const cap=add(new THREE.SphereGeometry(.142,40,24,0,Math.PI*2,0,Math.PI*.56),hairM,0,.025,-.012,{cast:true,p:head});cap.scale.set(.98,1.05,1.06);cap.rotation.x=-.2;
  if(o.style=='long'){const b=add(new THREE.CylinderGeometry(.135,.115,.3,32,1,true,Math.PI*.62,Math.PI*1.76),hairM,0,-.1,-.02,{cast:true,p:head});b.material=hairM.clone();b.material.side=THREE.DoubleSide;for(const sx of [-1,1]){const st=add(new THREE.BoxGeometry(.03,.22,.07),hairM,sx*.12,-.06,.03,{p:head})}}
  if(o.style=='bun'){add(new THREE.SphereGeometry(.065,20,16),hairM,0,.1,-.13,{cast:true,p:head});add(new THREE.TorusGeometry(.04,.01,8,20),M('#d4ad55',{metalness:.8}),0,.075,-.1,{p:head}).rotation.x=1}
  if(o.style=='curly')for(let k=0;k<22;k++){const a=k/22*Math.PI*2;const cs=add(new THREE.SphereGeometry(.04,12,10),hairM,Math.cos(a)*.115,.065+Math.sin(k*2.3)*.03,Math.sin(a)*.1-.025,{p:head})}
  if(o.style=='short'){const fr=add(new THREE.BoxGeometry(.2,.035,.06),hairM,0,.105,.06,{p:head});fr.rotation.x=-.4}
  if(o.beard){const bd=add(new THREE.SphereGeometry(.098,24,16,0,Math.PI*2,Math.PI*.45,Math.PI*.55),hairM,0,-.06,.02,{p:head});bd.scale.set(.98,.9,1.04)}
  if(o.glasses){const fm=M('#141414',{metalness:.4,roughness:.3});for(const sx of [-.044,.044]){add(new THREE.TorusGeometry(.027,.0045,8,24),fm,sx,.02,.128,{p:head});const ln=add(new THREE.CircleGeometry(.025,20),glass,sx,.02,.128,{p:head})}add(new THREE.BoxGeometry(.03,.005,.005),fm,0,.026,.13,{p:head});for(const sx of [-1,1]){const t=add(new THREE.BoxGeometry(.004,.004,.11),fm,sx*.07,.025,.075,{p:head})}}
  if(o.earring)for(const sx of [-.12,.12])add(new THREE.SphereGeometry(.007,8,6),M('#d4ad55',{metalness:.9,roughness:.2}),sx,-.03,0,{p:head});
  // arms with hands
  const hand=(p)=>{const h=new THREE.Group();h.position.y=-.29;p.add(h);const palm=add(new THREE.SphereGeometry(.04,16,12),skin,0,-.02,0,{cast:true,p:h});palm.scale.set(1,1.15,.5);for(let k=0;k<4;k++){const f=add(new THREE.CylinderGeometry(.0085,.0075,.055,8),skin,-.024+k*.016,-.075,0,{p:h})}const th=add(new THREE.CylinderGeometry(.009,.008,.045,8),skin,.04,-.035,.01,{p:h});th.rotation.z=.7;return h};
  const arm=(sx,pose)=>{const sh=new THREE.Group();sh.position.set(sx*.235,base+.565,0);g.add(sh);add(new THREE.SphereGeometry(.072,20,16),suit,0,0,0,{cast:true,p:sh});
   const up=new THREE.Group();sh.add(up);add(new THREE.CylinderGeometry(.06,.053,.3,16),suit,0,-.15,0,{cast:true,p:up});
   const el=new THREE.Group();el.position.y=-.3;up.add(el);add(new THREE.CylinderGeometry(.052,.045,.27,16),suit,0,-.135,0,{cast:true,p:el});add(new THREE.CylinderGeometry(.047,.047,.03,16),shirt,0,-.265,0,{p:el});const hn=hand(el);
   up.rotation.set(pose[0],0,pose[1]*sx);el.rotation.set(pose[2],0,0);return {up,el,base:pose.slice()}};
  const arms=o.stand?[arm(-1,[.08,.1,-.15]),arm(1,[-1.15,.45,-.45])]:[arm(-1,[-.42,.12,-1.08]),arm(1,[-.42,.12,-1.08])];
  if(!o.stand){chair(o.x,o.z,g.rotation.y);const fx=Math.sign(o.fx-o.x)||0;
   const pt=new THREE.Group();pt.position.set(o.x+fx*.66,.81,o.z+.12);scene.add(pt);const pl=plate(NAMES[key],false),pon=plate(NAMES[key],true);
   const card=new THREE.Mesh(new THREE.PlaneGeometry(.3,.11),new THREE.MeshStandardMaterial({map:pl,roughness:.5}));card.position.y=.055;card.rotation.y=Math.atan2(cam.position.x-pt.position.x,cam.position.z-pt.position.z);card.rotation.x=-.2;card.castShadow=true;pt.add(card);
   wglass(o.x+fx*.55,o.z+.3);add(RB(.24,.01,.32,.004),M('#f6f6f3',{roughness:.6}),o.x+fx*.64,.81,o.z-.15);add(new THREE.CylinderGeometry(.006,.006,.15,8),M('#0f1c3f',{metalness:.6}),o.x+fx*.64,.82,o.z-.32).rotation.z=Math.PI/2;
   ppl[key]={g,head,mouth,eyes,lids,card,pl,pon,arms,jaw,inner,ll}}
  else{const lt=new THREE.Sprite(new THREE.SpriteMaterial({map:plate(NAMES[key],false),depthTest:false}));lt.scale.set(.34,.13,1);lt.position.set(o.x,.84,o.z);scene.add(lt);ppl[key]={g,head,mouth,eyes,lids,arms,jaw,inner,ll,sprite:lt,pl:lt.material.map,pon:plate(NAMES[key],true)}}};
 mk('ava',{x:-1.35,z:-2,fx:0,fz:-2,suit:'#1d3170',skin:'#8d5a3b',hair:'#120c0a',style:'bun',shirt:'#f2efe8',lip:'#7a3a33',earring:1});
 mk('theo',{x:-1.35,z:.6,fx:0,fz:.6,suit:'#4a556f',skin:'#e7bc98',hair:'#6e4a2a',style:'short',glasses:1,tie:'#0f1c3f',beard:1,eye:'#3b5a7a'});
 mk('rosa',{x:1.35,z:-2,fx:0,fz:-2,suit:'#6e2328',skin:'#dcaa86',hair:'#3e2012',style:'long',shirt:'#f7f1ea',lip:'#9a3f40',earring:1});
 mk('quinn',{x:1.35,z:.6,fx:0,fz:.6,suit:'#20273c',skin:'#a8724f',hair:'#1a0f09',style:'curly',tie:'#d4ad55'});
 mk('mia',{x:2.45,z:-4.25,fx:0,fz:3,ry:-.35,stand:1,suit:'#a8823a',skin:'#c99068',hair:'#24150e',style:'long',pants:'#1c2236',lip:'#a24f4a',earring:1});
 marker=new THREE.Group();const mk2=new THREE.Mesh(new THREE.ConeGeometry(.045,.08,4),new THREE.MeshBasicMaterial({color:'#d4ad55',transparent:true,opacity:.9}));mk2.rotation.x=Math.PI;marker.add(mk2);marker.visible=false;scene.add(marker);
 cup(-.62,-1.7);cup(.66,.95);laptop(.55,.4,-.3);laptop(-.5,-2.2,.4);
 // your spot
 add(RB(.3,.012,.4,.004),M('#f6f6f3'),.25,.81,1.75);add(new THREE.CylinderGeometry(.007,.007,.16,8),M('#d4ad55',{metalness:.9,roughness:.2}),.42,.82,1.7).rotation.z=Math.PI/2;wglass(-.35,1.8);cup(-.12,1.95);
 // soft contact shadow under table
 const blob=new THREE.Mesh(new THREE.PlaneGeometry(3,7),new THREE.MeshBasicMaterial({map:glowT('rgba(0,0,0,.55)'),transparent:true,depthWrite:false}));blob.rotation.x=-Math.PI/2;blob.position.set(0,.003,-.7);scene.add(blob);
 scene.traverse(o=>{const m=o.material;if(m&&m.isMeshStandardMaterial&&!m.transparent)m.envMapIntensity=m.metalness>.5?1:.28});
 const ro=new ResizeObserver(fit);ro.observe(stage);fit();drawBoard();$('load').remove();loop()}
function fit(){if(!R)return;const w=stage.clientWidth,h=stage.clientHeight;R.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix()}
function setSpeaker(k){for(const p in ppl){const o=ppl[p],on=p==k;if(o.card)o.card.material.map=on?o.pon:o.pl;if(o.sprite)o.sprite.material.map=on?o.pon:o.pl}speaking=k}
let marker=null;let t0=performance.now();const tmp=new THREE.Vector3();let level=0;
function loop(){requestAnimationFrame(loop);if(document.hidden)return;const t=(performance.now()-t0)/1000;
 yaw+=(tyaw-yaw)*.06;pitch+=(tpitch-pitch)*.06;cam.rotation.y=yaw;cam.rotation.x=pitch;if(Math.abs(tfov-fov)>.05){fov+=(tfov-fov)*.06;cam.fov=fov;cam.updateProjectionMatrix()}
  for(const k in ppl){const o=ppl[k],talk=k==speaking;
  if(speaking&&!talk){ppl[speaking].head.getWorldPosition(tmp)}else if(talk){if(k!='mia'&&ppl.mia)ppl.mia.head.getWorldPosition(tmp);else tmp.copy(cam.position)}else{tmp.set(0,2.3,-4.8)}
  const q=o.head.quaternion.clone();o.head.lookAt(tmp);const tq=o.head.quaternion.clone();o.head.quaternion.copy(q).slerp(tq,.06);
  if(!reduce){o.g.scale.y=1+Math.sin(t*1.5+k.length)*.005;
   const open=talk?(sound&&!aud.paused?Math.min(1,level*2.2):.5+.5*Math.abs(Math.sin(t*12)*Math.sin(t*4.3+1))):0;o.mo=(o.mo||0)+(open-(o.mo||0))*.45;o.inner.scale.set(1.45+o.mo*.2,.3+o.mo*1.9,.45);o.inner.position.y=-o.mo*.007;o.ll.position.y=-.006-o.mo*.013;if(o.jaw)o.jaw.position.y=-.07-o.mo*.012;
   const bl=((t+k.length*.73)%4.1)<.13;o.lids.forEach(l=>l.scale.y=bl?1:.25);
   if(talk){o.head.rotation.x+=Math.sin(t*2.2)*.03;const a=o.arms[1];a.el.rotation.x=a.base[2]+.35+Math.sin(t*2.6)*.18;a.up.rotation.x=a.base[0]+Math.sin(t*1.7)*.08}
   else{for(const a of o.arms){a.el.rotation.x+=(a.base[2]-a.el.rotation.x)*.1;a.up.rotation.x+=(a.base[0]-a.up.rotation.x)*.1}}}}
 if(marker){const sp=speaking&&ppl[speaking];marker.visible=!!sp;if(sp){sp.head.getWorldPosition(tmp);marker.position.set(tmp.x,tmp.y+.3+Math.sin(t*3)*.015,tmp.z);marker.rotation.y=t*1.2}}
 R.render(scene,cam)}
// look around
let drag=null;
cv.addEventListener('pointerdown',e=>{tfov=60;drag={x:e.clientX,y:e.clientY,yw:tyaw,p:tpitch};cv.setPointerCapture(e.pointerId);$('hint').style.display='none'});
cv.addEventListener('pointermove',e=>{if(!drag)return;tyaw=Math.max(-1.9,Math.min(1.9,drag.yw+(e.clientX-drag.x)*.005));tpitch=Math.max(-.6,Math.min(.5,drag.p+(e.clientY-drag.y)*.004))});
let back=null;const ease=()=>{clearTimeout(back);back=setTimeout(()=>{if(!drag&&tfov>40){tyaw=0;tpitch=.03}},1800)};cv.addEventListener('pointerup',()=>{drag=null;ease()});cv.addEventListener('pointercancel',()=>drag=null);
const board=()=>{tyaw=0;tpitch=.085;tfov=27};
$('look').addEventListener('click',e=>{if(tfov<40){tfov=60;tyaw=0;tpitch=.03;e.currentTarget.textContent='Zoom board'}else{board();e.currentTarget.textContent='Zoom out'}});
const svw=$('svw');$('slidev').addEventListener('click',e=>{const on=svw.hidden;svw.hidden=!on;e.currentTarget.setAttribute('aria-pressed',on);if(on)drawBoard()});svw.addEventListener('click',()=>{svw.hidden=true;$('slidev').setAttribute('aria-pressed',false)});
const lookAt=()=>{};

/* ---------- real recorded voices + captions (gapless Web Audio) ---------- */
let actx=null,an=null,gainV=null,buf=null,room=null,cur=null;const cache={};const aud={paused:true};
function meter(){try{if(!actx){actx=new (window.AudioContext||window.webkitAudioContext)();an=actx.createAnalyser();an.fftSize=512;buf=new Uint8Array(an.fftSize);gainV=actx.createGain();gainV.connect(an);an.connect(actx.destination);
 (function m(){requestAnimationFrame(m);an.getByteTimeDomainData(buf);let s=0;for(const v of buf){const d=(v-128)/128;s+=d*d}const lv=Math.min(1,Math.sqrt(s/buf.length)*5);level+=(lv-level)*.5})();startRoom()}
 if(actx.state=='suspended')actx.resume()}catch(e){actx=null}}
function load(f){if(!actx)return Promise.resolve(null);if(!cache[f])cache[f]=fetch(f,H).then(r=>r.arrayBuffer()).then(b=>new Promise((ok,no)=>actx.decodeAudioData(b,ok,no))).catch(()=>null);return cache[f]}
function preload(pre,n){for(let k=0;k<n;k++)load(AU(`${pre}_${k}.mp3`))}
async function startRoom(){const b=await load('/static/room.mp3');if(!b||room)return;room=actx.createBufferSource();room.buffer=b;room.loop=true;const g=actx.createGain();g.gain.value=sound?.35:0;room.g=g;room.connect(g);g.connect(actx.destination);room.start()}
let paused=false;const wait=ms=>new Promise(r=>{let left=ms;const t=setInterval(()=>{if(!paused)left-=100;if(left<=0){clearInterval(t);r()}},100)});
function setPause(v){paused=v;const b=$('pausebtn');b.textContent=v?'▶ Resume':'⏸ Pause';b.setAttribute('aria-pressed',v);$('pausechip').hidden=!v;try{if(actx)v?actx.suspend():actx.resume()}catch(e){}}
function togglePause(){if(!$('startov').hidden)return startPitch();setPause(!paused)}
function startPitch(){fetch('/api/pitch/watched',{method:'POST',headers:{'X-SS-Token':TOKEN,'Content-Type':'application/json'},body:JSON.stringify({id:PID})}).catch(()=>{});$('startov').hidden=true;$('pausebtn').disabled=false;setPause(false);show(0)}
async function play(file,txt,my){if(!sound||!file||!actx){await wait(Math.min(9000,txt.length*55+700));return}
 const b=await load(file);if(my!=tok)return;if(!b){await wait(txt.length*55);return}
 return new Promise(res=>{const src=actx.createBufferSource();src.buffer=b;src.connect(gainV);cur=src;aud.paused=false;src.onended=()=>{aud.paused=true;res()};src.start()})}
function stopAudio(){try{cur&&cur.stop()}catch{}aud.paused=true}
async function run(lines,pre){const my=++tok;stopAudio();if(paused)setPause(false);if(pre)preload(pre,lines.length);
 for(let n=0;n<lines.length;n++){const [k,txt]=lines[n];if(my!=tok)return;setSpeaker(k);lookAt(k);cap.innerHTML='';const b=document.createElement('b');b.textContent=NAMES[k];cap.append(b,txt);if(pre)say(NAMES[k],txt);await play(pre?AU(`${pre}_${n}.mp3`):null,txt,my);if(my!=tok)return;await wait(lines[n+1]?(lines[n+1][0]!=k?650+Math.random()*250:350):0)}
 if(my==tok)setSpeaker(null)}
renderMeta();const NT=[...document.querySelectorAll('#notes .nt')];NT.forEach(n=>n.addEventListener('click',()=>show(+n.dataset.s.split(',')[0])));function hlNotes(){NT.forEach(n=>n.classList.toggle('on',n.dataset.s.split(',').map(Number).includes(i)))}
function show(n,talk=true){if(talk&&!$('startov').hidden){$('startov').hidden=true;$('pausebtn').disabled=false}if(talk&&paused)setPause(false);i=Math.max(0,Math.min(S.length-1,n));hlNotes();if(R)drawBoard();
 [...dots.children].forEach((d,k)=>d.classList.toggle('on',k<=i));$('prev').disabled=i==0;$('next').disabled=i==S.length-1;
 if(talk){meter();run(S[i].lines,'s'+i);if(S[i+1])preload('s'+(i+1),S[i+1].lines.length)}}
$('prev').addEventListener('click',()=>show(i-1));$('next').addEventListener('click',()=>show(i+1));$('replay').addEventListener('click',()=>show(i));$('pausebtn').addEventListener('click',togglePause);$('startbtn').addEventListener('click',startPitch);
addEventListener('keydown',e=>{if(e.target.tagName=='INPUT')return;if(e.key=='ArrowRight')show(i+1);if(e.key=='ArrowLeft')show(i-1);if(e.key==' '&&e.target.tagName!='BUTTON'){e.preventDefault();togglePause()}});
$('snd').addEventListener('click',e=>{sound=!sound;e.currentTarget.setAttribute('aria-pressed',sound);e.currentTarget.textContent=sound?'🔊 Voices on':'🔇 Voices off';if(!sound)stopAudio();if(room)room.g.gain.value=sound?.35:0});
function renderMeta(){
 const z=M.size,cap=z.cap||0.03;$('sth').textContent=`${D.company} (${D.ticker})`;
 $('stp').textContent=`${NAMES[WHO]} pitches ${S.length} slides, the team questions ${WHO=='mia'||WHO=='ava'||WHO=='rosa'?'her':'him'}, then you decide. Turn your sound on.`;
 $('sub').textContent=`You sit at the head of the table. ${NAMES[WHO]} pitches ${D.company} at the board; the team questions ${NAMES[WHO]} like an investment committee. Only ${NAMES[WHO]} answers you.`;
 const esc=t=>String(t).replace(/[&<>"]/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
 $('ng').innerHTML=(D.problems&&D.problems.length&&!D.sample?`<div class="nt big warn"><b>Not presentable yet</b>${D.problems.slice(0,4).map(esc).join(' · ')}</div>`:'')+D.notes.map(n=>`<div class="nt${n.big?' big':''}" data-s="${n.slides.join(',')}"><b>${esc(n.title)}</b>${n.kv?`<div class="kp">${n.kv.map(([k,v])=>`<span><em>${esc(k)}</em> <strong>${esc(v)}</strong></span>`).join('')}</div>`:n.list?`<ul>${n.list.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:esc(n.text||'')}</div>`).join('');
 $('fnote').textContent=(D.sample?D.sample_note+' ':`Sources are on every slide. `)+'A small gold arrow floats over whoever is talking. Analyst view, for learning, not advice: you decide, and nothing ever trades.';
 log.innerHTML='';say(NAMES[WHO],`Hey Jake. Ask me anything about ${D.ticker}, by typing or out loud.`);
 $('qs').innerHTML=(D.questions||[]).map((q,k)=>`<button data-q="${k}">${esc(q)}</button>`).join('');
 $('q').placeholder=`Ask ${NAMES[WHO]} a question, or tap the mic…`;
 const sz=$('sz');sz.max=(cap*100).toFixed(1);sz.value=(z.pct*100).toFixed(1);$('szv').textContent=sz.value+'%';$('szcap').textContent=`max ${(cap*100).toFixed(0)}% for a ${M.cap_class} cap`;
 $('rosa').innerHTML=`<b>Rosa proposes ${(z.pct*100).toFixed(1)}% ($${Math.round(z.dollars).toLocaleString()}).</b> If the bear case happens, that's about −$${Math.abs(Math.round(z.bear_loss)).toLocaleString()}. Why: ${esc((z.why||[]).join('; '))}.`;
 fetch('/api/pitches',H).then(r=>r.json()).then(d=>{$('picker').innerHTML=d.pitches.map(p=>`<option value="${esc(p.id)}" ${p.id==PID?'selected':''}>${esc(p.ticker)} · ${esc(p.date)}${p.sample?' (sample)':''}</option>`).join('');$('picker').onchange=e=>location.search='?id='+encodeURIComponent(e.target.value)});
}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function typeOut(who,txt,ms){const d=document.createElement('div');const b=document.createElement('b');b.textContent=who+' ';const sp=document.createElement('span');d.append(b,sp);log.append(d);
 const words=txt.split(' '),step=Math.max(40,Math.min(400,(ms||txt.length*55)/Math.max(1,words.length)));for(const w of words){sp.textContent+=(sp.textContent?' ':'')+w;log.scrollTop=log.scrollHeight;await wait(step)}}
async function speakLines(lines){const my=++tok;stopAudio();
 for(let n=0;n<lines.length;n++){const L=lines[n];if(my!=tok)return;setSpeaker(L.who);cap.innerHTML='';const b=document.createElement('b');b.textContent=NAMES[L.who];cap.append(b,L.text);
  let ms=L.text.length*55;const buf=L.audio&&sound?await load(AU(L.audio)):null;if(buf)ms=buf.duration*1000;
  await Promise.all([typeOut(NAMES[L.who],L.text,ms),L.audio?play(AU(L.audio),L.text,my):wait(ms)]);if(my!=tok)return;if(lines[n+1])await wait(700)}
 if(my==tok)setSpeaker(null)}
async function answer(q,txt){meter();say('You',txt,1);stopAudio();tok++;setSpeaker(null);const th=$('think');th.textContent=NAMES[WHO]+' is thinking…';th.hidden=false;cap.innerHTML='';
 if(q>=0&&D.answers&&D.answers[q]){await wait(900+Math.random()*500);th.hidden=true;const L=D.answers[q];
  await speakLines(L.map(([w,t],n)=>({who:w,text:t,audio:`a${q}_${n}.mp3`})));return}
 const t0=Date.now();let r;try{r=await (await fetch('/api/pitch/ask',{method:'POST',headers:{'X-SS-Token':TOKEN,'Content-Type':'application/json'},body:JSON.stringify({id:PID,q:txt})})).json()}catch(e){r={error:String(e)}}
 const left=1000+Math.random()*500-(Date.now()-t0);if(left>0)await wait(left);th.hidden=true;
 if(r.error||!r.lines){say(NAMES[WHO],'Sorry, I couldn’t answer that just now ('+(r.error||'no reply')+'). Try again in a moment.');return}
 const bad=r.lines.find(l=>l.error);if(bad){say(NAMES[WHO],bad.error=='usage'?'Claude usage limit reached on your subscription. Your question is kept: ask again later.':bad.text);return}
 await speakLines(r.lines)}
$('qs').addEventListener('click',e=>{const b=e.target.closest('[data-q]');if(!b)return;answer(+b.dataset.q,b.textContent)});
const mic=$('mic');let micPoll=null;
function micFallback(why){mic.setAttribute('aria-pressed','false');clearInterval(micPoll);const q=$('q');q.placeholder='Type here, or use Mac Dictation (press fn twice)';q.focus();say(NAMES[WHO],why)}
async function post(path){return (await fetch(path,{method:'POST',headers:{'X-SS-Token':TOKEN}})).json()}
mic.addEventListener('click',async()=>{
 if(mic.getAttribute('aria-pressed')=='true'){await post('/api/mic/stop');return}
 stopAudio();tok++;mic.setAttribute('aria-pressed','true');$('q').placeholder='Listening… (stops after 2 seconds of quiet)';
 const s=await post('/api/mic/start');if(s.state=='error'){micFallback(s.error);return}
 clearInterval(micPoll);micPoll=setInterval(async()=>{const st=await (await fetch('/api/mic/status',H)).json();
  if(st.state=='transcribing'){mic.setAttribute('aria-pressed','false');$('q').placeholder='Turning your words into text…'}
  if(st.state=='done'||st.state=='error'){clearInterval(micPoll);mic.setAttribute('aria-pressed','false');$('q').placeholder=`Ask ${NAMES[WHO]} a question, or tap the mic…`;
   if(st.state=='error'||!st.text)micFallback(st.error||"I didn't catch that.");else answer(-1,st.text)}},300)});
$('ask').addEventListener('submit',e=>{e.preventDefault();const v=$('q').value.trim();if(!v)return;$('q').value='';answer(-1,v)});
$('sz').addEventListener('input',e=>$('szv').textContent=e.target.value+'%');
document.querySelector('.dec').addEventListener('click',async e=>{const b=e.target.closest('[data-d]');if(!b)return;const d=b.dataset.d;meter();
 const body={id:PID,choice:d,size:+$('sz').value/100,reason:$('why').value};
 let r;try{r=await (await fetch('/api/pitch/decide',{method:'POST',headers:{'X-SS-Token':TOKEN,'Content-Type':'application/json'},body:JSON.stringify(body)})).json()}catch(x){r={error:String(x)}}
 $('out').textContent=r.error?('Not logged: '+r.error):r.text;say('You','Decision: '+b.textContent+($('why').value?' ('+$('why').value+')':''),1);
 const key={approve:'Add',change:'Add',watch:'Watch',reject:'Pass'}[d];const L=(D.decide||{})[key];if(L)run(L,'d'+key)});
show(0,false);cap.innerHTML='';
if(window.THREE)build();else{$('load').textContent='The 3D room could not load. The slides and chat still work.'}
})();
