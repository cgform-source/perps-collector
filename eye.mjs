// EYE : trade en fictif, à la façon d'un trader de figures, toutes les figures de tous les marchés d'Hyperliquid, note chaque résultat et s'améliore chaque nuit.
// Bougies publiques uniquement : aucun compte, aucune clé, aucun ordre, rien de personnel.
// Compteur à zéro au lancement : seul ce qui se passe après compte. Rien n'est jamais jugé sur le passé.
//
// Un passage (toutes les 30 min environ) : bougies 1 min depuis le dernier passage, une par une et dans l'ordre, jamais la suite en avance.
//   figure en formation (triangle, biseau, drapeau, sinon canal) → prix sur une ligne = entrée → plusieurs stops et plusieurs sorties suivis en même temps → résultat en « R » (1 R = le risque).
import fs from 'node:fs'; import path from 'node:path'; import zlib from 'node:zlib';
import {PRINC} from './eye_unite.mjs'; import * as RG from './eye_regl.mjs'; import {sdFind,rotForme,rotTri,rotDots,SDN,IDC,VIC,APC,MCC,RGSC,rgFind} from './eye_calc.mjs'; import {agenda,gene,presse,neufM,pointe,grande,avanceG,finMesures,ecranM,partF,titres,sensNews} from './eye_mesures.mjs';

/* l'unité de cette copie de la machine : 15 min, sauf « ?u=60 » dans l'adresse du module. Les autres yeux d'EYE (5 min, 1 h, 4 h, voir eye_yeux.mjs) sont la même machine, sur d'autres bougies */
export const UNITE=+(/[?&]u=(\d+)/.exec(import.meta.url)||[0,PRINC])[1];
export const VER=1,MIN=6e4,Q15=9e5,MS=UNITE*MIN,H4=144e5,NB=1000,FEN=288,PMAX=8,VMIN=5e4;
/* sorties : a = où (part du chemin vers la ligne d'en face), p = part vendue là, a2 et p2 = le deuxième TP partiel, be = le stop remonte à l'entrée après le premier, cs = tout sortir si une bougie de 15 min ferme au-delà de la ligne.
   28 déc., nuit : EYE trade comme un trader humain : f = TP posés à l'entrée, à prix fixe, comme de vrais ordres ; sv = après le premier TP partiel, le stop suit le prix, à tant de bougies moyennes du plus haut ; nt = pas de TP final, on laisse courir ; d = la même sortie avec la ligne qui bouge, pour les trades d'avant.
   29 déc. : avant le premier TP partiel aussi. bg = le stop passe à l'entrée dès que le gain vaut tant de fois le risque ; se = le stop suit le plus haut dès l'entrée, à tant de fois le risque ; hz = tout sortir au bout de tant de minutes ; to = quand le marché tourne contre un trade en gain, le stop remonte pour garder cette part du gain */
export const SORT=[{},{a:.5,p:.5},{a:.5,p:.5,be:1},{a:.4,p:.5,be:1},{a:.6,p:.5,be:1},{a:.5,p:1},{a:.5,p:.5,be:1,cs:1},{a:1/3,p:1/3,a2:2/3,p2:1/3,be:1},{a:.5,p:.5,be:1,f:1,d:2},{f:1,d:0},{a:.5,p:.5,f:1,d:1},{a:.5,p:.5,be:1,f:1,sv:1.5,d:2},{a:.5,p:.5,be:1,f:1,sv:1.5,nt:1,d:2},{a:1/3,p:1/3,a2:2/3,p2:1/3,be:1,f:1,d:7},{a:.5,p:.5,be:1,f:1,bg:.5,d:8},{a:.5,p:.5,be:1,f:1,bg:1,d:8},{a:.5,p:.5,be:1,f:1,se:1,d:8},{a:.5,p:.5,be:1,f:1,hz:240,d:8},{a:.5,p:.5,be:1,f:1,bg:1,to:.5,d:15}],NS=3,NX=SORT.length;
/* les choix offerts dans le dashboard, suivis minute par minute avec leur heure de sortie : d'autres stops (a : en bougies moyennes, p : en % du prix) avec les TP posés, puis d'autres sorties (x) avec le stop d'EYE. Ils ne changent rien à ce que fait EYE */
export const CHX=[['a',.5],['a',1],['a',1.5],['a',2.5],['p',.3],['p',.5],['p',1],['p',1.5],['p',2],['x',9],['x',13],['x',11],['x',12],['x',14],['x',15],['x',16],['x',17]],XP=8;
/* place d'un résultat (stop s, sortie x) : une sortie ajoutée plus tard se met à la suite, les anciens résultats restent lisibles */
export const ix=(s,x)=>x<6?s*6+x:18+(x-6)*3+s,NV=ix(NS-1,NX-1)+1,REF=ix(1,0);
/* la sortie en place pour ce trade : la même qu'EYE, ou sa version d'avant si le trade a commencé avant elle. [place, sortie] */
export const ixv=(w,c)=>{let x=c.x,i=ix(c.s,x);if(w&&w[i]===undefined&&SORT[x].d!=null){x=SORT[x].d;i=ix(c.s,x)}return [i,x]};
/* 29 déc., midi : en place tout de suite, plus à l'essai. Jamais contre le marché, et rien pendant qu'il tourne ; le stop passe à l'entrée dès que le gain vaut le risque ; si le marché tourne contre un trade en gain, la moitié du gain est gardée.
   Un trade déjà ouvert quand une règle arrive finit avec sa sortie à lui (xo) et reste compté (dj). Une figure en pause (eye_nuit.mjs) : le trade est suivi, pas compté (pz) */
/* 30 déc. : plus « jamais contre le marché », seulement « rien pendant qu'il tourne ». Les rebonds à l'intérieur d'une figure se font dans les deux sens, même quand le marché baisse */export const BASE=[['mq','>=',-1]],BASEX=18,TOUR=.1;
/* 29 déc. : autour de l'ouverture US, EYE n'ouvre rien, même pour apprendre. En minutes depuis 9 h 30 à New York : 1 = de 15 h 15 à 16 h à Paris */
export const OUV=[null,[-15,30]],CRENEAU=1;const NYF=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hour:'2-digit',minute:'2-digit',hourCycle:'h23',weekday:'short'}),MO=new Map();
export function minO(t){const k=Math.floor(t/Q15);let v=MO.get(k);if(v===undefined){const o={};NYF.formatToParts(new Date(k*Q15)).forEach(p=>o[p.type]=p.value);v=['Sat','Sun'].includes(o.weekday)?null:+o.hour*60+ +o.minute-570;if(MO.size>9000)MO.clear();MO.set(k,v)}return v==null?null:v+Math.floor((t-k*Q15)/MIN)}
export const dansO=(i,t)=>{const z=OUV[i||0];if(!z)return false;const m=minO(t);return m!=null&&m>=z[0]&&m<z[1]};
/* aucun nouveau trade en bout de triangle : la limite, en % du chemin vers la pointe */export const PTE=[0,66,50,75,66,70],LIMITE=5/* 31 déc. : 70 %, triangles et biseaux */;
/* le marché au quart d'heure t : s son sens (1 monte, -1 baisse, 0 partagé), to s'il est en train de tourner.
   Le sens : la part des tokens qui montent sur 4 h (58 ou plus, 42 ou moins). Partagé : le mouvement moyen des deux dernières heures. Il tourne quand ces deux heures vont dans l'autre sens que les quatre : le signal arrive une à deux heures avant que la part sur 4 h bascule */
/* fam : 1 les actions et les indices, 0 la crypto, rien : tout ensemble. 29 déc. : les deux ne vont pas toujours dans le même sens, chaque trade est jugé avec sa famille */
/* 2 : ce qui suit sa propre route (matières premières, devises, fonds inversé) : pas de sens de marché, les deux côtés sont permis */
const SEULS=/:(GOLD|SILVER|PLATINUM|PALLADIUM|COPPER|ALUMINI?UM|CL|OIL|BRENTOIL|BRENT|WTI|NATGAS|GAS|CORN|WHEAT|COFFEE|COCOA|SUGAR|NICKEL|ZINC|XAU|XAG|EUR|JPY|GBP|CHF|KRW|CNH|AUD|CAD|BRL|MXN|DXY|SOXS)$/;
export const famille=q=>!q.includes(':')?0:SEULS.test(q)?2:1;
export function marcheA(E,t,fam){const a=E.amb[Math.floor(t/Q15)*Q15];if(!a)return null;if(fam===2)return {s:0,to:0,p:50,m:null,u:0,d:0};const [u,d]=fam==null?a:fam?[a[2],a[3]]:a[7]!=null?[a[7],a[8]]:[a[0]-a[2],a[1]-a[3]],n=u+d,p=n>9?Math.round(100*u/n):50,m=fam==null?a[4]:a[fam?5:6]??a[4],s=p>=58?1:p<=42?-1:0;return {s:s||(m>TOUR?1:m<-TOUR?-1:0),to:s&&m!=null&&m*s<-TOUR?1:0,p,m,u,d}}
/* ce que le marché dit d'un trade : 1 avec lui, 0 partagé, -1 contre, -2 il est en train de tourner */
export const avisM=(E,t,s,q)=>{const m=marcheA(E,t,famille(q));return m?m.to?-2:m.s*s:null};
/* le marché est-il clairement avec ce trade ? 1 oui, -1 clairement contre, 0 incertain : la majorité ne suit pas, il est en train de tourner, ou ce marché n'en a pas (matières premières). Un simple rebond moyen ne suffit pas */
export const clairM=(E,t,s,q)=>{const m=marcheA(E,t,famille(q));return !m||m.to||!(m.u+m.d>9)?0:s*(m.p>=58?1:m.p<=42?-1:0)};
/* le sens qu'annonce une figure. Les ranges, les canaux et le triangle symétrique n'en ont pas : ils se jouent des deux côtés */
export const SENSF={tri_d:-1,tri_a:1,bis_a:-1,bis_d:1,drp_h:1,drp_b:-1};
/* 29 déc., soir : trois garde-fous à l'entrée. i : une news de moins d'une heure va contre le trade ; v : le prix fonce sur la ligne (trois bougies moyennes ou plus contre le trade, en trois quarts d'heure ou en quatre heures) ; s : contre le sens de la figure sans que le marché soit clairement avec le trade. Vide : rien ne s'y oppose */
export const GARDE=1,FONCE=-3,garde=o=>o.nw&&o.nw<0?'i':o.m4!=null&&o.m4<=FONCE||o.m1!=null&&o.m1<=FONCE?'v':SENSF[o.k]&&SENSF[o.k]*o.s<0&&o.mc!==1?'s':'';
export const champE=(E,o)=>o&&o.xo!=null&&o.xo!==E.champ.x?{...E.champ,x:o.xo}:E.champ,casP=(k,s)=>k+'|'+s,vieille=x=>{while(SORT[x].f&&SORT[x].d!=null)x=SORT[x].d;return x};
/* calques notés au moment de l'entrée, dans cet ordre */
export const CAL=['ema','vwap','boll','fib','macd','cis','veille','zones','nauto','pieg','vfc','seuil','canal','ferme','ltd','moyg','bonne','even','ecart','sar','acc','setup','sonde','transf','rond','pend','brot','deja','rsi','rails','seuils','terr','div','rang','poup','comb','rsirot','plan'];
const LOIN=1e15,haut=APC.haut,bas=APC.bas,sg=(x,s)=>x>s?1:x<-s?-1:0,r3=x=>Math.round(x*1000)/1000,sig=(x,n=7)=>+(+x).toPrecision(n);

