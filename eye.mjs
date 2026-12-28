// EYE : trade en fictif, à la façon d'un trader de figures, toutes les figures de tous les marchés d'Hyperliquid, note chaque résultat et s'améliore chaque nuit.
// Bougies publiques uniquement : aucun compte, aucune clé, aucun ordre, rien de personnel.
// Compteur à zéro au lancement : seul ce qui se passe après compte. Rien n'est jamais jugé sur le passé.
//
// Un passage (toutes les 30 min environ) : bougies 1 min depuis le dernier passage, une par une et dans l'ordre, jamais la suite en avance.
//   figure en formation (triangle, biseau, drapeau, sinon canal) → prix sur une ligne = entrée → plusieurs stops et plusieurs sorties suivis en même temps → résultat en « R » (1 R = le risque).
import fs from 'node:fs'; import path from 'node:path'; import zlib from 'node:zlib';
import {sdFind,SDN,IDC,VIC,APC,MCC,RGSC,rgFind} from './eye_calc.mjs';

/* l'unité de cette copie de la machine : 15 min, sauf « ?u=60 » dans l'adresse du module. Les autres yeux d'EYE (5 min, 1 h, 4 h, voir eye_yeux.mjs) sont la même machine, sur d'autres bougies */
export const UNITE=+(/[?&]u=(\d+)/.exec(import.meta.url)||[0,15])[1];
export const VER=1,MIN=6e4,Q15=9e5,MS=UNITE*MIN,H4=144e5,NB=1000,FEN=288,LARGE=[480,672,864,960],PMAX=8,VMIN=5e4;
/* sorties : a = où (part du chemin vers la ligne d'en face), p = part vendue là, a2 et p2 = le deuxième TP partiel, be = le stop remonte à l'entrée après le premier, cs = tout sortir si une bougie de 15 min ferme au-delà de la ligne */
export const SORT=[{},{a:.5,p:.5},{a:.5,p:.5,be:1},{a:.4,p:.5,be:1},{a:.6,p:.5,be:1},{a:.5,p:1},{a:.5,p:.5,be:1,cs:1},{a:1/3,p:1/3,a2:2/3,p2:1/3,be:1}],NS=3,NX=SORT.length;
/* place d'un résultat (stop s, sortie x) : une sortie ajoutée plus tard se met à la suite, les anciens résultats restent lisibles */
export const ix=(s,x)=>x<6?s*6+x:18+(x-6)*3+s,NV=ix(NS-1,NX-1)+1,REF=ix(1,0);
/* calques notés au moment de l'entrée, dans cet ordre */
export const CAL=['ema','vwap','boll','fib','macd','cis','veille','zones','nauto','pieg','vfc','seuil','canal','ferme','ltd','moyg','bonne','even','ecart','sar','acc','setup','sonde','transf','rond','pend','brot','deja','rsi','rails','seuils','terr','div','rang','poup','comb','rsirot','plan'];
const LOIN=1e15,haut=APC.haut,bas=APC.bas,sg=(x,s)=>x>s?1:x<-s?-1:0,r3=x=>Math.round(x*1000)/1000,sig=(x,n=7)=>+(+x).toPrecision(n);

/* ---------- heure de Paris ---------- */
const FP=new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23',weekday:'short'}),PM=new Map();
export function paris(t){const k=Math.floor(t/Q15);let v=PM.get(k);if(!v){const o={};FP.formatToParts(new Date(k*Q15)).forEach(p=>o[p.type]=p.value);v={j:`${o.year}-${o.month}-${o.day}`,h:+o.hour,m:+o.minute,s:o.weekday};if(PM.size>5000)PM.clear();PM.set(k,v)}return v}

/* ---------- la figure : même recherche que le dashboard, bougies fermées de 15 min ---------- */
const jsonF=F=>({key:F.key,fam:F.fam,s:F.s,st:F.st,u:{t:F.u.t,v:F.u.v,m:F.u.m},d:{t:F.d.t,v:F.d.v,m:F.d.m},ta:F.ta,tx:isFinite(F.tx)?F.tx:LOIN,ms:F.ms,h0:F.h0,C:(F.C||[]).slice(-12).map(c=>[c[0],sig(c[1])]),w:F.w||0});
function figures(b,P0){const L=[],vu=new Set();for(const w of [b.length,240,120]){if(w>b.length)continue;const x=w===b.length?b:b.slice(b.length-w),P=w===b.length?P0:sdFind(x);for(const p of P){if(!APC.FAM[p.fam]||p.stage!=='form'||vu.has(p.key))continue;const F=APC.figure(p,x,MS,0);if(F){vu.add(p.key);F.w=w;L.push(F)}}if(L.length)break}return L}
/* 28 déc. (grands triangles jamais vus) : rien sur trois jours, on cherche plus loin en arrière, jusqu'à dix jours */
function figuresL(A,bon){for(const w of LARGE){if(A.length<w)break;const x=A.slice(-w);let v=0;for(const z of x)if(z.h===z.l)v++;if(v>w*.3)continue;for(const p of sdFind(x)){if(!APC.FAM[p.fam]||p.stage!=='form')continue;const F=APC.figure(p,x,MS,0);if(F&&bon(F)){F.w=w;return F}}}return null}
function canal(A){const D=IDC.prep(A.slice(-500),14),e=D.n-1,q=MCC.canal(D,D.n,VIC.prepare(D,D.n));if(!q)return null;const t=D.t[e];return {key:'canal',fam:'canal',s:Math.abs(q.m)<.02*D.atr[e]?0:q.m>0?1:-1,st:'form',u:{t,v:q.hi.y(e),m:q.m/MS},d:{t,v:q.lo.y(e),m:q.m/MS},ta:D.t[q.i0],tx:LOIN,ms:MS,h0:q.w,C:[],w:D.n}}

/* bougies de l'unité au-dessus : f bougies en font une, seulement les entières */
export function plus(B,f){const ms=B[1].t-B[0].t,G=ms*f,O=[];let c=null,k=0;for(const x of B){const t=Math.floor(x.t/G)*G;if(!c||c.t!==t){if(c&&k===f)O.push(c);c={t,o:x.o,h:x.h,l:x.l,c:x.c,v:x.v||0};k=1}else{c.h=Math.max(c.h,x.h);c.l=Math.min(c.l,x.l);c.c=x.c;c.v+=x.v||0;k++}}if(c&&k===f)O.push(c);return O}
/* plan calculé sur les bougies de 1 h, mêmes règles fixes que le graphique : tendance, RSI, support, résistance, cinq jours */
export function planH(H,p){const n=H.length;if(n<80)return 0;const c=H.map(k=>k.c),E=k=>IDC.ema(c,k)[n-1],e20=E(20),e50=E(50),C4=[];for(let i=n%4;i+3<n;i+=4){const g=H.slice(i,i+4);C4.push({h:Math.max(...g.map(k=>k.h)),l:Math.min(...g.map(k=>k.l)),c:g[3].c})}if(C4.length<16)return 0;let A=0;for(let i=C4.length-14;i<C4.length;i++)A+=Math.max(C4[i].h-C4[i].l,Math.abs(C4[i].h-C4[i-1].c),Math.abs(C4[i].l-C4[i-1].c));A/=14;
  let g=0,l=0;for(let i=1;i<=14;i++){const d=c[i]-c[i-1];d>0?g+=d:l-=d}g/=14;l/=14;for(let i=15;i<n;i++){const d=c[i]-c[i-1];g=(g*13+Math.max(d,0))/14;l=(l*13+Math.max(-d,0))/14}const rs=l===0?(g===0?50:100):100-100/(1+g/l),W=H.slice(-240),P=[];
  for(let i=3;i<W.length-3;i++){let u=true,d=true;for(let j=i-3;j<=i+3;j++){if(W[j].h>W[i].h)u=false;if(W[j].l<W[i].l)d=false}if(u)P.push(W[i].h);if(d)P.push(W[i].l)}const Z=[];P.sort((a,b)=>a-b).forEach(v=>{const z=Z[Z.length-1];if(z&&v-z.v/z.n<=A*.5){z.v+=v;z.n++}else Z.push({v,n:1})});const L=Z.filter(z=>z.n>=2).map(z=>z.v/z.n),su=L.filter(v=>v<p*.999).pop(),re=L.find(v=>v>p*1.001),v5=(p/c[Math.max(0,n-120)]-1)*100;
  let s=e20>e50?1:-1;if(p>e20&&e20>e50)s+=.5;else if(p<e20&&e20<e50)s-=.5;if(rs<=30)s+=1;else if(rs>=70)s-=1;if(su!=null&&(p-su)/A<.7)s+=1;if(re!=null&&(re-p)/A<.7)s-=1;if(Math.abs(v5)>3)s+=v5>0?.5:-.5;return s>=1.5?1:s<=-1.5?-1:0}
/* ---------- ce que dit chaque calque : 1 long, -1 short, 0 rien. B : bougies fermées + celle en cours, p : prix de l'entrée. Y : {L : les mêmes bougies, avec plus de passé, pl : le plan affiché, s'il est connu, f : bougies pour faire l'unité au-dessus, rg : règles des ranges} ---------- */
export function avis(B,p,F,Y={}){const D=IDC.prep(B,14),n=D.n,e=n-1,at=D.atr[e-1],V={},c=D.c,E=k=>IDC.ema(c,k),e20=E(20),e50=E(50),e200=E(200),TF=15;
  V.ema=n>210?(e20[e]>e50[e]&&e50[e]>e200[e]?1:e20[e]<e50[e]&&e50[e]<e200[e]?-1:0):0;
  {const W=MCC.vwap(D,n);V.vwap=isFinite(W[e])?sg(p-W[e],.15*at):0}
  {const q=MCC.boll(D,n);V.boll=p<=q.M[e]-q.E[e]?1:p>=q.M[e]+q.E[e]?-1:0}
  {const q=MCC.jambe(D,n);V.fib=0;if(q&&q.r>=.33&&q.r<=.70&&MCC.PAL.some(f=>Math.abs(p-MCC.palier(q,f))<=.4*at))V.fib=q.s}
  {const q=MCC.macd(D,n);V.macd=q.H[e]>0?1:-1;V.cis=q.a[e]>q.b[e]?1:-1}
  {const q=MCC.veille(D,n);V.veille=q?(Math.abs(p-q.l)<=.5*at?1:Math.abs(p-q.h)<=.5*at?-1:0):0}
  const N=IDC.niveaux(D),Ea=IDC.cassures(D,N),viv=N.filter(z=>z.i0<=e&&z.fin<0);
  {let b=0;for(const z of viv)if(Math.abs(p-z.v)<=.6*at)b+=z.s<0?1:-1;V.zones=Math.sign(b)}
  {let h=1e9,l=1e9;for(const z of viv){const d=(z.v-p)/at;if(d>.1)h=Math.min(h,d);else if(d<-.1)l=Math.min(l,-d);else if(z.s<0)l=0;else h=0}V.nauto=l<1e9||h<1e9?(l<.5*h?1:h<.5*l?-1:0):0}
  {const q=IDC.pieges(D,Ea).filter(z=>z.fin<0&&e-z.r<=96).pop();V.pieg=q?-q.s:0}
  {const q=Ea.filter(z=>e-z.i<=12).pop();V.vfc=0;V.seuil=0;if(q){const E80=E(80),k=IDC.preuves(D,q,e,E80,true).k;V.vfc=k>=3?q.s:k<=1?-q.s:0;const s=IDC.seuil(Ea);if(s.x!=null)V.seuil=q.x>=s.x?q.s:-q.s}}
  const K=VIC.prepare(D,n-1);
  {const q=MCC.canal(D,n,K);V.canal=0;V.ferme=0;if(q){const r=(p-q.lo.y(e))/q.w;V.canal=r<=.25?1:r>=.75?-1:0;if(q.st===1)V.ferme=-q.sq}}
  {let b=0;for(const q of MCC.tendances(D,n)){if(q.j!=null)b-=q.s;else if(Math.abs(p-q.y(e))<=.8*at)b+=q.s}V.ltd=Math.sign(b)}
  {const f=Y.f||(TF===15?4:12),k=n>50*f+20?E(50*f):null,g=E(20*f);V.moyg=k?(p>k[e]&&p>g[e]?1:p<k[e]&&p<g[e]?-1:0):sg(p-g[e],.2*at)}
  {const q=IDC.moyennes(D,0,e-1).bs;V.bonne=0;if(q&&Math.abs(p-q.E[e])<=.6*at){const av=c[Math.max(0,e-4)]-q.E[Math.max(0,e-4)];V.bonne=av>0?1:-1}}
  {const q=IDC.eventail(D);V.even=q.pc[e]>.35?1:q.pc[e]<-.35?-1:0}
  {const q=IDC.ecart(D);V.ecart=q.d!=null?((p-q.E[e])/q.at[e]>=.92*q.d?-1:(q.E[e]-p)/q.at[e]>=.92*q.d?1:0):0}
  V.sar=VIC.sar(D,n).U[e];
  {const u=IDC.accel(D,e,1),d=IDC.accel(D,e,-1);V.acc=u&&!d?-1:d&&!u?1:0}
  {const P=sdFind(B.slice(-289,-1)).filter(z=>z.stage==='conf'||z.stage==='form');V.setup=P.length?(P[0].s>0?1:P[0].s<0?-1:0):0}
  {const T=VIC.triM(D,e-1,K.P)||VIC.triV(D,e-1,K),q=T?VIC.sonde(D,T,e):null;V.sonde=q&&e-q.i<=16?-q.s:0}
  {let b=0;const me=VIC.meta(D,e-1,K),ct=VIC.canalTri(D,e-1,K),ma=VIC.mat(D,e-1),da=VIC.dalle(D,e-1,N);if(me&&me.st===1)b+=me.s;if(ma&&(ma.st===1||ma.st===2))b+=ma.s;if(da&&da.st===2)b+=da.s;V.transf=Math.sign(b)}
  {const u=IDC._arc(D,e-1,1),d=IDC._arc(D,e-1,-1);V.rond=u&&!d?-1:d&&!u?1:0}
  {const P=IDC.piv(D.h,D.l,4,0,e-1),q=IDC.pendEt(D,IDC.zig(P,D.h,D.l),e);V.pend=q?q.sens:0}
  {const k=IDC.typeA(D,e-1);V.brot=k?IDC.TYP[k][1]:0}
  {const q=IDC.dejaVu(D,e-1);V.deja=q&&q.n>=4?(q.up/q.n>=.7?1:q.up/q.n<=.3?-1:0):0}
  {const r=D.rsi[e];V.rsi=r<=32?1:r>=68?-1:0;const b=IDC.rail(D,e,30),h=IDC.rail(D,e,70);V.rails=p-b<=1*at?1:h-p<=1*at?-1:0;const s=IDC.seuils(D);V.seuils=s.bas&&r<=s.bas.x?1:s.haut&&r>=s.haut.x?-1:0;V.terr=IDC.territoire(D).T[e]}
  {const P=IDC.piv(D.h,D.l,3,0,e),u=IDC.divPrep(D,e,P,1),d=IDC.divPrep(D,e,P,-1);V.div=u&&!d?1:d&&!u?-1:0}
  /* 28 déc. : cinq calques de plus. Ranges, figure de l'unité au-dessus, combinaison, RSI rotatif, plan */
  {const A=B.slice(0,-1),H=plus(Y.L||B,Y.f||4),ms=B[1].t-B[0].t,h=H.length>1?H[1].t-H[0].t:0,R=Y.rg||[1,2],z=r=>{if(!r)return 0;const x=(p-r.bot)/(r.top-r.bot);return x<-.1||x>1.1?0:x<=.25?1:x>=.75?-1:0};V.rang=Math.sign(z(rgFind(A,ms,RGSC[R[0]]))+(h?z(rgFind(H,h,RGSC[R[1]])):0));
    const G=H.length>=60?sdFind(H.slice(-250)).find(q=>q.stage!=='hyp'&&Math.min(H.length,250)-1-q.end<=(q.stage==='conf'?10:3)):null;V.poup=G?(G.s>0?1:G.s<0?-1:0):0;
    const co={lieu:1,rsi:35,meche:.33,vol:1.5},u=IDC.combi(D,N,e,{...co,s:1}).k,d=IDC.combi(D,N,e,{...co,s:-1}).k;V.comb=u>=3&&u>d?1:d>=3&&d>u?-1:0;
    /* une ligne du RSI vient de casser : son côté ; sinon le seul côté que les figures encore possibles indiquent */const P=IDC.piv(D.rsi,D.rsi,3,D.P+3,e-1),r=D.rsi;let q=0;for(let i=e-1;i>=e-8&&!q;i--){const W=IDC.rsiFig(D,i,P).find(w=>w.U&&w.n>=5);if(!W)continue;for(let j=i+1;j<=e;j++){if(r[j]>W.U.y(j)+2){q=1;break}if(r[j]<W.B.y(j)-2){q=-1;break}}if(q&&!(q>0?r[e]>W.U.y(e)-1:r[e]<W.B.y(e)+1))q=0}if(!q){const L=IDC.rsiFig(D,e,P).map(w=>({dcr:1,etei:1,dso:-1,ete:-1})[w.k]||0);q=L.length&&L.every(w=>w===L[0])?L[0]:0}V.rsirot=q;
    V.plan=Y.pl!=null?Y.pl:planH(H,p)}
  return {V:CAL.map(k=>V[k]>0?'+':V[k]<0?'-':'0').join(''),rs:Math.round(D.rsi[e])}}