/* ---------- heure de Paris ---------- */
const FP=new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23',weekday:'short'}),PM=new Map();
export function paris(t){const k=Math.floor(t/Q15);let v=PM.get(k);if(!v){const o={};FP.formatToParts(new Date(k*Q15)).forEach(p=>o[p.type]=p.value);v={j:`${o.year}-${o.month}-${o.day}`,h:+o.hour,m:+o.minute,s:o.weekday};if(PM.size>5000)PM.clear();PM.set(k,v)}return v}

/* ---------- la figure : même recherche que le dashboard, bougies fermées de 15 min ---------- */
const jsonF=F=>({key:F.key,fam:F.fam,s:F.s,st:F.st,u:{t:F.u.t,v:F.u.v,m:F.u.m},d:{t:F.d.t,v:F.d.v,m:F.d.m},ta:F.ta,tx:isFinite(F.tx)?F.tx:LOIN,ms:F.ms,h0:F.h0,C:(F.C||[]).slice(-12).map(c=>[c[0],sig(c[1])]),w:F.w||0});
/* 28 déc., nuit : canal, range et triangle symétrique (détection rotative). Ils passent après les triangles, biseaux et drapeaux, et avant le canal automatique. Range et triangle symétrique n'ont pas de sens à eux : les deux lignes se jouent */
const F3={can:1,ran:1,sym:1},cleF=p=>p.fam==='ran'||p.fam==='sym'?p.fam:p.key,simple=F=>{if(F&&(F.fam==='ran'||F.fam==='sym')){F.key=F.fam;F.s=0}return F};
/* 29 déc. : une seule lecture pour tout le monde. La détection rotative du graphique est la référence : tout le graphique d'abord (dix jours), les figures formées seulement. Rien que des figures « possibles » : pas de figure, on attend.
   L'ancienne recherche (trois jours d'abord, puis un canal plus souple quand il n'y avait rien) voyait autre chose que l'écran 6 fois sur 10 ; elle a disparu */
/* 30 déc., 15 h 15 : les lignes passent par de vraies mèches. Un trade pris avant finit normalement, mais ne repart pas dans l'autre sens sur son ancienne figure */export const TRACE=Date.UTC(2026,11,30,14,15);
export const VUE={5:864,15:960,60:720,240:720}[UNITE]||960,LEC=13;
export function figures(A){const r=rotForme(A.slice(-VUE)),L=[];for(const p of r.form){if(!APC.FAM[p.fam]||p.cq)continue;/* cassée, à confirmer : on attend */const F=APC.figure(p,r.b,MS,0);if(F){F.w=r.b.length;L.push(simple(F))}}return {L,P:r.P,b:r.b,V:r.V}}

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
/* où poser le TP final, à l'entrée et une fois pour toutes ? (en prix × sens)
   Sur la ligne d'en face, là où elle passe maintenant. Si elle se rapproche, là où elle sera à l'arrivée (le temps du dernier trajet d'une ligne à l'autre). Dans un canal, deux façons de tracer la ligne d'en face : la parallèle, et celle qui relie les vrais sommets ou les vrais creux ; la plus proche des deux est gardée */
export function cible(A,F,s,p,t,at,tr){const P=s*p,o=x=>s*(s>0?haut(F,x):bas(F,x)),n=Math.max(4,Math.min(40,tr||12)),t2=Math.min(t+n*MS,isFinite(F.tx)?F.tx:LOIN),D0=o(t)-P;let c=Math.min(o(t),o(t2)),v=0;if(!(D0>0))return {c:o(t),v:0};if(c-P<.4*D0)c=P+.4*D0;
  if(F.fam==='canal'){const e=A.length-1,hi=j=>s>0?A[j].h:-A[j].l,V=[];for(let j=e-2;j>3&&A[j].t>=F.ta-2*MS&&V.length<4;j--){let ok=true;for(let g=1;g<=3&&ok;g++)if(hi(j-g)>hi(j)||j+g<=e&&hi(j+g)>hi(j))ok=false;const y=o(A[j].t),h=APC.H(F,A[j].t);if(ok&&y-hi(j)<=.35*h&&hi(j)-y<=.35*h&&(!V.length||V[V.length-1][0]-j>=5))V.push([j,hi(j)])}
    if(V.length>=2){const m=V.reduce((a,q)=>a+q[0],0)/V.length,y=V.reduce((a,q)=>a+q[1],0)/V.length;let u=0,w=0;for(const q of V){u+=(q[0]-m)*(q[1]-y);w+=(q[0]-m)**2}const k=w>0?u/w:0,z=i=>y+k*(i-m),x=Math.min(z(e+1),z(e+1+n));if(x-P>=.55*D0&&x<c-.02*D0){c=x;v=1}}}
  return {c,v}}
/* le décor de l'entrée, en chiffres : élan sur 1 h et 4 h (en bougies moyennes, + = dans le sens du trade), fois où chaque ligne a déjà tenu, âge et pente de la figure, volume de la dernière bougie */
export function decor(A,F,s,p,t,at){const e=A.length-1,h=APC.H(F,t),n=[0,0],der=[-99,-99];let i=e;while(i>0&&A[i-1].t>=F.ta)i--;const i0=i;for(;i<=e;i++){const k=A[i],U=haut(F,k.t),B=bas(F,k.t),z=.08*(U-B);if(!(U>B))continue;if((s>0?k.l<=B+z:k.h>=U-z)){if(i-der[0]>3)n[0]++;der[0]=i}if((s>0?k.h>=U-z:k.l<=B+z)){if(i-der[1]>3)n[1]++;der[1]=i}}
  const v=A.slice(Math.max(0,e-40),e).map(k=>k.v).filter(x=>x>0).sort((a,b)=>a-b),m=v.length?v[v.length>>1]:0,r2=x=>isFinite(x)?Math.round(x*100)/100:null;return {tr:der[1]>=0?e-der[1]:0,m1:r2(s*(p-A[Math.max(0,e-3)].c)/at),m4:r2(s*(p-A[Math.max(0,e-15)].c)/at),nt:n[0],nu:n[1],ag:e-i0+1,pe:r2(s*(F.u.m+F.d.m)/2*(t-F.ta)/h),vr:m>0?r2(A[e].v/m):null}}

/* ---------- un trade : une entrée, trois stops, huit sorties ---------- */
const jambe=(P,st,t)=>({P,st,t,bh:P,r:Array(NV).fill(0),w:Array(NV).fill('.')});export const ouverte=w=>w==='.'||w==='m'||w==='M';
/* une minute. s stop · p moitié puis stop · e moitié puis sortie à l'entrée · v moitié puis stop suiveur, au-dessus de l'entrée · c ligne d'en face ou TP final · d tout à mi-course · t temps écoulé · b break-even avant tout TP partiel · u stop suiveur avant tout TP partiel · r stop remonté parce que le marché tournait · k ligne cassée par une clôture · m premier TP partiel pris, le reste court · M les deux sont pris */
/* une combinaison (un stop, une sortie) avance d'une minute ; vrai si elle court encore. r, w : résultats et états ; z : ce que la minute a de commun à toutes */
function pas1(r,w,i,S,st,z){const {P,L,H,O,C,t,entree}=z,w0=w[i],ri=P-st,cb=S.f?z.cf:z.cb,D=cb-P,pr=w0==='.'?1:w0==='m'?1-S.p:1-S.p-S.p2;let sl=w0!=='.'&&S.be?S.sv?Math.max(P,z.bh-S.sv*z.at):P:st,bo=0;if(S.bg&&w0==='.'&&z.b2-P>=S.bg*ri*(1-1e-9)&&P>sl){sl=P;bo=1}if(S.se&&z.b2-S.se*ri>sl+1e-9*P){sl=z.b2-S.se*ri;bo=2}if(S.to&&z.pt>sl){sl=z.pt;bo=3}
  /* le stop d'abord, le cas le moins favorable ; si la minute ouvre déjà au-delà, il part à ce prix-là */
  if(L<=sl){r[i]+=pr*((entree?sl:Math.min(sl,O))-P)/ri;w[i]=bo===3?'r':w0==='.'?bo===1?'b':bo===2?'u':'s':(S.sv||bo===2)&&sl>P?'v':S.be?'e':'p';return false}
  if(entree)return true;let q=pr;
  if(w0==='.'&&S.a){const y=P+S.a*D;if(D>0&&H>=y){r[i]+=S.p*(y-P)/ri;if(S.p===1){w[i]='d';return false}w[i]='m';q=1-S.p}}
  if(S.a2&&w[i]==='m'){const y=P+S.a2*D;if(D>0&&H>=y){r[i]+=S.p2*(y-P)/ri;w[i]='M';q=1-S.p-S.p2}}
  if(!S.nt&&H>=cb){r[i]+=q*(cb-P)/ri;w[i]='c';return false}
  if(t>=z.fin||S.hz&&t-z.t0>=S.hz*MIN){r[i]+=q*(C-P)/ri;w[i]='t';return false}return true}