/* le décor de l'entrée, en chiffres : élan sur 1 h et 4 h (en bougies moyennes, + = dans le sens du trade), fois où chaque ligne a déjà tenu, âge et pente de la figure, volume de la dernière bougie */
function decor(A,F,s,p,t,at){const e=A.length-1,h=APC.H(F,t),n=[0,0],der=[-99,-99];let i=e;while(i>0&&A[i-1].t>=F.ta)i--;const i0=i;for(;i<=e;i++){const k=A[i],U=haut(F,k.t),B=bas(F,k.t),z=.08*(U-B);if(!(U>B))continue;if((s>0?k.l<=B+z:k.h>=U-z)){if(i-der[0]>3)n[0]++;der[0]=i}if((s>0?k.h>=U-z:k.l<=B+z)){if(i-der[1]>3)n[1]++;der[1]=i}}
  const v=A.slice(Math.max(0,e-40),e).map(k=>k.v).filter(x=>x>0).sort((a,b)=>a-b),m=v.length?v[v.length>>1]:0,r2=x=>isFinite(x)?Math.round(x*100)/100:null;return {m1:r2(s*(p-A[Math.max(0,e-3)].c)/at),m4:r2(s*(p-A[Math.max(0,e-15)].c)/at),nt:n[0],nu:n[1],ag:e-i0+1,pe:r2(s*(F.u.m+F.d.m)/2*(t-F.ta)/h),vr:m>0?r2(A[e].v/m):null}}

/* ---------- un trade : une entrée, trois stops, huit sorties ---------- */
const jambe=(P,st,t)=>({P,st,t,r:Array(NV).fill(0),w:Array(NV).fill('.')});export const ouverte=w=>w==='.'||w==='m'||w==='M';
/* une minute. s stop · p moitié puis stop · e moitié puis sortie à l'entrée · c ligne d'en face · d tout à mi-course · t temps écoulé · k ligne cassée par une clôture · m premier TP partiel pris, le reste court · M les deux sont pris */
function minute(G,ev,m,entree){const s=ev.s,F=ev.F,t=m.t,L=s>0?m.l:-m.h,H=s>0?m.h:-m.l,O=s*m.o,cb=s*(s>0?haut(F,t):bas(F,t)),P=G.P,D=cb-P;let reste=0;
  for(let k=0;k<NS;k++)for(let x=0;x<NX;x++){const i=ix(k,x),w=G.w[i];if(!ouverte(w))continue;const S=SORT[x],ri=P-G.st[k],pr=w==='.'?1:w==='m'?1-S.p:1-S.p-S.p2,sl=w!=='.'&&S.be?P:G.st[k];
    /* le stop d'abord, le cas le moins favorable ; si la minute ouvre déjà au-delà, il part à ce prix-là */
    if(L<=sl){G.r[i]+=pr*((entree?sl:Math.min(sl,O))-P)/ri;G.w[i]=w==='.'?'s':S.be?'e':'p';continue}
    if(entree){reste++;continue}let q=pr;
    if(w==='.'&&S.a){const y=P+S.a*D;if(D>0&&H>=y){G.r[i]+=S.p*(y-P)/ri;if(S.p===1){G.w[i]='d';continue}G.w[i]='m';q=1-S.p}}
    if(S.a2&&G.w[i]==='m'){const y=P+S.a2*D;if(D>0&&H>=y){G.r[i]+=S.p2*(y-P)/ri;G.w[i]='M';q=1-S.p-S.p2}}
    if(H>=cb){G.r[i]+=q*(cb-P)/ri;G.w[i]='c';continue}
    if(t>=ev.fin){G.r[i]+=q*(s*m.c-P)/ri;G.w[i]='t';continue}reste++}
  return reste}
/* suivi de la version en place, pour l'écran : heure de la moitié prise, heure et prix de sortie */
function suivi(E,ev,m){const c=E.champ,G=ev.L[c.e];if(!G)return;const i=ix(c.s,c.x),w=G.w[i],a=ev.a;if(a.v!==c.id){a.v=c.id;a.w='';}if(w===a.w)return;if(w==='m'||w==='M'){a.tm=a.tm||m.t;if(w==='M')a.t2=a.t2||m.t}else if(!ouverte(w)){if(SORT[c.x].a&&!a.tm&&w!=='s'&&w!=='t')a.tm=m.t;a.tf=m.t}a.w=w}