export function minute(G,ev,m,entree){const s=ev.s,F=ev.F,t=m.t,z={P:G.P,L:s>0?m.l:-m.h,H:s>0?m.h:-m.l,O:s*m.o,C:s*m.c,t,entree,cb:s*(s>0?haut(F,t):bas(F,t)),cf:ev.c0,bh:ev.bh,b2:G.bh??G.P,/* prix × sens : négatif pour un short, « rien » n'est donc pas zéro */pt:G.pt??-Infinity,at:ev.at,fin:ev.fin,t0:G.t};let reste=0;
  for(let k=0;k<NS;k++)for(let x=0;x<NX;x++){const i=ix(k,x);if(ouverte(G.w[i])&&pas1(G.r,G.w,i,SORT[x],G.st[k],z))reste++}
  /* les choix du dashboard, avec l'heure du TP partiel et celle de la sortie */
  const Z=ev.Z;if(Z&&G===ev.L[0])for(let i=0;i<CHX.length;i++){const w0=Z.w[i];if(!ouverte(w0))continue;pas1(Z.r,Z.w,i,SORT[CHX[i][0]==='x'?CHX[i][1]:XP],Z.st[i],z);const w=Z.w[i];if(w===w0)continue;if(!Z.tm[i]&&(w==='m'||w==='M'||w==='d'||w==='c'&&w0==='.'&&SORT[CHX[i][0]==='x'?CHX[i][1]:XP].a))Z.tm[i]=t;if(!ouverte(w))Z.tf[i]=t}
  /* le plus haut depuis cette entrée-ci : il ne sert qu'à partir de la minute d'après */if(!entree&&!(z.H<=G.bh))G.bh=z.H;return reste}
/* suivi de la version en place, pour l'écran : heure de la moitié prise, heure et prix de sortie */
export function suivi(E,ev,m){const c=champE(E,ev),G=ev.L[c.e];if(!G)return;const [i,x_]=ixv(G.w,c),w=G.w[i],a=ev.a;if(a.i===undefined&&a.v==='v0')a.i=ix(1,2);/* la version change, mais pas la sortie de ce trade : ses heures restent */if(a.v!==c.id){a.v=c.id;if(a.i!==i){a.i=i;a.w=''}}if(w===a.w)return;if(w==='m'||w==='M'){a.tm=a.tm||m.t;if(w==='M')a.t2=a.t2||m.t}else if(!ouverte(w)){if(SORT[x_].a&&!a.tm&&!'stbur'.includes(w))a.tm=m.t;a.tf=m.t}a.w=w}

/* 28 déc., soir : le plus haut qu'a valu le trade de la version en place, minute après minute, jusqu'à sa sortie (pour comparer avec ce qu'il a donné à la fin) */
export function sommet(E,ev,m){const c=champE(E,ev),G=ev.L[c.e];if(!G||ev.mf)return;const [i,x_]=ixv(G.w,c),w=G.w[i],S=SORT[x_],s=ev.s,ri=G.P-G.st[c.s];if(!(ri>0))return;const v=ouverte(w)?G.r[i]+(w==='m'?1-S.p:w==='M'?1-S.p-S.p2:1)*(s>0?m.h-G.P:-m.l-G.P)/ri:G.r[i];if(!(v<=ev.mx)){ev.mx=v;ev.mt=m.t}if(!ouverte(w))ev.mf=1}
/* ce que vaut ce trade au prix donné, en R : ce qui est déjà pris, plus le reste ; rien s'il est fermé */
export function valeur(E,ev,px){const c=champE(E,ev),G=ev.L[c.e];if(!G)return null;const [i,x_]=ixv(G.w,c);return ouverte(G.w[i])?vaut(G,G.w[i],G.r[i],SORT[x_],G.st[c.s],ev.s*px):null}
/* la même chose pour n'importe quelle combinaison d'une entrée : état w, déjà pris r, sortie S, stop st ; p : le prix × sens */
export function vaut(G,w,r,S,st,p){const ri=G.P-st;if(!(ri>0)||!p)return null;const bh=G.bh??G.P;return r+(w==='m'?1-S.p:w==='M'?1-S.p-S.p2:1)*Math.max(w!=='.'&&S.be||S.bg&&bh-G.P>=S.bg*ri*(1-1e-9)?0:S.se?Math.max(-1,(bh-G.P)/ri-S.se):-1,S.to&&G.pt?(G.pt-G.P)/ri:-1,(p-G.P)/ri)}

/* 28 déc. (un long sur un drapeau baissier n'a pas de sens) : un drapeau ne se joue que dans le sens qu'il annonce. Les autres figures se jouent des deux côtés */
export const joue=(F,s)=>F.fam!=='drp'&&F.fam!=='ret'||F.s===s;
/* trois stops : juste derrière la ligne ; derrière la dernière mèche ; derrière toute la figure (prix × sens). A : bougies fermées.
   30 déc. : jamais à moins de 0,25 % du prix (mi). Collé à l'entrée, il partait dans la minute, et la taille devenait impossible en réel */
export function stops(A,F,s,p,t,at){const e=A.length-1,lo=j=>s>0?A[j].l:-A[j].h,P=s*p,mi=.0025*p,st=[P-Math.max(.35*at,.1*APC.H(F,t),mi)];let k=null;for(let j=e-3;j>e-140&&j>3;j--){let ok=true;for(let g=1;g<=3&&ok;g++)if(lo(j-g)<lo(j)||lo(j+g)<lo(j))ok=false;if(ok&&A[j].t>=F.ta-2*MS){k=j;break}}
  st[1]=Math.min(P-mi,k!=null?Math.min(lo(k)-.15*at,P-.35*at):P-.6*at);let mn=Infinity;for(let j=e;j>=0&&A[j].t>=F.ta;j--)mn=Math.min(mn,lo(j));st[2]=Math.min(isFinite(mn)?mn-.15*at:P-at,st[1]);return st}
export function prepare(E,q,X,F,s,p,m,n){const A=X.b,e=A.length-1,t=m.t;if(e<120||APC.avance(F,t)>.85)return null;const at=APC.atr(A.slice(-21)),h=APC.H(F,t);if(!(at>0)||!(h>0))return null;
  const b15=Math.floor(t/Q15)*Q15,bk=Math.floor(t/MS)*MS,c0=X.cur&&X.cur.t===bk?X.cur:null,part={t:bk,o:c0?c0.o:m.o,h:Math.max(c0?c0.h:-Infinity,m.o,p),l:Math.min(c0?c0.l:Infinity,m.o,p),c:p,v:c0?c0.v:0};
  const P=s*p,st=stops(A,F,s,p,t,at);
  const pa=paris(t),am=E.amb[b15],pc=(u,d)=>u+d>9?Math.round(100*u/(u+d)):null;let vj=0;for(let j=Math.max(0,e+1-Math.round(864e5/MS));j<=e;j++)vj+=A[j].v;
  const ev={id:`${q}|${t/MIN}|${s}|${n}`,q,t,s,p,n,F:jsonF(F),st,at,h:r3(h/p*100),am:am?pc(am[0],am[1]):null,ac:am?(q.includes(':')?pc(am[2],am[3]):pc(am[0]-am[2],am[1]-am[3])):null,j1:X.dj!==pa.j?1:0,hr:pa.h,lv:Math.round(10*Math.log10(Math.max(1,vj))),av:Math.round(100*APC.avance(F,t)),
    fin:Math.min(F.tx,t+96*MS),z:null,lt:null,tc:0,e1:0,lw:P,L:[jambe(P,st,t),null],a:{v:'',w:'',tm:0,tf:0},d:decor(A,F,s,p,t,at),...avis(A.slice(-500).concat([part]),p,F,{L:A.concat([part]),pl:E.pl?E.pl[q]:undefined,f:{5:3,60:4,240:6}[UNITE]})};{const z=E.amb[b15-4*Q15],y=z?pc(z[0],z[1]):null;ev.da=ev.am!=null&&y!=null?ev.am-y:null;ev.mq=avisM(E,t,s,q);ev.mc=clairM(E,t,s,q);ev.nw=E.nws?s*sensNews(E.nws,q,t):0;/* 31 déc. : à quelle vitesse le prix est arrivé sur la ligne, en bougies moyennes parcourues pendant la dernière unité de temps (5 min). Pour la fiche du trade seulement : aucune règle ne la lit */const k_=A[e],v_=s*(k_.o+(k_.c-k_.o)*Math.min(1,(t-bk)/MS)-p)/at;if(isFinite(v_))ev.vt=Math.round(v_*100)/100}
  /* les autres unités voient-elles une ligne au même endroit ? un bit par unité */if(E.autres)ev.yx=E.autres(q,t,s,p,h);
  {const c=cible(A,F,s,p,t,at,ev.d.tr);ev.c0=c.c;if(c.v)ev.cv=1;ev.bh=P}
  ev.Z={st:CHX.map(([k,v])=>k==='a'?P-v*at:k==='p'?P-v/100*p:st[1]),r:Array(CHX.length).fill(0),w:Array(CHX.length).fill('.'),tm:Array(CHX.length).fill(0),tf:Array(CHX.length).fill(0)};
  /* sa note, de 0 à 100, fixée ici et jamais changée ensuite (eye_note.mjs) */if(E.note&&UNITE===PRINC&&F.fam!=='ret'){ev.no=E.note(ligne(ev,t));/* et la chance de gagner qu'il annonce, avec cette note-là */if(E.chance)ev.ch=E.chance(ev.no)}
  /* combien de fois le hasard fabrique-t-il une figure aussi nette ? */if(E.me&&E.me.fa)ev.fx=partF(E.me.fa,F.fam,(ev.d.nt||0)+(ev.d.nu||0));
  return ev}
/* 29 déc., soir : de 15 h 15 à 16 h, EYE n'entre pas, et rien n'y change. Mais le Pilote a un interrupteur pour couper sa pause à lui : il lui faut ces trades-là. Ils sont suivis à part, comme un essai (es 2) : jamais comptés, jamais appris, un seul à la fois par actif, et ils ne prennent la place d'aucun autre */
function creux(E,q,X,F,s,p,m,n){if(UNITE!==15||n!==1||F.fam==='ret'||E.ag&&gene(E.ag,q,m.t)||X.ev.some(e=>e.es===2&&ouverte(e.L[0].w[REF])))return;const ev=prepare(E,q,X,F,s,p,m,n);if(!ev)return;ev.es=2;if(E.pz&&E.pz[casP(F.key,s)])ev.pz=1;X.ev.push(ev);minute(ev.L[0],ev,m,true);suivi(E,ev,m)}
function entre(E,q,X,F,s,p,m,n,es){if(E.champ&&dansO(E.champ.o,m.t)){if(!es)creux(E,q,X,F,s,p,m,n);return null}const g=E.ag?gene(E.ag,q,m.t):null;if(g&&es)return null;const ev=prepare(E,q,X,F,s,p,m,n);if(!ev)return null;const t=m.t,h=APC.H(F,t),pa=paris(t);
  /* 29 déc. : la Fed, l'inflation US ou les résultats de l'entreprise tombent bientôt. Un trader attend : EYE aussi. Le trade évité est suivi à part, pour savoir ce que l'attente lui a épargné ; il ne compte nulle part et ne prend la place d'aucun autre */if(g){ev.fe=g[0];X.ev.push(ev);minute(ev.L[0],ev,m,true);suivi(E,ev,m);X.pas=Math.max(X.pas,g[1]);return ev}
  /* un essai (retour sur la ligne) : suivi à part, il ne prend la place d'aucun trade */if(es){ev.es=1;X.ev.push(ev);minute(ev.L[0],ev,m,true);suivi(E,ev,m);X.main2=ouverte(ev.L[0].w[REF])?ev.id:null;return ev}
  /* à quel contact il entre : pour le réglage de la page, et pour ses statistiques */(E.ra1=E.ra1||{})[ev.id]=[t,(F.C||[]).length+1];X.dj=pa.j;/* cette figure est en pause : suivi, pas compté */if(E.pz&&E.pz[casP(F.key,s)])ev.pz=1;X.ev.push(ev);suisR(X,0,s,p,h,t);if(E.trace)E.trace.push(structuredClone(ev));/* essais seulement */minute(ev.L[0],ev,m,true);suivi(E,ev,m);X.main=ouverte(ev.L[0].w[REF])?ev.id:null;if(!X.main)X.pas=Math.max(t+MIN,ev.t+MS);return ev}

/* ---------- la règle du jour : les rebonds et les cassures vont-ils au bout ? ----------
   À chaque ligne touchée (rebond) et à chaque ligne cassée par une clôture (cassure), deux bornes à égale distance : un quart de la figure. Au hasard, ce serait une fois sur deux.
   Aucun lien avec les trades, leurs résultats ou l'apprentissage. E.rj : [minute, 0 rebond ou 1 cassure, 1 action ou 0 crypto, sens, 1 réussi] */
const suisR=(X,k,s,p,h,t)=>{if(h>0&&p>0)(X.rj=X.rj||[]).push({k,s,p,q:.25*h,t,f:t+24*MS})};
function avanceR(E,q,X,m){if(!X.rj||!X.rj.length)return;X.rj=X.rj.filter(o=>{if(m.t<=o.t)return true;const h=o.s>0?m.h>=o.p+o.q:m.l<=o.p-o.q,b=o.s>0?m.l<=o.p-o.q:m.h>=o.p+o.q;if(!h&&!b)return m.t<o.f;if(h!==b)E.rj.push([Math.round(m.t/MIN),o.k,q.includes(':')?1:0,o.s,h?1:0]);return false})}

/* un trade ouvert avance d'une minute */
function avance(E,q,X,ev,m){const s=ev.s,H=s>0?m.h:-m.l,L=s>0?m.l:-m.h,cb=s*(s>0?haut(ev.F,m.t):bas(ev.F,m.t)),P=s*ev.p,av=ev.L[0].w[REF];/* 30 déc. : ce que valait le trade juste avant la pause de l'ouverture US, pour l'option « Clôturer les trades avant la pause » */if(UNITE===PRINC&&ev.vp==null&&dansO(1,m.t)&&!dansO(1,m.t-MIN)){const v=valeur(E,ev,m.o);if(v!=null)ev.vp=[Math.round(m.t/MIN),Math.round(100*v)]}ev.lw=Math.min(ev.lw,L);if(H>=cb){if(ev.z==null)ev.z=1;if(!ev.tc)ev.tc=m.t}if(ev.lt==null&&H>=(P+cb)/2)ev.lt=1;
  minute(ev.L[0],ev,m,false);if(ev.L[1])minute(ev.L[1],ev,m,false);suivi(E,ev,m);sommet(E,ev,m);if(!(H<=ev.bh))ev.bh=H;const ap=ev.L[0].w[REF];if(X.main2===ev.id&&!ouverte(ap))X.main2=null;if(X.m4===ev.id&&!ouverte(ap))X.m4=null;
  if(ouverte(av)&&!ouverte(ap)&&X.main===ev.id){X.main=null;X.pas=Math.max(m.t+MIN,ev.t+MS);
    /* ping-pong : arrivé en face, on repart dans l'autre sens, à la même minute */if(ap==='c'&&ev.n<PMAX&&m.t>=E.depart&&joue(ev.F,-s)&&!(ev.t<TRACE&&m.t>=TRACE))entre(E,q,X,ev.F,-s,s*cb,m,ev.n+1)}}
const fini=(ev,t)=>!ev.L[0].w.some(ouverte)&&!(ev.Z&&ev.Z.w.some(ouverte))&&(t>=ev.fin||ev.e1>1&&(!ev.L[1]||!ev.L[1].w.some(ouverte))&&ev.z!=null&&ev.lt!=null);
export function ligne(ev,t){const G=ev.L[1],o={q:ev.q,t:ev.t,s:ev.s,k:ev.F.key,fs:ev.F.s,w:ev.F.w,n:ev.n,h:ev.h,r:ev.st.map(x=>r3((ev.s*ev.p-x)/ev.at)),rp:ev.st.map(x=>sig((ev.s*ev.p-x)/ev.p*100,4)),am:ev.am,ac:ev.ac,...(ev.mq!=null?{mq:ev.mq}:{}),...(ev.mc!=null?{mc:ev.mc}:{}),...(ev.nw?{nw:ev.nw}:{}),j1:ev.j1,hr:ev.hr,lv:ev.lv,av:ev.av,da:ev.da,rs:ev.rs,...ev.d,z:ev.z,lt:ev.lt,R:ev.L[0].r.map(r3),W:ev.L[0].w.join(''),V:ev.V,f:t};if(ev.es)o.es=ev.es;if(ev.nq)o.nq=ev.nq;if(ev.xo!=null)o.xo=ev.xo;if(ev.dj)o.dj=1;if(ev.pz)o.pz=1;if(ev.yx!=null)o.yx=ev.yx;if(ev.no!=null)o.no=ev.no;if(ev.ch!=null)o.ch=ev.ch;if(ev.fx!=null)o.fx=ev.fx;if(ev.fe)o.fe=ev.fe;if(ev.vo!=null)o.vo=ev.vo;if(ev.gn!=null)o.gn=ev.gn;if(ev.c0!=null)o.c0=r3((ev.c0-ev.s*ev.p)/ev.at);if(ev.cv)o.cv=1;if(ev.Z){o.Z=ev.Z.r.map(r3);o.ZW=ev.Z.w.join('');o.Zm=ev.Z.tm.map(x=>x?Math.round((x-ev.t)/MIN):0);o.Zf=ev.Z.tf.map(x=>x?Math.round((x-ev.t)/MIN):0);o.at=sig(ev.at/ev.p*100,4)}if(ev.hi)o.hi=1;if(ev.vp)o.vp=ev.vp;if(ev.vt!=null)o.vt=ev.vt;if(ev.mx!=null){o.mx=r3(ev.mx);o.mt=ev.mt}if(G){o.t1=G.t;o.R1=G.r.map(r3);o.W1=G.w.join('')}return o}

/* ---------- le retour sur la ligne ---------- 28 déc., soir : « Une ligne casse ? EYE attend que le prix revienne la toucher de l'autre côté, puis entre dans le sens de la cassure. »
   La ligne cassée devient un appui ; l'objectif est une hauteur de figure plus loin (celle du début de la figure, au plus deux fois et demie celle du moment). Un essai : compté à part, il ne touche ni aux autres trades, ni à l'apprentissage */
function casse(X,d,k,fin,at){const F=X.F,h=APC.H(F,k.t),ht=Math.max(h,Math.min(2.5*h,APC.H(F,F.ta)));if(!(h>0)||!(ht/k.c*100>=.6))return;const l=d>0?F.u:F.d,w={t:l.t,v:l.v+d*ht,m:l.m};X.rt={d,at,t:fin,fin:fin+32*MS,el:0,F:{key:'ret',fam:'ret',s:d,st:'form',u:d>0?w:{...l},d:d>0?{...l}:w,ta:F.ta,tx:LOIN,ms:MS,h0:ht,C:[],w:F.w||0}}}
function retour(E,q,X,m){const r=X.rt,F=r.F,d=r.d;if(m.t<r.t)return;if(m.t>r.fin){X.rt=null;return}const l=d>0?bas(F,m.t):haut(F,m.t),y=d*l,H=d>0?m.h:-m.l,L=d>0?m.l:-m.h;/* d'abord un vrai départ (six dixièmes de bougie moyenne), sinon ce n'est pas un retour ; rentré dans la figure avant ça : fausse cassure */if(!r.el){if(L<=y-.35*r.at)X.rt=null;else if(H-y>=.6*r.at)r.el=1;return}
  if(L<=y){if(d*m.o>y&&!X.main2&&!X.dort&&m.t>=E.depart&&!X.ev.some(e=>e.t===m.t)){const ev=entre(E,q,X,F,d,l,m,1,1);if(ev)ev.tb=r.t}X.rt=null}}
const QZ=.03;
/* ---------- le quatrième contact d'un triangle ---------- 30 déc. : un triangle est confirmé au cinquième contact, trois d'un côté et deux de l'autre. Une fois sur deux, c'est après les deux tiers du chemin vers la pointe, là où EYE n'entre plus.
   Ici, il entre au contact suivant, dès que trois sont faits. Compté à part (es 3) : ni dans son total, ni dans ce qu'il apprend. Les mêmes règles que ses autres trades (voir prend) */