/* 28 déc., soir : le plus haut qu'a valu le trade de la version en place, minute après minute, jusqu'à sa sortie (pour comparer avec ce qu'il a donné à la fin) */
function sommet(E,ev,m){const c=E.champ,G=ev.L[c.e];if(!G||ev.mf)return;const i=ix(c.s,c.x),w=G.w[i],S=SORT[c.x],s=ev.s,ri=G.P-G.st[c.s];if(!(ri>0))return;const v=ouverte(w)?G.r[i]+(w==='m'?1-S.p:w==='M'?1-S.p-S.p2:1)*(s>0?m.h-G.P:-m.l-G.P)/ri:G.r[i];if(!(v<=ev.mx)){ev.mx=v;ev.mt=m.t}if(!ouverte(w))ev.mf=1}
/* ce que vaut ce trade au prix donné, en R : ce qui est déjà pris, plus le reste ; rien s'il est fermé */
export function valeur(E,ev,px){const c=E.champ,G=ev.L[c.e];if(!G)return null;const i=ix(c.s,c.x),w=G.w[i],S=SORT[c.x],ri=G.P-G.st[c.s];if(!ouverte(w)||!(ri>0)||!(px>0))return null;return G.r[i]+(w==='m'?1-S.p:w==='M'?1-S.p-S.p2:1)*Math.max(w!=='.'&&S.be?0:-1,(ev.s*px-G.P)/ri)}

/* 28 déc. (un long sur un drapeau baissier n'a pas de sens) : un drapeau ne se joue que dans le sens qu'il annonce. Les autres figures se jouent des deux côtés */
export const joue=(F,s)=>F.fam!=='drp'&&F.fam!=='ret'||F.s===s;
/* trois stops : juste derrière la ligne ; derrière la dernière mèche ; derrière toute la figure (prix × sens). A : bougies fermées */
export function stops(A,F,s,p,t,at){const e=A.length-1,lo=j=>s>0?A[j].l:-A[j].h,P=s*p,st=[P-Math.max(.35*at,.1*APC.H(F,t))];let k=null;for(let j=e-3;j>e-140&&j>3;j--){let ok=true;for(let g=1;g<=3&&ok;g++)if(lo(j-g)<lo(j)||lo(j+g)<lo(j))ok=false;if(ok&&A[j].t>=F.ta-2*MS){k=j;break}}
  st[1]=k!=null?Math.min(lo(k)-.15*at,P-.35*at):P-.6*at;let mn=Infinity;for(let j=e;j>=0&&A[j].t>=F.ta;j--)mn=Math.min(mn,lo(j));st[2]=Math.min(isFinite(mn)?mn-.15*at:P-at,st[1]);return st}
function entre(E,q,X,F,s,p,m,n,es){const A=X.b,e=A.length-1,t=m.t;if(e<120||APC.avance(F,t)>.85)return null;const at=APC.atr(A.slice(-21)),h=APC.H(F,t);if(!(at>0)||!(h>0))return null;
  const b15=Math.floor(t/Q15)*Q15,bk=Math.floor(t/MS)*MS,c0=X.cur&&X.cur.t===bk?X.cur:null,part={t:bk,o:c0?c0.o:m.o,h:Math.max(c0?c0.h:-Infinity,m.o,p),l:Math.min(c0?c0.l:Infinity,m.o,p),c:p,v:c0?c0.v:0};
  const P=s*p,st=stops(A,F,s,p,t,at);
  const pa=paris(t),am=E.amb[b15],pc=(u,d)=>u+d>9?Math.round(100*u/(u+d)):null;let vj=0;for(let j=Math.max(0,e+1-Math.round(864e5/MS));j<=e;j++)vj+=A[j].v;
  const ev={id:`${q}|${t/MIN}|${s}|${n}`,q,t,s,p,n,F:jsonF(F),st,at,h:r3(h/p*100),am:am?pc(am[0],am[1]):null,ac:am?(q.includes(':')?pc(am[2],am[3]):pc(am[0]-am[2],am[1]-am[3])):null,j1:X.dj!==pa.j?1:0,hr:pa.h,lv:Math.round(10*Math.log10(Math.max(1,vj))),av:Math.round(100*APC.avance(F,t)),
    fin:Math.min(F.tx,t+96*MS),z:null,lt:null,tc:0,e1:0,lw:P,L:[jambe(P,st,t),null],a:{v:'',w:'',tm:0,tf:0},d:decor(A,F,s,p,t,at),...avis(A.slice(-500).concat([part]),p,F,{L:A.concat([part]),pl:E.pl?E.pl[q]:undefined,f:{5:3,60:4,240:6}[UNITE]})};{const z=E.amb[b15-4*Q15],y=z?pc(z[0],z[1]):null;ev.da=ev.am!=null&&y!=null?ev.am-y:null}
  /* les autres unités voient-elles une ligne au même endroit ? un bit par unité */if(E.autres)ev.yx=E.autres(q,t,s,p,h);
  /* un essai (retour sur la ligne) : suivi à part, il ne prend la place d'aucun trade */if(es){ev.es=1;X.ev.push(ev);minute(ev.L[0],ev,m,true);suivi(E,ev,m);X.main2=ouverte(ev.L[0].w[REF])?ev.id:null;return ev}
  X.dj=pa.j;X.ev.push(ev);suisR(X,0,s,p,h,t);if(E.trace)E.trace.push(structuredClone(ev));/* essais seulement */minute(ev.L[0],ev,m,true);suivi(E,ev,m);X.main=ouverte(ev.L[0].w[REF])?ev.id:null;if(!X.main)X.pas=Math.max(t+MIN,ev.t+MS);return ev}

/* ---------- la règle du jour : les rebonds et les cassures vont-ils au bout ? ----------
   À chaque ligne touchée (rebond) et à chaque ligne cassée par une clôture (cassure), deux bornes à égale distance : un quart de la figure. Au hasard, ce serait une fois sur deux.
   Aucun lien avec les trades, leurs résultats ou l'apprentissage. E.rj : [minute, 0 rebond ou 1 cassure, 1 action ou 0 crypto, sens, 1 réussi] */
const suisR=(X,k,s,p,h,t)=>{if(h>0&&p>0)(X.rj=X.rj||[]).push({k,s,p,q:.25*h,t,f:t+24*MS})};
function avanceR(E,q,X,m){if(!X.rj||!X.rj.length)return;X.rj=X.rj.filter(o=>{if(m.t<=o.t)return true;const h=o.s>0?m.h>=o.p+o.q:m.l<=o.p-o.q,b=o.s>0?m.l<=o.p-o.q:m.h>=o.p+o.q;if(!h&&!b)return m.t<o.f;if(h!==b)E.rj.push([Math.round(m.t/MIN),o.k,q.includes(':')?1:0,o.s,h?1:0]);return false})}