function quatre(E,q,X,m){const F=X.F4;if(X.main||X.m4||X.dort||m.t<(X.p4||0)||m.t<E.depart)return;let U=haut(F,m.t),B=bas(F,m.t);if(!(U>B)||m.o>=U||m.o<=B){X.F4=null;return}/* la ligne du bas passe par le plus bas exact : le prix s'arrête souvent juste avant. « Sur la ligne » : à trois centièmes de la figure, comme à l'écran */{const z=QZ*(U-B);U-=z;B+=z}const x=m.l<=B,y=m.h>=U;if(!x&&!y)return;X.F4=null;if(x&&y||E.champ&&dansO(E.champ.o,m.t)||E.ag&&gene(E.ag,q,m.t)||X.ev.some(e=>e.t===m.t))return;
  const ev=prepare(E,q,X,F,x?1:-1,x?B:U,m,1);if(!ev)return;ev.es=3;ev.nq=F.nq;X.p4=m.t+4*MS;X.ev.push(ev);minute(ev.L[0],ev,m,true);suivi(E,ev,m);X.m4=ouverte(ev.L[0].w[REF])?ev.id:null}
/* ---------- fin d'une bougie de 15 min ---------- */
function cloture(E,q,X){const k=X.cur;X.cur=null;const A=X.b;if(A.length){/* trou (ne devrait pas arriver : les minutes se suivent) : bougies plates */let l=A[A.length-1];while(k.t-l.t>MS){l={t:l.t+MS,o:l.c,h:l.c,l:l.c,c:l.c,v:0};A.push(l)}}A.push(k);if(A.length>NB+80)A.splice(0,A.length-NB);X.lb=k.t;const fin=k.t+MS;if(X.F&&fin>=E.depart&&A.length>30){const at_=APC.atr(A.slice(-21)),d=APC.cassee(X.F,k,at_);if(d){suisR(X,1,d,k.c,APC.H(X.F,k.t),fin-MIN);if(E.me)E.me.cas.push([Math.round(fin/MIN),d,q.includes(':')?1:0,q]);if(E.retour)casse(X,d,k,fin,at_)}}
  if(E.me)grande(E,q,X,k,fin);
  /* le marché est contre un trade, ou en train de tourner : si ce trade gagne, son stop remonte à la moitié du gain. Une seule fois ; il ne redescend jamais */
  {const M=X.ev.length&&fin%Q15===0?marcheA(E,fin,famille(q)):null;if(M&&(M.s||M.to))for(const ev of X.ev){if(ev.t>=fin||!(M.to||M.s*ev.s<0&&ev.mq!==-1/* pris contre le marché en le sachant : protégé seulement quand il tourne */))continue;for(const G of ev.L)if(G&&!G.pt&&G.t<fin&&ev.s*k.c>G.P){G.pt=G.P+SORT[BASEX].to*(ev.s*k.c-G.P);G.pa=fin}}}
  for(const ev of X.ev){if(k.t<Math.floor(ev.t/MS)*MS)continue;const s=ev.s,B=s>0?bas(ev.F,k.t):haut(ev.F,k.t),h=APC.H(ev.F,k.t),y=s*(k.c-B)/h,cas=s*(k.c-B)<-.15*ev.at;if(cas){if(ev.z==null)ev.z=0;if(ev.lt==null)ev.lt=0;for(const G of ev.L)if(G)for(let st_=0;st_<NS;st_++)for(let x=0;x<NX;x++){const i=ix(st_,x);if(!SORT[x].cs||!ouverte(G.w[i]))continue;G.r[i]+=(G.w[i]==='m'?1-SORT[x].p:1)*(s*k.c-G.P)/(G.P-G.st[st_]);G.w[i]='k'}suivi(E,ev,{t:fin-MIN})}
    /* deuxième façon d'entrer : attendre que la bougie rejette la ligne (celle du contact, sinon la suivante) */
    if(ev.e1<2){if(fin>=ev.fin||cas||!(h>0)||y>.35)ev.e1=2;else if(y>.05&&s*(k.c-k.o)>0){const P=s*k.c,s0=Math.min(Math.min(s*B,ev.lw)-.15*ev.at,P-.0025*k.c);ev.L[1]=jambe(P,[s0,Math.min(ev.st[1],s0),Math.min(ev.st[2],s0)],fin);ev.e1=2}else ev.e1++}}
  /* figures déjà vues : ont-elles annoncé le bon sens, leurs lignes ont-elles tenu ? */
  X.fg=X.fg.filter(f=>{if(k.t<f.t+MS)return true;f.i++;if(f.sy==null){const b=f.s>0?k.h>=f.c+2*f.at:k.l<=f.c-2*f.at,m=f.s>0?k.l<=f.c-2*f.at:k.h>=f.c+2*f.at;if(b||m)f.sy=b&&m?-1:b?1:0}if(f.F&&f.br==null)f.br=k.t>=f.F.tx?0:(APC.cassee(f.F,k,f.at)*f.s||null);
    if(f.i>=96||f.sy!=null&&(!f.F||f.br!=null)){E.sortie.push({g:1,q,t:f.t+MS,k:f.k,st:f.st,s:f.s,sy:f.sy===-1?null:f.sy,br:f.br,x:f.x,f:fin});return false}return true});
  detecte(E,q,X);/* la figure relue à chaque bougie fermée, pour le deuxième moteur (eye_v2.mjs) */if(E.fil&&UNITE===PRINC)(E.fil[q]=E.fil[q]||[]).push(X.FB?[fin,X.F,X.F4,k.c,X.FB]:[fin,X.F,X.F4,k.c])}
/* quelle figure en ce moment ? (dernière bougie fermée) */
export function detecte(E,q,X){const A=X.b,k=A[A.length-1],fin=k.t+MS;X.F=null;X.F4=null;X.nc=0;const b=A.slice(-FEN);let vz=0;for(const z of b)if(z.h===z.l)vz++;X.pl=vz;if(b.length<120||vz>90)return;
  const at=APC.atr(A.slice(-21)),{L:LF,P,b:bv,V:vues4}=figures(A);
  for(const p of P){if(p.stage!=='form'&&p.stage!=='conf')continue;const s=p.s>0?1:p.s<0?-1:0,kp=cleF(p),av=X.vu[kp];X.vu[kp]=k.t;if(!s||av!=null&&k.t-av<=8*MS||fin<E.depart)continue;let F=p.stage==='form'?APC.figure(p,bv,MS,0):null,x=null;if(F&&APC.cassee(F,k,at))F=null;if(F){x=(k.c-bas(F,k.t))/APC.H(F,k.t);if(s<0)x=1-x;x=Math.round(x*100)/100;F=jsonF(F)}X.fg.push({t:k.t,k:kp,st:p.stage,s,c:k.c,at,sy:null,br:null,x,F,i:0})}
  for(const c in X.vu)if(k.t-X.vu[c]>96*MS)delete X.vu[c];
  const bon=z=>APC.H(z,fin)/k.c*100>=.6&&!APC.cassee(z,k,at);const [F,bout]=APC.choix(LF,fin,bon,z=>!APC.cassee(z,k,at));/* 31 déc. : la plus grande figure d'abord ; en bout de course, elle bloque les petites */if(F){X.F=jsonF(F);if(E.me)pointe(E,q,X,fin)}
  /* 30 déc. : aucune figure formée, mais un triangle déjà possible (trois contacts) : EYE peut jouer le quatrième, sans attendre la confirmation, qui arrive souvent près de la pointe */
  else if(UNITE===PRINC&&E.quatre&&vues4&&!bout)try{const r=rotTri(vues4),G=r&&APC.figure(r.p,r.b,MS,0);if(G&&bon(G)){G.w=r.b.length;X.F4=jsonF(simple(G));X.F4.nq=r.n+1}}catch(e){}
  /* 31 déc. : un biseau seulement possible (deux contacts par ligne), quand la page a demandé d'y entrer au cinquième. Jamais pour le premier moteur */if(X.FB)delete X.FB;if(!F&&!bout&&vues4&&UNITE===PRINC&&E.rgl&&['bis_a','bis_d'].some(k_=>E.rgl.r.c[2][k_]===5||E.rgl.r.c[3][k_]===5))try{const K=vues4.find(([s,b,r])=>r.act.some(p=>p.k2)),p=K&&K[2].act.find(p=>p.k2),G=p&&p.fam==='bis'&&rotDots(p).length===4?APC.figure(p,K[1],MS,0):null;if(G&&bon(G)){G.w=K[1].length;X.FB=jsonF(simple(G));X.FB.nq=5}}catch(e){}}

/* ---------- un actif : ses nouvelles minutes, une par une ---------- */
export function traite(E,q,X,M){for(const m of M){if(m.t<=X.lm)continue;const b=Math.floor(m.t/MS)*MS;if(X.cur&&X.cur.t!==b)cloture(E,q,X);avanceR(E,q,X,m);if(X.gb)avanceG(E,q,X,m);if(X.op&&E.OP)E.OP.avanceO(E,X,m);
    /* 1. les trades ouverts */for(const ev of X.ev.slice())if(ev.t<m.t)avance(E,q,X,ev,m);
    /* 2. le prix touche-t-il une ligne ? (en venant de l'intérieur de la figure) */
    if(!X.main&&X.F&&!X.nc&&!X.dort&&m.t>=X.pas&&m.t>=E.depart){const U=haut(X.F,m.t),B=bas(X.F,m.t);if(!(U>B)||m.o>=U||m.o<=B)X.nc=1;else{const x=m.l<=B,y=m.h>=U;if(x&&y)X.nc=1;else if((x||y)&&joue(X.F,x?1:-1)&&!entre(E,q,X,X.F,x?1:-1,x?B:U,m,1))X.nc=1}}
    if(X.rt)retour(E,q,X,m);
    if(X.F4)quatre(E,q,X,m);
    X.ev=X.ev.filter(ev=>{if(!fini(ev,m.t))return true;E.sortie.push(ligne(ev,m.t));montre(E,ev);return false});
    /* 3. la bougie en cours */const c=X.cur;if(c){c.h=Math.max(c.h,m.h);c.l=Math.min(c.l,m.l);c.c=m.c;c.b+=m.b;c.v=c.b*m.c}else X.cur={t:b,o:m.o,h:m.h,l:m.l,c:m.c,b:m.b,v:m.v};X.lm=m.t;if(m.t+MIN===b+MS)cloture(E,q,X)}}
export const neuf=()=>({lm:0,lb:0,cur:null,b:[],F:null,nc:0,main:null,pas:0,dj:'',ev:[],fg:[],vu:{},pl:0,dort:0});

/* la note qu'aurait un trade si le prix touchait la ligne maintenant : [short sur celle du haut, long sur celle du bas] */
export function notesAvance(E,T){const O={};if(!E.note)return O;for(const q in E.A){const X=E.A[q],F=X.F;if(!F||X.main||X.nc||X.dort||!X.b.length)continue;const c=X.cur?X.cur.c:X.b[X.b.length-1].c,m={t:T-MIN,o:c,h:c,l:c,c},r=[-1,1].map(s=>{if(!joue(F,s))return null;const p=s>0?bas(F,m.t):haut(F,m.t),ev=p>0?prepare(E,q,X,F,s,p,m,1):null;return ev&&ev.no!=null?ev.no:null});if(r[0]!=null||r[1]!=null)O[q]=r}return O}
/* ---------- l'écran : un trade en quelques champs ---------- */
export function petit(E,ev){const c=champE(E,ev),G=ev.L[c.e],[i,x_]=ixv(G&&G.w,c),S=SORT[x_],tp=S.f&&G&&ev.c0!=null?[S.a?sig(ev.s*(G.P+S.a*(ev.c0-G.P))):0,sig(ev.s*ev.c0)]:null;return {id:ev.id,q:ev.q,t:G?G.t:ev.t,s:ev.s,p:sig(G?ev.s*G.P:ev.p),k:ev.F.key,fs:ev.F.s,n:ev.n,nt:ev.d?ev.d.nt:0,j1:ev.j1,am:ev.am,sl:G?sig(ev.s*G.st[c.s]):null,w:G?G.w[i]:'',r:G?Math.round(100*G.r[i]):0,tm:ev.a.tm||0,...(ev.a.t2?{t2:ev.a.t2}:{}),tf:ev.a.tf||0,...(ev.mx!=null?{mx:Math.round(100*ev.mx),mt:ev.mt}:{}),...(G&&G.bh>G.P&&ouverte(G.w[i])?{bh:sig(ev.s*G.bh)}:{}),...(S.to&&G&&G.pt&&ouverte(G.w[i])?{pt:sig(ev.s*G.pt),pa:G.pa}:{}),...(ev.np?{np:1,...(ev.rf?{rf:ev.rf}:{})}:{}),...(ev.av!=null&&/^(tri_|sym$)/.test(ev.F.key)?{av:ev.av}:{}),/* le même chemin vers la pointe, dans un biseau */...(ev.av!=null&&/^bis_/.test(ev.F.key)?{ab:ev.av}:{}),...(ev.vp?{vp:ev.vp}:{}),...(ev.vt!=null?{vt:ev.vt}:{}),...(ev.xo!=null?{xo:ev.xo}:{}),...(ev.nq?{nq:ev.nq}:{}),...(ev.yx!=null?{yx:ev.yx}:{}),...(ev.tb?{tb:ev.tb}:{}),...(tp?{tp}:{}),...(tp&&ev.cv?{cv:1}:{}),...(ev.no!=null?{no:ev.no}:{}),...(ev.ch!=null?{ch:ev.ch}:{}),...(ev.fe?{fe:ev.fe}:{}),V:ev.V,F:{u:[ev.F.u.t,sig(ev.F.u.v,9),ev.F.u.m],d:[ev.F.d.t,sig(ev.F.d.v,9),ev.F.d.m],ta:ev.F.ta,tx:ev.F.tx}}}
function montre(E,ev){const o=petit(E,ev);if(ev.es===2)o.eo=1;if(ev.es===3)o.eq=1;if(o.w)(ev.es?(E.recE=E.recE||[]):ev.fe?(E.recF=E.recF||[]):E.rec).push(o)}

/* ---------- ambiance : combien d'actifs montent ou baissent depuis 4 h, à chaque quart d'heure ---------- */
function ambiance(E,L,T){const C=L.map(({q,X,M})=>{const m=new Map();for(const k of X.b.slice(-40*Math.max(1,Q15/MS)))m.set(k.t+MS,k.c);for(const k of M)if((k.t+MIN)%MS===0)m.set(k.t+MIN,k.c);return [famille(q),m]});
  for(let B=(E.ambT||Math.floor((T-Q15)/Q15)*Q15)+Q15;B<=T;B+=Q15){let u=0,d=0,ua=0,da=0,uc=0,dc=0,v=0,n=0,w=[0,0,0],k=[0,0,0];for(const [a,m] of C){const x=m.get(B),y=m.get(B-H4),z=m.get(B-H4/2);if(x>0&&z>0){const y_=Math.max(-.5,Math.min(.5,x/z-1)),i=a;v+=y_;n++;w[i]+=y_;k[i]++}if(x==null||y==null||x===y)continue;if(x>y){u++;if(a===1)ua++;else if(!a)uc++}else{d++;if(a===1)da++;else if(!a)dc++}}const mo_=(v,n)=>n>9?Math.round(1e5*v/n)/1e3:null;E.amb[B]=[u,d,ua,da,mo_(v,n),mo_(w[1],k[1]),mo_(w[0],k[0]),uc,dc];E.ambT=B}
  for(const k in E.amb)if(T-k>5*864e5)delete E.amb[k]}

/* ---------- Hyperliquid : 1 200 points par minute et par adresse ---------- */
export function guichet(o={}){const W=[],API=o.api||'https://api.hyperliquid.xyz/info',BU=o.budget||1080,dodo=o.dodo||(ms=>new Promise(r=>setTimeout(r,ms))),fe=o.fetch||fetch,now=o.now||Date.now;const st={n:0,pts:0,ralenti:0};
  const f=async(corps,pts)=>{let att=12e3;for(let k=0;;k++){for(;;){const t=now();while(W.length&&t-W[0][0]>=6e4)W.shift();if(W.reduce((a,x)=>a+x[1],0)+pts<=BU)break;await dodo(250)}W.push([now(),pts]);st.n++;st.pts+=pts;
      try{const c=new AbortController(),z=setTimeout(()=>c.abort(),3e4);try{const r=await fe(API,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(corps),signal:c.signal});if(r.status===429){st.ralenti++;if(k>=6)throw Object.assign(new Error('429'),{dur:1});await dodo(att);att=Math.min(att*2,9e4);continue}if(!r.ok)throw new Error('réponse '+r.status);return await r.json()}finally{clearTimeout(z)}}
      catch(e){if(e.dur||k>=4)throw e;await dodo(2500*(k+1))}}};f.st=st;return f}
const boug=k=>({t:+k.t,o:+k.o,h:+k.h,l:+k.l,c:+k.c,b:+k.v,v:+k.v*+k.c});/* b : quantité ; v : en dollars, à la clôture, comme sur le dashboard */
export async function lit(hl,q,pas,de,a){const n=Math.ceil((a-de)/(pas==='1m'?MIN:MS)),r=await hl({type:'candleSnapshot',req:{coin:q,interval:pas,startTime:de,endTime:a-1}},20+Math.ceil(n/60));if(!Array.isArray(r))throw new Error('bougies illisibles');const O=[];let d=-1;for(const k of r.map(boug)){if(k.t<de||k.t>=a||k.t<=d||!(k.l>0)||!(k.h>=k.l))continue;d=k.t;O.push(k)}return O}
const PAS={5:'5m',15:'15m'}[UNITE]||'15m';
/* 31 déc. : les mêmes bougies, regroupées en 15 min, pour ce qui se mesure toujours ainsi (OPT, les petits graphiques de 24 h). Gardé tant que la dernière bougie n'a pas changé */
const B15_=new WeakMap();export function en15(X){const b=X.b||[],c=X.cur,l=b[b.length-1];if(MS>=Q15)return {b,cur:c};const k=b.length+'|'+(l?l.t:0)+'|'+(c?c.t+'|'+c.c+'|'+c.h+'|'+c.l+'|'+c.v:'');let r=B15_.get(X);if(r&&r.k===k)return r;const O=[];for(const z of c?b.concat([c]):b){const t=Math.floor(z.t/Q15)*Q15,u=O[O.length-1];if(!u||u.t!==t)O.push({t,o:z.o,h:z.h,l:z.l,c:z.c,v:z.v||0,n:1,f:z.t});else{u.h=Math.max(u.h,z.h);u.l=Math.min(u.l,z.l);u.c=z.c;u.v+=z.v||0;u.n++;u.f=z.t}}
  if(O.length&&O[0].n<Q15/MS)O.shift();const d=O[O.length-1],fermee=d&&(!c||d.f!==c.t)&&d.f+MS>=d.t+Q15;r={k,b:fermee?O:O.slice(0,-1),cur:fermee?null:d||null};B15_.set(X,r);return r}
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

/* 29 déc. : la lecture des figures a changé (celle du graphique, et elle seule). Les trades d'avant venaient d'autres figures : comptes, courbes, notes et trades en cours repartent de zéro, une seule fois. L'ancien historique est gardé à part, hors d'ici.
   Restent : les bougies, le sens du marché, l'agenda, la mémoire d'OPT, et ce qui a été mesuré sans les figures (grandes bougies, news) */