/* un trade ouvert avance d'une minute */
function avance(E,q,X,ev,m){const s=ev.s,H=s>0?m.h:-m.l,L=s>0?m.l:-m.h,cb=s*(s>0?haut(ev.F,m.t):bas(ev.F,m.t)),P=s*ev.p,av=ev.L[0].w[REF];ev.lw=Math.min(ev.lw,L);if(H>=cb){if(ev.z==null)ev.z=1;if(!ev.tc)ev.tc=m.t}if(ev.lt==null&&H>=(P+cb)/2)ev.lt=1;
  minute(ev.L[0],ev,m,false);if(ev.L[1])minute(ev.L[1],ev,m,false);suivi(E,ev,m);sommet(E,ev,m);const ap=ev.L[0].w[REF];if(X.main2===ev.id&&!ouverte(ap))X.main2=null;
  if(ouverte(av)&&!ouverte(ap)&&X.main===ev.id){X.main=null;X.pas=Math.max(m.t+MIN,ev.t+MS);
    /* ping-pong : arrivé en face, on repart dans l'autre sens, à la même minute */if(ap==='c'&&ev.n<PMAX&&m.t>=E.depart&&joue(ev.F,-s))entre(E,q,X,ev.F,-s,s*cb,m,ev.n+1)}}
const fini=(ev,t)=>!ev.L[0].w.some(ouverte)&&(t>=ev.fin||ev.e1>1&&(!ev.L[1]||!ev.L[1].w.some(ouverte))&&ev.z!=null&&ev.lt!=null);
export function ligne(ev,t){const G=ev.L[1],o={q:ev.q,t:ev.t,s:ev.s,k:ev.F.key,fs:ev.F.s,w:ev.F.w,n:ev.n,h:ev.h,r:ev.st.map(x=>r3((ev.s*ev.p-x)/ev.at)),rp:ev.st.map(x=>sig((ev.s*ev.p-x)/ev.p*100,4)),am:ev.am,ac:ev.ac,j1:ev.j1,hr:ev.hr,lv:ev.lv,av:ev.av,da:ev.da,rs:ev.rs,...ev.d,z:ev.z,lt:ev.lt,R:ev.L[0].r.map(r3),W:ev.L[0].w.join(''),V:ev.V,f:t};if(ev.es)o.es=1;if(ev.yx!=null)o.yx=ev.yx;if(ev.hi)o.hi=1;if(ev.mx!=null){o.mx=r3(ev.mx);o.mt=ev.mt}if(G){o.t1=G.t;o.R1=G.r.map(r3);o.W1=G.w.join('')}return o}

/* ---------- le retour sur la ligne ---------- 28 déc., soir : « Une ligne casse ? EYE attend que le prix revienne la toucher de l'autre côté, puis entre dans le sens de la cassure. »
   La ligne cassée devient un appui ; l'objectif est une hauteur de figure plus loin (celle du début de la figure, au plus deux fois et demie celle du moment). Un essai : compté à part, il ne touche ni aux autres trades, ni à l'apprentissage */
function casse(X,d,k,fin,at){const F=X.F,h=APC.H(F,k.t),ht=Math.max(h,Math.min(2.5*h,APC.H(F,F.ta)));if(!(h>0)||!(ht/k.c*100>=.6))return;const l=d>0?F.u:F.d,w={t:l.t,v:l.v+d*ht,m:l.m};X.rt={d,at,t:fin,fin:fin+32*MS,el:0,F:{key:'ret',fam:'ret',s:d,st:'form',u:d>0?w:{...l},d:d>0?{...l}:w,ta:F.ta,tx:LOIN,ms:MS,h0:ht,C:[],w:F.w||0}}}
function retour(E,q,X,m){const r=X.rt,F=r.F,d=r.d;if(m.t<r.t)return;if(m.t>r.fin){X.rt=null;return}const l=d>0?bas(F,m.t):haut(F,m.t),y=d*l,H=d>0?m.h:-m.l,L=d>0?m.l:-m.h;/* d'abord un vrai départ (six dixièmes de bougie moyenne), sinon ce n'est pas un retour ; rentré dans la figure avant ça : fausse cassure */if(!r.el){if(L<=y-.35*r.at)X.rt=null;else if(H-y>=.6*r.at)r.el=1;return}
  if(L<=y){if(d*m.o>y&&!X.main2&&!X.dort&&m.t>=E.depart&&!X.ev.some(e=>e.t===m.t)){const ev=entre(E,q,X,F,d,l,m,1,1);if(ev)ev.tb=r.t}X.rt=null}}
/* ---------- fin d'une bougie de 15 min ---------- */
function cloture(E,q,X){const k=X.cur;X.cur=null;const A=X.b;if(A.length){/* trou (ne devrait pas arriver : les minutes se suivent) : bougies plates */let l=A[A.length-1];while(k.t-l.t>MS){l={t:l.t+MS,o:l.c,h:l.c,l:l.c,c:l.c,v:0};A.push(l)}}A.push(k);if(A.length>NB+80)A.splice(0,A.length-NB);X.lb=k.t;const fin=k.t+MS;if(X.F&&fin>=E.depart&&A.length>30){const at_=APC.atr(A.slice(-21)),d=APC.cassee(X.F,k,at_);if(d){suisR(X,1,d,k.c,APC.H(X.F,k.t),fin-MIN);if(E.retour)casse(X,d,k,fin,at_)}}
  for(const ev of X.ev){if(k.t<Math.floor(ev.t/MS)*MS)continue;const s=ev.s,B=s>0?bas(ev.F,k.t):haut(ev.F,k.t),h=APC.H(ev.F,k.t),y=s*(k.c-B)/h,cas=s*(k.c-B)<-.15*ev.at;if(cas){if(ev.z==null)ev.z=0;if(ev.lt==null)ev.lt=0;for(const G of ev.L)if(G)for(let st_=0;st_<NS;st_++)for(let x=0;x<NX;x++){const i=ix(st_,x);if(!SORT[x].cs||!ouverte(G.w[i]))continue;G.r[i]+=(G.w[i]==='m'?1-SORT[x].p:1)*(s*k.c-G.P)/(G.P-G.st[st_]);G.w[i]='k'}suivi(E,ev,{t:fin-MIN})}
    /* deuxième façon d'entrer : attendre que la bougie rejette la ligne (celle du contact, sinon la suivante) */
    if(ev.e1<2){if(fin>=ev.fin||cas||!(h>0)||y>.35)ev.e1=2;else if(y>.05&&s*(k.c-k.o)>0){const P=s*k.c,s0=Math.min(s*B,ev.lw)-.15*ev.at;ev.L[1]=jambe(P,[s0,Math.min(ev.st[1],s0),Math.min(ev.st[2],s0)],fin);ev.e1=2}else ev.e1++}}
  /* figures déjà vues : ont-elles annoncé le bon sens, leurs lignes ont-elles tenu ? */
  X.fg=X.fg.filter(f=>{if(k.t<f.t+MS)return true;f.i++;if(f.sy==null){const b=f.s>0?k.h>=f.c+2*f.at:k.l<=f.c-2*f.at,m=f.s>0?k.l<=f.c-2*f.at:k.h>=f.c+2*f.at;if(b||m)f.sy=b&&m?-1:b?1:0}if(f.F&&f.br==null)f.br=k.t>=f.F.tx?0:(APC.cassee(f.F,k,f.at)*f.s||null);
    if(f.i>=96||f.sy!=null&&(!f.F||f.br!=null)){E.sortie.push({g:1,q,t:f.t+MS,k:f.k,st:f.st,s:f.s,sy:f.sy===-1?null:f.sy,br:f.br,x:f.x,f:fin});return false}return true});
  detecte(E,q,X)}