export function repart(E,T,dos,dit=()=>{}){const net=X=>({...neuf(),...(E.un===UNITE?{lm:X.lm,lb:X.lb,cur:X.cur,...(X.p10?{p10:X.p10}:{})}:{}),dort:X.dort||0,...(X.op!==undefined?{op:X.op}:{})}),n=E.nb||0,G={A:Object.fromEntries(Object.entries(E.A||{}).map(([q,X])=>[q,net(X)])),amb:E.amb||{},ambT:E.ambT||0,ag:E.ag,opt:E.opt,champ:{...E.champ,f:[],id:'z'+T/MIN},me:E.me?{...E.me,cas:[],vo:[],pt:[],pa:[],mk:[],fa:null,ch:null,pr:null}:undefined,rgl:E.rgl,rglJ:E.rglJ,ra1:undefined};
  for(const k of Object.keys(E))delete E[k];Object.assign(E,neufE(T),G,{lec:LEC,un:UNITE,raz:T});for(const k of Object.keys(E))if(E[k]===undefined)delete E[k];
  for(const f of ['histo.json','suivis.json','choix.json','essai.json','essai_h.json','oeil_5.json','oeil_15.json','oeil_60.json','oeil_240.json','v2.json','v2_histo.json','v2_suivis.json','v2_choix.json','v3.json','v3_histo.json','v3_suivis.json','v3_choix.json'])fs.rmSync(path.join(dos,f),{force:true});
  for(const d of ['journal','journal_yeux']){const D=path.join(dos,d);if(fs.existsSync(D))for(const f of fs.readdirSync(D))fs.rmSync(path.join(D,f),{force:true})}fs.mkdirSync(path.join(dos,'journal'),{recursive:true});fs.writeFileSync(path.join(dos,'journal',new Date(T).toISOString().slice(0,10)+'.jsonl.gz'),gz(''));
  /* les autres unités aussi : leurs bougies restent, leurs trades repartent */const f=path.join(dos,'yeux.json.gz');if(fs.existsSync(f))try{const Z=JSON.parse(dgz(f));Z.depart=T;delete Z.U[UNITE];for(const u in Z.U||{}){Z.U[u].A=Object.fromEntries(Object.entries(Z.U[u].A||{}).map(([q,X])=>[q,{...neuf(),lm:X.lm,lb:X.lb,cur:X.cur,dort:X.dort||0}]));Z.U[u].rec=[]}fs.writeFileSync(f,gz(Z))}catch(e){fs.rmSync(f,{force:true})}
  dit(`remise à zéro : ${n} trades archivés, nouveau départ`)}

/* ---------- un passage ---------- */
export async function passage({hl,T,dos,limite=15*6e4,mini=50,now=Date.now,dit=console.log,nuit=null,trace=null,yeux=null,retours=true,quatre4=true,noteur=null,apres=null,mesures=true,lis=undefined,chance=null,opt=null,base=true,moteur2=null,moteur3=null,regl=null}){const t0=now(),fE=path.join(dos,'etat.json.gz'),fB=path.join(dos,'bougies.bin');fs.mkdirSync(path.join(dos,'journal'),{recursive:true});
  /* un état illisible arrête tout : le compteur ne repart jamais de zéro par accident */
  const E=fs.existsSync(fE)?JSON.parse(dgz(fE)):neufE(T);if(E.v!==VER)throw new Error('version d’état inconnue');if(UNITE===PRINC&&E.lec!==LEC){if(E.T)repart(E,T,dos,dit);E.lec=LEC}/* les réglages des figures, choisis dans la page */if(regl&&UNITE===PRINC)try{if(RG.recoit(E,await regl(),T))dit('réglages des figures : un changement pris en compte')}catch(e){dit('réglages des figures : '+e.message+', les derniers connus restent')}E.sortie=[];E.fil=moteur2||moteur3?{}:null;E.retour=retours?1:0;E.quatre=quatre4?1:0;E.autres=null;E.Y=null;E.note=noteur?noteur(E):null;/* les TP posés à l'entrée : pour les trades commencés à partir d'ici. Ceux d'avant finissent comme ils ont commencé */if(!E.tpf){E.tpf=E.T?T:E.depart;const x={0:9,1:10,2:8}[E.champ.x];if(x)E.champ={...E.champ,x,id:E.T?'p'+T/MIN:E.champ.id}}
  /* les règles de base : pour les trades commencés à partir d'ici. « base » à faux : retour à l'ancienne façon, sans rien perdre */if(UNITE===PRINC&&base!==!!E.bas){E.basx=E.champ.x;const f=(E.champ.f||[]).filter(r=>!BASE.some(z=>String(z)===String(r)));for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es){if(!ev.np)ev.dj=1;if(ev.xo==null)ev.xo=E.champ.x}E.champ={...E.champ,id:(base?'b':'a')+T/MIN,x:base?BASEX:SORT[E.champ.x].d===8?8:E.champ.x,f:base?f.concat(BASE):f};E.bas=base?(E.T?T:E.depart):0;if(!base)E.pz=null}
  /* rien autour de l'ouverture US : pour les trades commencés à partir d'ici */if(UNITE===PRINC&&E.bas&&!E.oj){E.oj=T;for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es&&!ev.np)ev.dj=1;E.champ={...E.champ,o:CRENEAU}}else if(!E.bas&&E.oj){E.oj=0;delete E.champ.o}
  if(UNITE===PRINC&&E.bas&&!E.pj){E.pj=T;for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es&&!ev.np)ev.dj=1;E.champ={...E.champ,p:LIMITE}}else if(!E.bas&&E.pj){E.pj=0;delete E.champ.p}
  /* les trois garde-fous : pour les trades commencés à partir d'ici */if(UNITE===PRINC&&E.bas&&!E.gj){E.gj=T;for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es&&!ev.np)ev.dj=1;E.champ={...E.champ,g:GARDE}}else if(!E.bas&&E.gj){E.gj=0;delete E.champ.g}
  /* l'agenda, et les idées mesurées en direct (eye_mesures.mjs). Une panne ici n'arrête rien */if(mesures&&UNITE===PRINC){try{E.ag=agenda(T,E.ag,lis)}catch(e){dit('agenda : '+e.message)}if(!E.me){E.me=neufM();E.me.T=Math.round((E.T||T)/MIN)}try{E.PR=presse(T,lis)}catch(e){E.PR=null}try{E.nws=titres(T,E.nws,lis)}catch(e){dit('titres : '+e.message)}E.suivis=E.PR?E.PR.S:null;E.chance=chance&&E.me.ch?no=>chance(E.me.ch,no):null}else{E.ag=null;E.chance=null;E.suivis=null}
  /* la mémoire d'OPT (eye_opt.mjs) */E.OP=UNITE===PRINC?opt:null;E.optR=[];
  E.pl=plans(T);E.rj=(E.rj||[]).filter(o=>T-o[0]*MIN<30*36e5).slice(-1500);if(trace)E.trace=trace;if(!E.drp0){E.drp0=E.T?T:E.depart;for(const q in E.A){const F=E.A[q].F;if(F&&F.fam==='drp')E.A[q].F=null}}const B=lisB(fB),U=await univers(hl);if(U.length<mini)throw new Error('liste des actifs trop courte');
  const vol=new Map(U.map(z=>[z.q,z.v]));let relus=0,rates=0,annules=0,suite=0;const neufs=[];
  for(const q of vol.keys())if(!E.A[q]&&vol.get(q)>=VMIN)E.A[q]=neuf();
  for(const q in E.A){const X=E.A[q],v=vol.get(q);X.dort=v==null||v<VMIN*(X.dort?1.2:.7)?1:0;/* retiré de la cote, ou endormi sans rien d'ouvert */if(v==null||X.dort&&!X.ev.length){annules+=X.ev.length;delete E.A[q];continue}
    /* bougies gardées : seulement si elles s'arrêtent exactement où l'état s'arrête */const b=(B[q]||[]).filter(k=>k.t<=X.lb);X.b=b.length>=120&&b[b.length-1].t===X.lb?b:[]}
  /* bougies gardées trop courtes pour les grandes figures : complétées une fois, soixante actifs par passage, les plus échangés d'abord */
  let pleins=0;for(const q of Object.keys(E.A).filter(q=>{const X=E.A[q];return !X.p10&&X.b.length>=120&&X.b.length<NB-40}).sort((a,b)=>(vol.get(b)||0)-(vol.get(a)||0)).slice(0,60)){const X=E.A[q],a=X.b[0].t;try{const b=await lit(hl,q,PAS,a-(NB+10-X.b.length)*MS,a);X.b=b.concat(X.b);X.p10=1;pleins++}catch(e){rates++;if(e.message==='429')break}}
  const L=[],ordre=Object.keys(E.A).sort((a,b)=>E.A[a].lm-E.A[b].lm||(a<b?-1:1));
  for(const q of ordre){const X=E.A[q];if(now()-t0>limite){suite++;continue}
    try{if(X.lm&&T-X.lm>4900*MIN){/* trop en retard : les minutes n'existent plus */annules+=X.ev.length;Object.assign(X,neuf())}
      if(!X.b.length){const a=X.lb?X.lb+MS:Math.floor(T/MS)*MS,b=await lit(hl,q,PAS,a-(NB+20)*MS,a);relus++;if(b.length<30&&!X.ev.length){delete E.A[q];continue}X.b=b;X.p10=1;if(!X.lb){X.lb=b[b.length-1].t;X.lm=X.lb+MS-MIN;neufs.push(q)}}
      const M=X.lm+MIN<T?await lit(hl,q,'1m',X.lm+MIN,T):[];L.push({q,X,M})}catch(e){rates++;suite=e.message==='429'?suite+1:suite;if(rates>25&&rates>L.length)throw new Error('Hyperliquid ne répond pas : '+e.message)}}
  const tl=now();ambiance(E,L,T);/* actif lu pour la première fois : la figure du moment, sans aucun trade */for(const q of neufs)if(E.A[q])detecte(E,q,E.A[q]);
  /* les autres yeux avancent minute par minute avec celui-ci. S'ils tombent en panne, EYE continue sans eux */let Y=null;if(yeux)try{Y=await yeux({E,L,hl,T,dos,dit,vol,now,t0,limite})}catch(e){dit('autres yeux : '+e.message);E.autres=null}
  for(const {q,X,M} of L){if(Y)Y.avec(q,X,M);else traite(E,q,X,M)}
  if(E.me)try{finMesures(E,T,E.sortie,E.PR)}catch(e){dit('mesures : '+e.message)}
  if(E.OP)try{const t=now();E.OP.apprendO(E,T);const n=E.OP.demande(E,T,now);if(n)dit(`OPT : ${n} marchés lus en ${Math.round((now()-t)/1000)} s, ${E.opt.n} réponses reçues`)}catch(e){dit('OPT : '+e.message)}
  E.T=T;const J=E.sortie;E.sortie=[];E.nb+=J.filter(o=>!o.g&&!o.es&&!o.fe).length;E.nf+=J.filter(o=>o.g).length;
  /* journal : un fichier par jour, seulement des lignes ajoutées */const par={};for(const o of J){const d=new Date(o.f).toISOString().slice(0,10);(par[d]=par[d]||[]).push(JSON.stringify(o))}for(const d in par){const f=path.join(dos,'journal',d+'.jsonl.gz'),a=fs.existsSync(f)?dgz(f):'';fs.writeFileSync(f,gz(a+par[d].join('\n')+'\n'))}
  E.rec.sort((a,b)=>a.tf-b.tf);
  E.frais=J.filter(o=>!o.g&&!o.es);let N=null;if(nuit)N=nuit(E,T,dos,dit);if(Y)try{Y.fin(J.filter(o=>o.es))}catch(e){dit('autres yeux, fin : '+e.message)}
  E.rec=E.rec.slice(-160);if(E.recF)E.recF=E.recF.slice(-30);E.NA=null;try{E.note=noteur?noteur(E):null;E.NA=notesAvance(E,T)}catch(e){dit('notes : '+e.message)}const ecran=ecrit(E,T,N);fs.writeFileSync(path.join(dos,'eye.json'),JSON.stringify(ecran));try{fs.writeFileSync(path.join(dos,'mini.json'),JSON.stringify(jour24(E,T)))}catch(e){dit('petits graphiques : '+e.message)}gardeB(fB,E.A);if(E.OP)try{E.OP.ecritO(E,T,dos)}catch(e){dit('OPT, écriture : '+e.message)}if(apres)try{apres(E,T,dos)}catch(e){dit('portefeuille : '+e.message)}
  /* le deuxième moteur, après tout le reste : une panne ne touche pas au premier, et sa mémoire d'avant est gardée */if(moteur2&&UNITE===PRINC){const av=E.V2?JSON.stringify(E.V2):null,t=now();try{moteur2({E,L,T,dos,dit,fil:E.fil});dit(`EYE V2 : ${Math.round((now()-t)/1000)} s`)}catch(e){dit('EYE V2 : '+e.message);E.V2=av?JSON.parse(av):undefined}}
  /* le troisième, après les deux autres : il ne fait que les lire */if(moteur3&&UNITE===PRINC){const av=E.V3?JSON.stringify(E.V3):null,t=now();try{moteur3({E,L,T,dos,dit,fil:E.fil});dit(`EYE V3 : ${Math.round((now()-t)/1000)} s`)}catch(e){dit('EYE V3 : '+e.message);E.V3=av?JSON.parse(av):undefined}}
  const S={...E,trace:undefined,fil:undefined,pl:undefined,frais:undefined,autres:undefined,Y:undefined,note:undefined,NA:undefined,PR:undefined,suivis:undefined,chance:undefined,OP:undefined,optR:undefined,A:Object.fromEntries(Object.entries(E.A).map(([q,X])=>{const {b,...r}=X;return [q,r]}))};fs.writeFileSync(fE+'.tmp',gz(S));fs.renameSync(fE+'.tmp',fE);
  const ouverts=Object.values(E.A).reduce((a,X)=>a+X.ev.length,0),fig=Object.values(E.A).filter(X=>X.F).length;
  dit(`actifs ${Object.keys(E.A).length} · figures suivies ${fig} · trades en cours ${ouverts} · finis dans ce passage ${J.filter(o=>!o.g&&!o.es).length}, en tout ${E.nb} · figures jugées ${E.nf} · bougies relues ${relus}, complétées ${pleins}, ratés ${rates}, remis au prochain ${suite}, annulés ${annules} · demandes ${hl.st?hl.st.n:0}, ralentis ${hl.st?hl.st.ralenti:0} · lecture ${Math.round((tl-t0)/1000)} s, calcul ${Math.round((now()-tl)/1000)} s`);
  return {E,J,ecran}}