/* quelle figure en ce moment ? (dernière bougie fermée) */
export function detecte(E,q,X){const A=X.b,k=A[A.length-1],fin=k.t+MS;X.F=null;X.nc=0;const b=A.slice(-FEN);let vz=0;for(const z of b)if(z.h===z.l)vz++;X.pl=vz;if(b.length<120||vz>90)return;
  const at=APC.atr(A.slice(-21)),P=sdFind(b);
  for(const p of P){if(p.stage!=='form'&&p.stage!=='conf')continue;const s=p.s>0?1:p.s<0?-1:0,av=X.vu[p.key];X.vu[p.key]=k.t;if(!s||av!=null&&k.t-av<=8*MS||fin<E.depart)continue;let F=p.stage==='form'?APC.figure(p,b,MS,0):null,x=null;if(F&&APC.cassee(F,k,at))F=null;if(F){x=(k.c-bas(F,k.t))/APC.H(F,k.t);if(s<0)x=1-x;x=Math.round(x*100)/100;F=jsonF(F)}X.fg.push({t:k.t,k:p.key,st:p.stage,s,c:k.c,at,sy:null,br:null,x,F,i:0})}
  for(const c in X.vu)if(k.t-X.vu[c]>96*MS)delete X.vu[c];
  const bon=z=>APC.H(z,fin)/k.c*100>=.6&&!APC.cassee(z,k,at);let F=figures(b,P).find(bon)||figuresL(A,bon);if(!F){const c=canal(A);if(c&&bon(c))F=c}if(F)X.F=jsonF(F)}

/* ---------- un actif : ses nouvelles minutes, une par une ---------- */
export function traite(E,q,X,M){for(const m of M){if(m.t<=X.lm)continue;const b=Math.floor(m.t/MS)*MS;if(X.cur&&X.cur.t!==b)cloture(E,q,X);avanceR(E,q,X,m);
    /* 1. les trades ouverts */for(const ev of X.ev.slice())if(ev.t<m.t)avance(E,q,X,ev,m);
    /* 2. le prix touche-t-il une ligne ? (en venant de l'intérieur de la figure) */
    if(!X.main&&X.F&&!X.nc&&!X.dort&&m.t>=X.pas&&m.t>=E.depart){const U=haut(X.F,m.t),B=bas(X.F,m.t);if(!(U>B)||m.o>=U||m.o<=B)X.nc=1;else{const x=m.l<=B,y=m.h>=U;if(x&&y)X.nc=1;else if((x||y)&&joue(X.F,x?1:-1)&&!entre(E,q,X,X.F,x?1:-1,x?B:U,m,1))X.nc=1}}
    if(X.rt)retour(E,q,X,m);
    X.ev=X.ev.filter(ev=>{if(!fini(ev,m.t))return true;E.sortie.push(ligne(ev,m.t));montre(E,ev);return false});
    /* 3. la bougie en cours */const c=X.cur;if(c){c.h=Math.max(c.h,m.h);c.l=Math.min(c.l,m.l);c.c=m.c;c.b+=m.b;c.v=c.b*m.c}else X.cur={t:b,o:m.o,h:m.h,l:m.l,c:m.c,b:m.b,v:m.v};X.lm=m.t;if(m.t+MIN===b+MS)cloture(E,q,X)}}
export const neuf=()=>({lm:0,lb:0,cur:null,b:[],F:null,nc:0,main:null,pas:0,dj:'',ev:[],fg:[],vu:{},pl:0,dort:0});

/* ---------- l'écran : un trade en quelques champs ---------- */
export function petit(E,ev){const c=E.champ,G=ev.L[c.e],i=ix(c.s,c.x);return {id:ev.id,q:ev.q,t:G?G.t:ev.t,s:ev.s,p:sig(G?ev.s*G.P:ev.p),k:ev.F.key,fs:ev.F.s,n:ev.n,nt:ev.d?ev.d.nt:0,j1:ev.j1,am:ev.am,sl:G?sig(ev.s*G.st[c.s]):null,w:G?G.w[i]:'',r:G?Math.round(100*G.r[i]):0,tm:ev.a.tm||0,...(ev.a.t2?{t2:ev.a.t2}:{}),tf:ev.a.tf||0,...(ev.mx!=null?{mx:Math.round(100*ev.mx),mt:ev.mt}:{}),...(ev.np?{np:1}:{}),...(ev.yx!=null?{yx:ev.yx}:{}),...(ev.tb?{tb:ev.tb}:{}),V:ev.V,F:{u:[ev.F.u.t,sig(ev.F.u.v,9),ev.F.u.m],d:[ev.F.d.t,sig(ev.F.d.v,9),ev.F.d.m],ta:ev.F.ta,tx:ev.F.tx}}}
function montre(E,ev){const o=petit(E,ev);if(o.w)(ev.es?(E.recE=E.recE||[]):E.rec).push(o)}

/* ---------- ambiance : combien d'actifs montent ou baissent depuis 4 h, à chaque quart d'heure ---------- */
function ambiance(E,L,T){const C=L.map(({q,X,M})=>{const m=new Map();for(const k of X.b.slice(-40))m.set(k.t+MS,k.c);for(const k of M)if((k.t+MIN)%MS===0)m.set(k.t+MIN,k.c);return [q.includes(':'),m]});
  for(let B=(E.ambT||Math.floor((T-MS)/MS)*MS)+MS;B<=T;B+=MS){let u=0,d=0,ua=0,da=0;for(const [a,m] of C){const x=m.get(B),y=m.get(B-H4);if(x==null||y==null||x===y)continue;if(x>y){u++;if(a)ua++}else{d++;if(a)da++}}E.amb[B]=[u,d,ua,da];E.ambT=B}
  for(const k in E.amb)if(T-k>5*864e5)delete E.amb[k]}

/* ---------- Hyperliquid : 1 200 points par minute et par adresse ---------- */
export function guichet(o={}){const W=[],API=o.api||'https://api.hyperliquid.xyz/info',BU=o.budget||1080,dodo=o.dodo||(ms=>new Promise(r=>setTimeout(r,ms))),fe=o.fetch||fetch,now=o.now||Date.now;const st={n:0,pts:0,ralenti:0};
  const f=async(corps,pts)=>{let att=12e3;for(let k=0;;k++){for(;;){const t=now();while(W.length&&t-W[0][0]>=6e4)W.shift();if(W.reduce((a,x)=>a+x[1],0)+pts<=BU)break;await dodo(250)}W.push([now(),pts]);st.n++;st.pts+=pts;
      try{const c=new AbortController(),z=setTimeout(()=>c.abort(),3e4);try{const r=await fe(API,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(corps),signal:c.signal});if(r.status===429){st.ralenti++;if(k>=6)throw Object.assign(new Error('429'),{dur:1});await dodo(att);att=Math.min(att*2,9e4);continue}if(!r.ok)throw new Error('réponse '+r.status);return await r.json()}finally{clearTimeout(z)}}
      catch(e){if(e.dur||k>=4)throw e;await dodo(2500*(k+1))}}};f.st=st;return f}