/* ---------- ce que lit la page ---------- */
const C1='!#$%&()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[]^_`abcdefghijklmnopqrstuvwxyz{|}~',N1=C1.length;/* un caractère par prix pour les petits graphiques, deux pour ceux qui portent une figure */
export function serre(K,deux){let lo=Infinity,hi=-Infinity;for(const k of K){lo=Math.min(lo,k.l);hi=Math.max(hi,k.h)}const d=hi-lo||hi*1e-6||1,n=deux?N1*N1-1:N1-1,c=v=>{const x=Math.max(0,Math.min(n,Math.round((v-lo)/d*n)));return deux?C1[Math.floor(x/N1)]+C1[x%N1]:C1[x]};return [sig(lo,9),sig(hi,9),K.map(k=>c(k.o)+c(k.h)+c(k.l)+c(k.c)).join('')]}
export const groupe=(b,g)=>{const O=[];for(let i=b.length%g?b.length%g-g:0;i<b.length;i+=g){const L=b.slice(Math.max(0,i),i+g);if(L.length)O.push({t:L[0].t,o:L[0].o,h:Math.max(...L.map(k=>k.h)),l:Math.min(...L.map(k=>k.l)),c:L[L.length-1].c})}return O};
/* 24 h de clôtures de 15 min pour chaque actif, un caractère par prix : la vue « Tout le marché » affiche tous ses petits graphiques d'un coup (28 déc.) */
export function jour24(E,T){const M={};for(const q in E.A){const X=E.A[q],z_=en15(X),b=z_.b.concat(z_.cur?[z_.cur]:[]).slice(-97);if(b.length<8)continue;const c=b.map(k=>k.c),lo=Math.min(...c),hi=Math.max(...c),d=hi-lo||hi*1e-6||1;M[q]=[sig(lo,9),sig(hi,9),c.map(v=>C1[Math.max(0,Math.min(N1-1,Math.round((v-lo)/d*(N1-1))))]).join('')]}return {v:1,t:T,M}}
export function ecrit(E,T,N){const M=[],O=[],O4=[],EV=(E.recF||[]).slice();for(const q in E.A){const X=E.A[q],b=X.b.concat(X.cur?[X.cur]:[]);if(b.length<20)continue;const main=X.ev.find(e=>e.id===X.main),F=main?main.F:X.F,x={q};
    if(F){let i=b.findIndex(k=>k.t>=F.ta);if(i<0)i=b.length-40;const n=b.length-i,j=Math.max(0,i-Math.max(4,Math.round(n*.12))),g=Math.max(1,Math.ceil((b.length-j)/64)),K=groupe(b.slice(j),g);x.g=g;x.t=b[b.length-1].t+MS;x.b=serre(K,1);x.F=[F.key,F.s,[F.u.t,sig(F.u.v,9),F.u.m],[F.d.t,sig(F.d.v,9),F.d.m],F.ta,F.tx>=LOIN?0:Math.round(F.tx),F.C.filter(c=>c[0]>=K[0].t)]}else x.b=serre(b.slice(-24),0);
    if(x.F){const a=APC.atr(X.b.slice(-21));if(a>0)x.a=sig(a,4)}if(X.pl>90)x.d=1;if(x.F&&E.NA&&E.NA[q])x.n=E.NA[q];/* notes d'avance : [haut, bas] */if(x.F&&E.Y&&E.Y[q])x.y=E.Y[q];/* lignes vues aussi par une autre unité : [celle du haut, celle du bas], un bit par unité */M.push(x);for(const e of X.ev){if(e.es){/* un quatrième contact en cours : pour la fiche du graphique */if(e.es===3&&!e.np){const p=petit(E,e);if(p.w&&ouverte(p.w))O4.push(p)}continue}const p=petit(E,e);if(p.w)(e.fe?EV:O).push(p)}}
  const h=Object.entries(E.amb).map(([t,a])=>[+t,a[0],a[1],a[2],a[3],...(a[7]!=null?[a[7],a[8]]:[])]).sort((a,b)=>a[0]-b[0]).slice(-96);
  return {v:1,maj:T,...(E.jour?{jour:E.jour}:{}),depart:E.depart,nb:E.tot?E.tot.n:E.nb,nf:E.nf,na:M.length,amb:h,/* les pages ouvertes avant la mise à jour ne connaissent pas les TP posés : elles lisent la sortie d'avant */champ:{...E.champ,x:vieille(E.champ.x)},/* une page ouverte avant le 29 déc. ne connaît pas les sorties 14 à 17 : elle lit celle dont elles viennent */ch2:E.champ.x>13?{...E.champ,x:SORT[E.champ.x].d}:E.champ,ch3:E.champ,tpf:E.tpf||0,bas:E.bas||0,/* aucun nouveau trade : de, à, en minutes depuis l'ouverture US */...(E.champ.o&&OUV[E.champ.o]?{ov:OUV[E.champ.o]}:{}),/* la limite en bout de triangle, en % du chemin vers la pointe */...(E.champ.p?{pte:PTE[E.champ.p],...(E.champ.p===5?{ptb:PTE[5]}:{})}:{}),/* les trois garde-fous, et les news qui ont un sens : [heure, sens] */...(E.champ.g?{g:E.champ.g,nws:Object.fromEntries(Object.entries(E.nws||{}).map(([q,L])=>[q,L.filter(z=>T-z[0]<9e6).map(z=>[z[0],z[1]])]).filter(z=>z[1].length))}:{}),/* le sens du marché tel que les règles le lisent : 1, 0, -1, et s'il est en train de tourner */ma:(M=>M?[M.s||0,M.to?1:0]:null)(marcheA(E,T)),/* le même, à part : [crypto, actions], chacun [sens, tourne, montent, baissent] */mf:[0,1].map(f=>{const M=marcheA(E,T,f);return M?[M.s||0,M.to?1:0,M.u,M.d]:null}),no:E.no?{t:E.no.t,n:E.no.n,top:E.no.top||[]}:null,M,O:O.sort((a,b)=>b.t-a.t),...(O4.length?{O4}:{}),R:E.rec.slice().reverse(),rj:E.rj||[],tot:E.tot||null,me:E.me?{...ecranM(E,T),ev:EV.sort((a,b)=>b.t-a.t).slice(0,40)}:null,N:N||E.N||null}}