const boug=k=>({t:+k.t,o:+k.o,h:+k.h,l:+k.l,c:+k.c,b:+k.v,v:+k.v*+k.c});/* b : quantité ; v : en dollars, à la clôture, comme sur le dashboard */
export async function lit(hl,q,pas,de,a){const n=Math.ceil((a-de)/(pas==='1m'?MIN:MS)),r=await hl({type:'candleSnapshot',req:{coin:q,interval:pas,startTime:de,endTime:a-1}},20+Math.ceil(n/60));if(!Array.isArray(r))throw new Error('bougies illisibles');const O=[];let d=-1;for(const k of r.map(boug)){if(k.t<de||k.t>=a||k.t<=d||!(k.l>0)||!(k.h>=k.l))continue;d=k.t;O.push(k)}return O}
export async function univers(hl){const L=[];for(const dex of ['','xyz']){const r=await hl(dex?{type:'metaAndAssetCtxs',dex}:{type:'metaAndAssetCtxs'},20),U=r[0].universe,C=r[1];U.forEach((a,i)=>{if(a.isDelisted||!C[i])return;L.push({q:dex&&!a.name.includes(':')?dex+':'+a.name:a.name,v:+C[i].dayNtlVlm||0})})}return L}

/* ---------- fichiers ---------- */
const gz=o=>zlib.gzipSync(Buffer.from(typeof o==='string'?o:JSON.stringify(o)),{level:9}),dgz=f=>zlib.gunzipSync(fs.readFileSync(f)).toString();
/* bougies de 15 min, tous les actifs, dans un seul fichier binaire (gardé d'un passage à l'autre par le cache ; relu chez Hyperliquid s'il manque) */
export function gardeB(f,A){const T=[],B=[];for(const q in A){const b=A[q].b.slice(-NB);T.push([q,b.length]);const x=new Float64Array(b.length*6);b.forEach((k,i)=>{x[6*i]=k.t;x[6*i+1]=k.o;x[6*i+2]=k.h;x[6*i+3]=k.l;x[6*i+4]=k.c;x[6*i+5]=k.v});B.push(Buffer.from(x.buffer))}const h=Buffer.from(JSON.stringify(T)),l=Buffer.alloc(4);l.writeUInt32LE(h.length);fs.writeFileSync(f+'.tmp',zlib.gzipSync(Buffer.concat([l,h,...B]),{level:6}));fs.renameSync(f+'.tmp',f)}
export function lisB(f){const O={};try{const z=zlib.gunzipSync(fs.readFileSync(f)),n=z.readUInt32LE(0),T=JSON.parse(z.subarray(4,4+n).toString());let o=4+n;for(const [q,k] of T){const x=new Float64Array(k*6);Buffer.from(x.buffer).set(z.subarray(o,o+k*48));o+=k*48;const b=[];for(let i=0;i<k;i++)b.push({t:x[6*i],o:x[6*i+1],h:x[6*i+2],l:x[6*i+3],c:x[6*i+4],v:x[6*i+5]});O[q]=b}}catch(e){}return O}

export const DEPART_CHAMP={id:'v0',e:0,s:1,x:2,f:[]};
/* plans du graphique (fichier du collecteur, déjà public) : 1 long, -1 short, 0 attendre ; sans fichier frais, chaque plan est recalculé */
function plans(T){try{const j=JSON.parse(fs.readFileSync('data/feed.json','utf8')).proj,O={};if(!j||!j.by||!(T-j.at<3*36e5))return {};for(const q in j.by){const x=j.by[q],b=(x.open&&x.open.bias?x.open:x).bias;O[q]=b==='long'?1:b==='short'?-1:0}return O}catch(e){return {}}}
export function neufE(T){return {v:VER,depart:T,T:0,ambT:0,amb:{},A:{},rec:[],nb:0,nf:0,champ:DEPART_CHAMP,nuit:'',sortie:[]}}

/* ---------- un passage ---------- */
export async function passage({hl,T,dos,limite=15*6e4,mini=50,now=Date.now,dit=console.log,nuit=null,trace=null,yeux=null,retours=true}){const t0=now(),fE=path.join(dos,'etat.json.gz'),fB=path.join(dos,'bougies.bin');fs.mkdirSync(path.join(dos,'journal'),{recursive:true});
  /* un état illisible arrête tout : le compteur ne repart jamais de zéro par accident */
  const E=fs.existsSync(fE)?JSON.parse(dgz(fE)):neufE(T);if(E.v!==VER)throw new Error('version d’état inconnue');E.sortie=[];E.retour=retours?1:0;E.autres=null;E.Y=null;E.pl=plans(T);E.rj=(E.rj||[]).filter(o=>T-o[0]*MIN<30*36e5).slice(-1500);if(trace)E.trace=trace;if(!E.drp0){E.drp0=E.T?T:E.depart;for(const q in E.A){const F=E.A[q].F;if(F&&F.fam==='drp')E.A[q].F=null}}const B=lisB(fB),U=await univers(hl);if(U.length<mini)throw new Error('liste des actifs trop courte');
  const vol=new Map(U.map(z=>[z.q,z.v]));let relus=0,rates=0,annules=0,suite=0;const neufs=[];
  for(const q of vol.keys())if(!E.A[q]&&vol.get(q)>=VMIN)E.A[q]=neuf();
  for(const q in E.A){const X=E.A[q],v=vol.get(q);X.dort=v==null||v<VMIN*(X.dort?1.2:.7)?1:0;/* retiré de la cote, ou endormi sans rien d'ouvert */if(v==null||X.dort&&!X.ev.length){annules+=X.ev.length;delete E.A[q];continue}
    /* bougies gardées : seulement si elles s'arrêtent exactement où l'état s'arrête */const b=(B[q]||[]).filter(k=>k.t<=X.lb);X.b=b.length>=120&&b[b.length-1].t===X.lb?b:[]}
  /* bougies gardées trop courtes pour les grandes figures : complétées une fois, soixante actifs par passage, les plus échangés d'abord */
  let pleins=0;for(const q of Object.keys(E.A).filter(q=>{const X=E.A[q];return !X.p10&&X.b.length>=120&&X.b.length<NB-40}).sort((a,b)=>(vol.get(b)||0)-(vol.get(a)||0)).slice(0,60)){const X=E.A[q],a=X.b[0].t;try{const b=await lit(hl,q,'15m',a-(NB+10-X.b.length)*MS,a);X.b=b.concat(X.b);X.p10=1;pleins++}catch(e){rates++;if(e.message==='429')break}}
  const L=[],ordre=Object.keys(E.A).sort((a,b)=>E.A[a].lm-E.A[b].lm||(a<b?-1:1));
  for(const q of ordre){const X=E.A[q];if(now()-t0>limite){suite++;continue}
    try{if(X.lm&&T-X.lm>4900*MIN){/* trop en retard : les minutes n'existent plus */annules+=X.ev.length;Object.assign(X,neuf())}
      if(!X.b.length){const a=X.lb?X.lb+MS:Math.floor(T/MS)*MS,b=await lit(hl,q,'15m',a-(NB+20)*MS,a);relus++;if(b.length<30&&!X.ev.length){delete E.A[q];continue}X.b=b;X.p10=1;if(!X.lb){X.lb=b[b.length-1].t;X.lm=X.lb+MS-MIN;neufs.push(q)}}
      const M=X.lm+MIN<T?await lit(hl,q,'1m',X.lm+MIN,T):[];L.push({q,X,M})}catch(e){rates++;suite=e.message==='429'?suite+1:suite;if(rates>25&&rates>L.length)throw new Error('Hyperliquid ne répond pas : '+e.message)}}
  const tl=now();ambiance(E,L,T);/* actif lu pour la première fois : la figure du moment, sans aucun trade */for(const q of neufs)if(E.A[q])detecte(E,q,E.A[q]);
  /* les autres yeux avancent minute par minute avec celui-ci. S'ils tombent en panne, EYE continue sans eux */let Y=null;if(yeux)try{Y=await yeux({E,L,hl,T,dos,dit,vol,now,t0,limite})}catch(e){dit('autres yeux : '+e.message);E.autres=null}
  for(const {q,X,M} of L){if(Y)Y.avec(q,X,M);else traite(E,q,X,M)}
  E.T=T;const J=E.sortie;E.sortie=[];E.nb+=J.filter(o=>!o.g&&!o.es).length;E.nf+=J.filter(o=>o.g).length;
  /* journal : un fichier par jour, seulement des lignes ajoutées */const par={};for(const o of J){const d=new Date(o.f).toISOString().slice(0,10);(par[d]=par[d]||[]).push(JSON.stringify(o))}for(const d in par){const f=path.join(dos,'journal',d+'.jsonl.gz'),a=fs.existsSync(f)?dgz(f):'';fs.writeFileSync(f,gz(a+par[d].join('\n')+'\n'))}
  E.rec.sort((a,b)=>a.tf-b.tf);
  E.frais=J.filter(o=>!o.g&&!o.es);let N=null;if(nuit)N=nuit(E,T,dos,dit);if(Y)try{Y.fin(J.filter(o=>o.es))}catch(e){dit('autres yeux, fin : '+e.message)}
  E.rec=E.rec.slice(-160);const ecran=ecrit(E,T,N);fs.writeFileSync(path.join(dos,'eye.json'),JSON.stringify(ecran));try{fs.writeFileSync(path.join(dos,'mini.json'),JSON.stringify(jour24(E,T)))}catch(e){dit('petits graphiques : '+e.message)}gardeB(fB,E.A);
  const S={...E,trace:undefined,pl:undefined,frais:undefined,autres:undefined,Y:undefined,A:Object.fromEntries(Object.entries(E.A).map(([q,X])=>{const {b,...r}=X;return [q,r]}))};fs.writeFileSync(fE+'.tmp',gz(S));fs.renameSync(fE+'.tmp',fE);
  const ouverts=Object.values(E.A).reduce((a,X)=>a+X.ev.length,0),fig=Object.values(E.A).filter(X=>X.F).length;
  dit(`actifs ${Object.keys(E.A).length} · figures suivies ${fig} · trades en cours ${ouverts} · finis dans ce passage ${J.filter(o=>!o.g&&!o.es).length}, en tout ${E.nb} · figures jugées ${E.nf} · bougies relues ${relus}, complétées ${pleins}, ratés ${rates}, remis au prochain ${suite}, annulés ${annules} · demandes ${hl.st?hl.st.n:0}, ralentis ${hl.st?hl.st.ralenti:0} · lecture ${Math.round((tl-t0)/1000)} s, calcul ${Math.round((now()-tl)/1000)} s`);
  return {E,J,ecran}}

/* ---------- ce que lit la page ---------- */
const C1='!#$%&()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[]^_`abcdefghijklmnopqrstuvwxyz{|}~',N1=C1.length;/* un caractère par prix pour les petits graphiques, deux pour ceux qui portent une figure */
export function serre(K,deux){let lo=Infinity,hi=-Infinity;for(const k of K){lo=Math.min(lo,k.l);hi=Math.max(hi,k.h)}const d=hi-lo||hi*1e-6||1,n=deux?N1*N1-1:N1-1,c=v=>{const x=Math.max(0,Math.min(n,Math.round((v-lo)/d*n)));return deux?C1[Math.floor(x/N1)]+C1[x%N1]:C1[x]};return [sig(lo,9),sig(hi,9),K.map(k=>c(k.o)+c(k.h)+c(k.l)+c(k.c)).join('')]}
export const groupe=(b,g)=>{const O=[];for(let i=b.length%g?b.length%g-g:0;i<b.length;i+=g){const L=b.slice(Math.max(0,i),i+g);if(L.length)O.push({t:L[0].t,o:L[0].o,h:Math.max(...L.map(k=>k.h)),l:Math.min(...L.map(k=>k.l)),c:L[L.length-1].c})}return O};
/* 24 h de clôtures de 15 min pour chaque actif, un caractère par prix : la vue « Tout le marché » affiche tous ses petits graphiques d'un coup (28 déc.) */
export function jour24(E,T){const M={};for(const q in E.A){const X=E.A[q],b=(X.b||[]).concat(X.cur?[X.cur]:[]).slice(-97);if(b.length<8)continue;const c=b.map(k=>k.c),lo=Math.min(...c),hi=Math.max(...c),d=hi-lo||hi*1e-6||1;M[q]=[sig(lo,9),sig(hi,9),c.map(v=>C1[Math.max(0,Math.min(N1-1,Math.round((v-lo)/d*(N1-1))))]).join('')]}return {v:1,t:T,M}}
export function ecrit(E,T,N){const M=[],O=[];for(const q in E.A){const X=E.A[q],b=X.b.concat(X.cur?[X.cur]:[]);if(b.length<20)continue;const main=X.ev.find(e=>e.id===X.main),F=main?main.F:X.F,x={q};
    if(F){let i=b.findIndex(k=>k.t>=F.ta);if(i<0)i=b.length-40;const n=b.length-i,j=Math.max(0,i-Math.max(4,Math.round(n*.12))),g=Math.max(1,Math.ceil((b.length-j)/64)),K=groupe(b.slice(j),g);x.g=g;x.t=b[b.length-1].t+MS;x.b=serre(K,1);x.F=[F.key,F.s,[F.u.t,sig(F.u.v,9),F.u.m],[F.d.t,sig(F.d.v,9),F.d.m],F.ta,F.tx>=LOIN?0:Math.round(F.tx),F.C.filter(c=>c[0]>=K[0].t)]}else x.b=serre(b.slice(-24),0);
    if(X.pl>90)x.d=1;if(x.F&&E.Y&&E.Y[q])x.y=E.Y[q];/* lignes vues aussi par une autre unité : [celle du haut, celle du bas], un bit par unité */M.push(x);for(const e of X.ev){if(e.es)continue;const p=petit(E,e);if(p.w)O.push(p)}}
  const h=Object.entries(E.amb).map(([t,a])=>[+t,a[0],a[1]]).sort((a,b)=>a[0]-b[0]).slice(-96);
  return {v:1,maj:T,depart:E.depart,nb:E.nb,nf:E.nf,na:M.length,amb:h,champ:E.champ,M,O:O.sort((a,b)=>b.t-a.t),R:E.rec.slice().reverse(),rj:E.rj||[],tot:E.tot||null,N:N||E.N||null}}
