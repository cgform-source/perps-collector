// EYE, ce qu'il apprend : ses notes à chaque passage, et chaque nuit une relecture de ses pertes, des versions qui s'affrontent et le guide du matin.
// Règle d'or : une idée n'est jugée que sur des trades commencés APRÈS sa naissance. Rien du passé ne sert de preuve.
import fs from 'node:fs'; import path from 'node:path'; import zlib from 'node:zlib';
import {CAL,SORT,CHX,ix,ixv,MIN,MS,paris,petit,ligne,ouverte,valeur,vaut,champE,casP,figures,decor,OUV,PTE} from './eye.mjs'; import {merite,apprendChance,parole,faussaire} from './eye_mesures.mjs'; import {apprendNote,TRN} from './eye_note.mjs'; import {SDN,APC,sdFind} from './eye_calc.mjs';

const JO=864e5,H6=6*36e5,DEMI=14*JO,FEN=28*JO,NTR=60,NJ=3,NBL=10,PREUVE=3.6,RETOUR=2.6,MAXI=24;
export const nomF=k=>k==='canal'?'Canal automatique':k==='ret'?'Retour sur la ligne':k==='ran'?'Range':k==='sym'?'Triangle symétrique':SDN[k]||k;
const r1=x=>Math.round(x*10)/10,som=(L,f)=>L.reduce((a,x)=>a+f(x),0);

/* ---------- le décor d'un trade, en questions simples ---------- */
const NY=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hour:'2-digit',minute:'2-digit',hourCycle:'h23',weekday:'short'}),nm=new Map();
function ouvUS(t){const k=Math.floor(t/MS);let v=nm.get(k);if(v===undefined){const o={};NY.formatToParts(new Date(k*MS)).forEach(p=>o[p.type]=p.value);const m=+o.hour*60+ +o.minute;v=!['Sat','Sun'].includes(o.weekday)&&m>=570&&m<630?1:0;if(nm.size>9000)nm.clear();nm.set(k,v)}return v}
/* autour de l'ouverture US : minutes depuis 9 h 30 à New York (15 h 30 à Paris), rien le week-end. Les créneaux où EYE n'ouvre rien : 1 celui de départ, 0 aucun, les autres sont essayés à côté */
const mo=new Map();
export function minO(t){const k=Math.floor(t/9e5);let v=mo.get(k);if(v===undefined){const o={};NY.formatToParts(new Date(k*9e5)).forEach(p=>o[p.type]=p.value);v=['Sat','Sun'].includes(o.weekday)?null:+o.hour*60+ +o.minute-570;if(mo.size>9000)mo.clear();mo.set(k,v)}return v==null?null:v+Math.floor((t-k*9e5)/6e4)}
export const dansO=(i,t)=>{const z=OUV[i||0];if(!z)return false;const m=minO(t);return m!=null&&m>=z[0]&&m<z[1]};
/* 29 déc. : la fin d'un triangle. Son avancement va de 0 au début à 100 à la pointe ; au-delà de la limite, EYE n'entre plus. 1 les deux tiers, 0 l'ancienne limite (85, dans eye.mjs), 4 les trois quarts à partir du 2e passage : le premier a déjà traversé la figure */
export const tard=(i,o)=>{const z=i===4&&o.n>1?75:PTE[i||0];return !!z&&o.av!=null&&/^(tri_|sym$)/.test(o.k)&&o.av>z};
export const marche=am=>am==null?0:am>=58?1:am<=42?-1:0;
const cal=(o,c)=>{const x=o.V[CAL.indexOf(c)];return x==='+'?o.s:x==='-'?-o.s:0};/* 1 d'accord avec le trade, -1 contre, 0 ne dit rien */
/* mesures utilisables dans une règle ; null = inconnu, la règle laisse passer */
const Q={n:o=>o.n,/* le marché au moment de l'entrée : 1 avec, 0 partagé, -1 contre, -2 il tourne ; les trades d'avant n'ont que la part sur 4 h */mq:o=>o.mq!=null?o.mq:o.am==null?null:marche(o.am)*o.s,sm:o=>marche(o.am)*o.s,j1:o=>o.j1?marche(o.am)*o.s:0,fs:o=>o.fs?o.fs*o.s:0,us:o=>ouvUS(o.t),nu:o=>o.hr<7?1:0,k:o=>o.k,av:o=>o.av,nt:o=>o.nt,h:o=>o.h,m1:o=>o.m1,m4:o=>o.m4,rr:o=>o.r[1],lv:o=>o.lv,rx:o=>o.rs==null?null:o.s>0?50-o.rs:o.rs-50,ag:o=>o.ag,vr:o=>o.vr,pe:o=>o.pe,da:o=>o.da==null?null:o.da*o.s,yx:o=>o.yx==null?null:o.yx?1:0,/* le 5 min voit la même ligne au même endroit */y5:o=>o.yx==null?null:o.yx&1?1:0,/* triangle ou canal, et le 5 min voit la même ligne */tc:o=>o.yx==null?null:o.yx&1&&/^(tri_|can_|sym)/.test(o.k)?1:0,
  /* 29 déc. : par où sortent les autres figures (1 : du côté du trade), la news derrière la dernière grande bougie, et la part du hasard dans la figure */vo:o=>o.vo==null?null:(o.vo>=60?1:o.vo<=40?-1:0)*o.s,gn:o=>o.gn??null,fx:o=>o.fx??null};
export function passe(R,o){const [q,op,v]=R,x=q.startsWith('c:')?cal(o,q.slice(2)):Q[q]?Q[q](o):null;if(x==null)return true;return op==='<='?x<=v:op==='>='?x>=v:op==='='?x===v:x!==v}

/* ---------- les idées possibles : nom affiché, où sont les pertes, ce qui est essayé ---------- */
const nb=x=>String(x).replace('.',','),mini=t=>/^[A-ZÉÀ][a-zé’]/.test(t)?t[0].toLowerCase()+t.slice(1):t;
const REG=[
  [['n','<=',1],'Un seul passage, pas de ping-pong','dès le 2e passage du ping-pong','de ne faire qu’un passage'],
  [['n','<=',2],'S’arrête au 2e passage','à partir du 3e passage du ping-pong','de m’arrêter au 2e'],
  [['n','<=',3],'S’arrête au 3e passage','à partir du 4e passage du ping-pong','de m’arrêter au 3e'],
  [['sm','>=',0],'Jamais contre le marché','quand je trade contre le marché','de ne plus aller contre lui'],
  [['sm','=',1],'Seulement dans le sens du marché','quand le marché n’est pas avec moi','de n’entrer que dans son sens'],
  [['mq','>=',0],'Jamais contre le marché, et rien pendant qu’il tourne','quand le marché est contre moi ou en train de tourner','de suivre le marché'],
  [['j1','>=',0],'Premier trade du jour dans le sens du marché','sur un premier trade du jour contre le marché','de commencer la journée dans son sens'],
  [['fs','>=',0],'Dans le sens annoncé par la figure','quand je trade contre le sens annoncé par la figure','de suivre ce qu’elle annonce'],
  [['us','=',0],'Pas de trade à l’ouverture US','pendant l’heure d’ouverture US','de ne pas entrer à ce moment-là'],
  [['nu','=',0],'Pas de trade entre minuit et 7 h','entre minuit et 7 h','de ne pas entrer la nuit'],
  [['av','<=',50],'Pas trop près de la pointe','quand la figure arrive près de sa pointe','d’entrer plus tôt dans la figure'],
  [['nt','>=',2],'La ligne a déjà tenu 2 fois','quand la ligne n’a pas encore fait ses preuves','d’attendre qu’elle ait tenu 2 fois'],
  [['nt','>=',3],'La ligne a déjà tenu 3 fois','quand la ligne a tenu moins de 3 fois','d’attendre une ligne plus solide'],
  [['h','>=',1],'Figures d’au moins 1 % de haut','sur les figures très étroites','de les laisser passer'],
  [['h','<=',3],'Figures de moins de 3 % de haut','sur les figures très hautes','de les laisser passer'],
  [['m1','>=',-3],'N’entre pas si le prix arrive trop vite','quand le prix arrive très vite sur la ligne','de laisser passer ces moments-là'],
  [['m4','>=',-5],'Pas contre un fort élan','quand un fort élan de 4 h pousse contre moi','de ne pas m’y opposer'],
  [['rr','<=',1.5],'Seulement si le stop est proche','quand le stop est loin','de n’entrer que si le stop est proche'],
  [['lv','>=',70],'Seulement les tokens très échangés','sur les tokens peu échangés','de rester sur les plus échangés'],
  [['rx','>=',5],'RSI bas pour un long, haut pour un short','quand le RSI n’est pas de mon côté','d’attendre un RSI favorable'],
  [['ag','<=',120],'Figures jeunes','sur les figures qui durent depuis longtemps','de préférer les plus récentes'],
  [['ag','>=',60],'Figures bien installées','sur les figures trop récentes','d’attendre qu’elles s’installent'],
  [['vr','<=',2.5],'Pas après une bougie de gros volume','juste après une bougie de gros volume','de laisser passer ces moments-là'],
  [['pe','>=',0],'Dans le sens de la pente','quand je trade contre la pente de la figure','de suivre sa pente'],
  [['yx','=',1],'Seulement si deux unités la voient','quand une seule unité de temps voit la figure','de n’entrer que si deux unités la voient'],
  [['y5','=',1],'Seulement si le 5 min confirme','quand le 5 min ne voit pas la même figure','d’attendre que le 5 min confirme'],
  [['tc','=',1],'Triangle ou canal, confirmé par le 5 min','sur les autres figures, ou sans l’accord du 5 min','de ne prendre que les triangles et les canaux confirmés par le 5 min'],
  [['da','>=',0],'Le marché tourne dans le bon sens','quand le marché est en train de se retourner contre moi','d’attendre qu’il tourne dans mon sens'],
  [['vo','>=',0],'Jamais contre les figures qui viennent de casser','quand les autres figures sortent dans l’autre sens','de suivre les autres figures'],
  [['gn','>=',0],'Écoute la news derrière une grande bougie','quand une grande bougie disait le contraire','de regarder s’il y a une news derrière'],
  [['fx','<=',10],'Seulement les figures que le hasard fabrique rarement','sur les figures que le hasard fabrique souvent','de ne garder que les figures rares']];
export const NC={ema:'Moyennes EMA',vwap:'VWAP',boll:'Bandes de Bollinger',fib:'Fibonacci',macd:'MACD',cis:'Les ciseaux',veille:'Haut et bas de la veille',zones:'Zones d’achat et de vente',nauto:'Supports et résistances',pieg:'Traders piégés',vfc:'Vraie ou fausse cassure',seuil:'Seuil de cassure',canal:'Canal automatique',ferme:'Le canal qui se referme',ltd:'Lignes de tendance',moyg:'Moyennes des grandes unités',bonne:'La bonne moyenne',even:'L’éventail des EMA',ecart:'L’écart maximal',sar:'Les points qui rattrapent',acc:'L’accélération',setup:'Détection setup',sonde:'Le coup de sonde',transf:'Figures qui se transforment',rond:'Le dos rond',pend:'Le pendule',brot:'La bougie rotative',deja:'Déjà vu',rsi:'RSI sous le graphique',rails:'Les rails du RSI',seuils:'Les vrais seuils du RSI',terr:'Le territoire du RSI',div:'Divergence en préparation',rang:'Ranges',poup:'La figure dans la figure',comb:'La combinaison',rsirot:'Le RSI rotatif',plan:'Plan du moteur'};
const FIG=['tri_a','tri_d','bis_a','bis_d','drp_h','drp_b','can_a','can_d','ran','sym','canal'];
const regle=r=>{const k=JSON.stringify(r),d=REG.find(z=>JSON.stringify(z[0])===k);if(d)return {nom:d[1],ou:d[2],et:d[3]};const [q,op,v]=r;if(q==='k')return op==='!='?{nom:`Évite la figure « ${nomF(v)} »`,ou:`sur la figure « ${nomF(v)} »`,et:'de la laisser passer'}:{nom:`Seulement la figure « ${nomF(v)} »`,ou:'sur les autres figures',et:`de ne garder que « ${nomF(v)} »`};
  if(q.startsWith('c:')){const c=NC[q.slice(2)]||q.slice(2);return v===1?{nom:`Quand « ${c} » est d’accord`,ou:`quand « ${c} » n’est pas d’accord`,et:'d’attendre son accord'}:{nom:`Jamais contre « ${c} »`,ou:`quand « ${c} » dit le contraire`,et:'de l’écouter'}}return {nom:`${q} ${op} ${nb(v)}`,ou:'',et:''}};
/* façons d'entrer, de se protéger et de sortir */
const FAC=[['x',0,'Garde tout jusqu’à la ligne d’en face'],['x',1,'TP partiel à mi-course, stop inchangé'],['x',2,'TP partiel, break-even, sortie sur la ligne qui bouge'],['x',3,'TP partiel à 40 % du chemin'],['x',4,'TP partiel à 60 % du chemin'],['x',5,'Sort tout à mi-course'],['x',6,'Sort dès qu’une bougie ferme au-delà de la ligne'],['x',7,'Deux TP partiels'],['x',8,'TP partiel et TP final posés à l’entrée'],['x',9,'Tout garder jusqu’au TP posé à l’entrée'],['x',10,'TP posés à l’entrée, stop inchangé'],['x',11,'TP partiel, puis stop suiveur'],['x',12,'TP partiel, puis stop suiveur, sans TP final'],['x',13,'Deux TP partiels, puis TP final posé'],['x',18,'Break-even au risque, et la moitié du gain gardée si le marché tourne'],['x',14,'Break-even dès que le gain égale la moitié du risque'],['x',15,'Break-even dès que le gain égale le risque'],['x',16,'Stop suiveur dès l’entrée'],['x',17,'Sortie au bout de 4 h'],['s',0,'Stop juste derrière la ligne'],['s',1,'Stop derrière la dernière mèche'],['s',2,'Stop derrière toute la figure'],['e',0,'Entre dès que la ligne est touchée'],['e',1,'Attend un rejet avant d’entrer'],['o',0,'Trade aussi autour de l’ouverture US'],['o',1,'Pas de trade de 15 h 15 à 16 h'],['o',2,'Pas de trade de 15 h 30 à 16 h'],['o',3,'Pas de trade de 15 h 30 à 16 h 30'],['o',4,'Pas de trade de 15 h 15 à 15 h 45'],['o',5,'Pas de trade de 15 h 15 à 16 h 30'],['o',6,'Pas de trade de 15 h à 16 h'],['o',7,'Pas de trade de 15 h 30 à 15 h 45'],['p',0,'Trade un triangle presque jusqu’à sa pointe'],['p',1,'Pas de trade après les deux tiers d’un triangle'],['p',2,'Pas de trade après la moitié d’un triangle'],['p',3,'Pas de trade après les trois quarts d’un triangle'],['p',4,'Va plus loin dans un triangle si un premier passage a déjà payé']];
const nomFac=(c,v)=>(FAC.find(z=>z[0]===c&&z[1]===v)||[])[2]||'';
const cleI=i=>i.r?'r'+JSON.stringify(i.r):i.c+i.v,nomI=i=>i.ot?`Sans la règle : ${mini(regle(i.r).nom)}`:i.r?regle(i.r).nom:nomFac(i.c,i.v);
/* une idée appliquée à la version en place */
const avec=(ch,i)=>i.ot?{...ch,f:ch.f.filter(r=>JSON.stringify(r)!==JSON.stringify(i.r))}:i.r?{...ch,f:ch.f.concat([i.r])}:{...ch,[i.c]:i.v};
const deja=(ch,i)=>i.ot?!ch.f.some(r=>JSON.stringify(r)===JSON.stringify(i.r)):i.r?ch.f.some(r=>JSON.stringify(r)===JSON.stringify(i.r)):(ch[i.c]??0)===i.v;

/* ---------- compter ----------
   un trade commencé avant les TP posés à l'entrée n'a pas ce résultat-là : on prend la même sortie, avec la ligne qui bouge */
export const res=(v,o)=>{const R=v.e?o.R1:o.R;return R?R[ixv(R,v)[0]]??null:null},prend=(v,o)=>!o.fe&&!o.pz&&!(v.o&&dansO(v.o,o.t))&&!(v.p&&tard(v.p,o))&&v.f.every(r=>passe(r,o));
/* compté à l'écran ? Les trades d'avant une règle restent (dj) */
export const pris=(E,o)=>o.dj&&!o.fe?1:prend(E.champ,o)?1:0;
/* moyenne et marge d'erreur : les trades d'un même quart de journée se ressemblent, ils comptent ensemble */
function moy(L){/* L : [bloc, poids, valeur] */let W=0,S=0,n=0;const B=new Map();for(const [b,w,x] of L){W+=w;S+=w*x;n++}if(!n||!(W>0))return {n:0,g:null,m:null};const g=S/W;for(const [b,w,x] of L)B.set(b,(B.get(b)||0)+w*(x-g));let v=0;for(const u of B.values())v+=u*u;const J=B.size;return {n,g,m:J>2?1.96*Math.sqrt(v*J/(J-1))/W:null,J}}
const bloc=t=>Math.floor((t+36e5)/H6);
/* une version contre celle en place, sur les mêmes heures */
export function duel(v,c,L){const B=new Map();let nv=0,nc=0,sv=0,sc=0;const jours=new Set();for(const o of L){const b=bloc(o.t);let z=B.get(b);if(!z)B.set(b,z=[0,0,0,0]);if(prend(v,o)){const x=res(v,o);if(x!=null){nv++;sv+=x;z[0]++;z[1]+=x;jours.add(paris(o.t).j)}}if(prend(c,o)){const x=res(c,o);if(x!=null){nc++;sc+=x;z[2]++;z[3]+=x}}}
  if(!nv||!nc)return {n:nv,nc,d:null,z:0,J:B.size,j:jours.size};const mv=sv/nv,mc=sc/nc;let q=0;for(const [a,b,e,f] of B.values()){const u=(b-mv*a)/nv-(f-mc*e)/nc;q+=u*u}const J=B.size,se=J>1?Math.sqrt(q*J/(J-1)):Infinity;/* peu de quarts de journée = preuve moins solide : l'écart est ramené à sa vraie valeur (loi de Student) */const t=se>1e-9?(mv-mc)/se:0,nu=Math.max(1,J-1);return {n:nv,nc,gv:mv,gc:mc,d:mv-mc,se,z:t*(1-1/(4*nu))/Math.sqrt(1+t*t/(2*nu)),J,j:jours.size}}

/* ---------- les notes : figures, habitudes, calques, stops ---------- */
function notes(E,T,L,G){const ch={...E.champ,f:[]},w=o=>Math.pow(2,-(T-o.t)/DEMI),pt=(F,v=ch)=>{const O=[];for(const o of F){const x=res(v,o);if(x!=null)O.push([bloc(o.t),w(o),100*x])}const m=moy(O);return [m.g==null?null:r1(m.g),m.m==null?null:r1(m.m),m.n]},part=(F,f)=>{let a=0,b=0,n=0;for(const o of F){const x=f(o);if(x==null)continue;const p=w(o);n++;b+=p;if(x>0)a+=p}return [n?Math.round(100*a/b):null,n]};
  const K=[...new Set(FIG.concat(L.map(o=>o.k)))].filter(k=>L.some(o=>o.k===k)||G.some(o=>o.k===k)),fg=K.map(k=>{const F=L.filter(o=>o.k===k),H=G.filter(o=>o.k===k);return {k,nom:nomF(k),lt:part(F,o=>o.lt),sy:part(H,o=>o.sy),z:part(F,o=>o.z),g:pt(F)}});
  /* les autres figures de la détection (double sommet, épaule-tête-épaule…) : pas de ligne à trader, on note seulement si elles annoncent le bon sens */
  const au=[...new Set(G.map(o=>o.k))].filter(k=>!FIG.includes(k)&&!L.some(o=>o.k===k)).map(k=>({k,nom:nomF(k),sy:part(G.filter(o=>o.k===k),o=>o.sy)}));
  /* autour de l'ouverture US, tranche par tranche, trades refusés compris : [de, à, moyenne, marge, nombre] */const ou=[[-60,-30],[-30,-15],[-15,0],[0,15],[15,30],[30,45],[45,60],[60,90],[90,120]].map(([a,b])=>[a,b,...pt(L.filter(o=>{const m=minO(o.t);return m!=null&&m>=a&&m<b}))]);
  const J1=L.filter(o=>o.j1),NEU=L.filter(o=>o.R&&o.R.length>24),NE2=L.filter(o=>o.R&&o.R.length>42),hb=[...(NE2.length?[['Avant le TP partiel',[['stop inchangé',pt(NE2,{...ch,x:8})],['break-even dès la moitié du risque',pt(NE2,{...ch,x:14})],['break-even dès le risque',pt(NE2,{...ch,x:15})],['stop suiveur',pt(NE2,{...ch,x:16})],['sortie au bout de 4 h',pt(NE2,{...ch,x:17})]]]]:[]),...(NEU.length?[['Le TP final',[['posé à l’entrée',pt(NEU,{...ch,x:8})],['sur la ligne qui bouge',pt(NEU,{...ch,x:2})]]],['Après le TP partiel',[['break-even',pt(NEU,{...ch,x:8})],['stop suiveur',pt(NEU,{...ch,x:11})],['suiveur, sans TP final',pt(NEU,{...ch,x:12})]]]]:[]),['TP partiel',[['un, à mi-course',pt(L)],['deux',pt(L,{...ch,x:E.tpf?13:7})],['aucun',pt(L,{...ch,x:E.tpf?9:0})]]],['Premier trade du jour',[['sens du marché',pt(J1.filter(o=>marche(o.am)*o.s>0))],['sens contraire',pt(J1.filter(o=>marche(o.am)*o.s<0))]]],['Ping-pong',[['1er passage',pt(L.filter(o=>o.n===1))],['2e passage',pt(L.filter(o=>o.n===2))],['3e et après',pt(L.filter(o=>o.n>2))]]],['Façon d’entrer',[['dès la ligne',pt(L,{...ch,e:0})],['après un rejet',pt(L,{...ch,e:1})]]]];{const V2=L.filter(o=>o.yx!=null);if(V2.length)hb.push(['Figure vue sur deux unités',[['oui',pt(V2.filter(o=>o.yx))],['non',pt(V2.filter(o=>!o.yx))]]])}
  const ca=CAL.map(c=>{const A=L.filter(o=>cal(o,c)>0),B=L.filter(o=>cal(o,c)<0);return {c,nom:NC[c],o:pt(A),x:pt(B)}});
  /* la meilleure équipe : les trois calques les plus sûrs, et ce que rapportent les trades quand les trois sont d'accord */
  const T3=ca.filter(q=>q.o[2]>=NTR&&q.o[1]!=null).sort((a,b)=>(b.o[0]-b.o[1])-(a.o[0]-a.o[1])).slice(0,3).map(q=>q.c),eq=T3.length===3?{c:T3,g:pt(L.filter(o=>T3.every(c=>cal(o,c)>0)))}:null;
  /* cas déjà vécus, du plus précis au plus large : figure, sens du trade, sens du marché */
  const cas={};for(const o of L){const m=marche(o.am)*o.s;for(const k of [`${o.k}|${o.s}|${m}`,`${o.k}|${o.s}`,o.k,''])(cas[k]=cas[k]||[]).push(o)}for(const k in cas){if(cas[k].length<8)delete cas[k];else cas[k]=pt(cas[k])}
  /* la preuve des notes : ce que donnent les trades de chaque tranche, seulement ceux notés à leur entrée. [moyenne, marge, nombre, % gagnants] */
  const VN=L.filter(o=>o.no!=null&&o.n>0),pn=TRN.map(([a,z])=>{const F=VN.filter(o=>o.no>=a&&o.no<z),g=F.map(o=>res(ch,o)).filter(x=>x!=null);return [...pt(F),g.length?Math.round(100*g.filter(x=>x>0).length/g.length):null]});
  /* les choix du dashboard, sur les mêmes trades : d'autres stops, d'autres sorties. Pour 100 $ risqués avec ce stop-là */
  const VZ=L.filter(o=>o.Z&&!/[.mM]/.test(o.ZW)),cx=VZ.length?CHX.map(([k,v],i)=>{const O=VZ.filter(o=>o.Z[i]!=null).map(o=>[bloc(o.t),w(o),100*o.Z[i]]),m=moy(O);return [k,v,m.g==null?null:r1(m.g),m.m==null?null:r1(m.m),m.n]}).concat([['e',0,...pt(VZ)]]):null;
  return {cas,fg,au,hb,ca,eq,ou,st:[0,1,2].map(s=>pt(L,{...ch,s})),so:SORT.map((_,x)=>pt(L,{...ch,x})),tout:pt(L),...(VN.length?{no:pn}:{}),...(cx?{cx}:{})}}

/* ---------- la nuit ---------- */
const idee=(T,o)=>({ne:T,...o}),depart=T=>[{c:'x',v:0},{c:'x',v:1},{c:'x',v:3},{c:'x',v:4},{c:'x',v:5},{c:'x',v:6},{c:'x',v:7},{c:'s',v:0},{c:'s',v:2},{c:'e',v:1},{r:['n','<=',1]},{r:['n','<=',2]},{r:['sm','>=',0]},{r:['j1','>=',0]},{r:['fs','>=',0]},{r:['us','=',0]}].map(o=>idee(T,o));
const TOUTES=()=>FAC.map(([c,v])=>({c,v})).concat(REG.filter(z=>z[0][0]!=='us').map(z=>({r:z[0]})),FIG.map(k=>({r:['k','!=',k]})),CAL.flatMap(c=>[{r:['c:'+c,'=',1]},{r:['c:'+c,'>=',0]}]));
/* 28 déc., nuit (EYE doit trader comme un trader humain) : depuis que les TP sont posés à l'entrée, EYE peut en changer la forme, mais plus revenir de lui-même à une sortie qui n'est pas posée. L'ancienne reste mesurée à côté, pour comparer */
const posable=(E,i)=>!(E.tpf&&i.c==='x'&&!SORT[i.v].f);
const txt$=x=>(x>0?'+':x<0?'−':'')+nb(Math.abs(r1(100*x)))+' $';

export function apprend(E,T,L){const P=E.app,ch=E.champ,recent=L.filter(o=>o.t>=T-FEN);P.nuits++;const note=(k,nom,x)=>{P.carnet.unshift({t:T,n:P.nuits,k,nom,x});P.carnet=P.carnet.slice(0,60)};let appris=null;
  /* 1. les versions s'affrontent, chacune seulement sur les trades commencés après sa naissance */
  const juge=()=>P.idees.filter(i=>!deja(E.champ,i)).map(i=>({i,...duel(avec(E.champ,i),E.champ,recent.filter(o=>o.t>=i.ne))}));let D=juge();
  const mur=q=>q.n>=NTR&&T-q.i.ne>=NJ*JO&&q.J>=NBL&&q.n>=.2*q.nc,gagne=D.filter(q=>posable(E,q.i)&&mur(q)&&q.z>=(q.i.ot?RETOUR:PREUVE)).sort((a,b)=>b.z-a.z)[0];
  if(gagne){const i=gagne.i,v=avec(ch,i);E.champ={...v,id:'v'+P.nuits+'_'+T/MIN,ne:T};P.passe.unshift({t:T,id:ch.id,e:ch.e,s:ch.s,x:ch.x,f:ch.f,...(ch.o?{o:ch.o}:{}),...(ch.p?{p:ch.p}:{})});P.passe=P.passe.slice(0,20);appris=nomI(i);note('ok',i.ot?`Abandonné : ${mini(regle(i.r).nom)}.`:`Appris : ${mini(nomI(i))}.`,`${txt$(gagne.d)} par trade, sur ${gagne.n} trades jamais vus`);
    P.idees=P.idees.filter(z=>cleI(z)!==cleI(i)||z.ot!==i.ot);/* ce qui vient d'être changé reste surveillé : si ça n'aide plus, retour en arrière */P.idees.push(i.ot?idee(T,{r:i.r}):i.r?idee(T,{r:i.r,ot:1}):idee(T,{c:i.c,v:ch[i.c]??0}));D=juge()}
  /* 2. les idées qui n'aident pas laissent leur place */
  const out=new Set();for(const q of D){const j=(T-q.i.ne)/JO;if(q.i.ot)continue;if(q.n>=150&&j>=5&&q.z<=-1.8){out.add(q.i);note('no',`Abandonné : ${mini(nomI(q.i))}.`,`${txt$(q.d)} par trade`)}else if(j>=21&&q.n>=300&&q.z<1){out.add(q.i);note('no',`Laissé de côté : ${mini(nomI(q.i))}.`,'ne change presque rien')}else if(j>=14&&q.n<NTR){out.add(q.i);note('no',`Laissé de côté : ${mini(nomI(q.i))}.`,'trop peu de trades')}}
  for(const i of out)P.vu[cleI(i)]=T;P.idees=P.idees.filter(i=>!out.has(i));
  /* 3. relecture des pertes : quel groupe de trades fait perdre le plus ? ça donne une idée, jugée seulement sur la suite */
  P.pertes=null;const pris=recent.filter(o=>o.t>=T-14*JO&&prend(E.champ,o)&&res(E.champ,o)!=null),libre=i=>!P.idees.some(z=>cleI(z)===cleI(i))&&!deja(E.champ,i)&&!(P.vu[cleI(i)]>T-10*JO);
  if(pris.length>=40){const O=[];for(const i of TOUTES()){if(!i.r)continue;const g=pris.filter(o=>passe(i.r,o)),m=pris.length-g.length;if(m<Math.max(12,.06*pris.length)||g.length<.3*pris.length)continue;const d=duel(avec(E.champ,i),E.champ,pris);if(d.z>0){const x=som(pris.filter(o=>!passe(i.r,o)),o=>res(E.champ,o))/m;O.push({i,z:d.z,x,m})}}O.sort((a,b)=>b.z-a.z);
    const q=O.find(z=>z.x<0&&z.z>=.8);P.pertes={rien:1};if(q){const r=regle(q.i.r);P.pertes={ou:r.ou,et:libre(q.i)?r.et:null,n:q.m,g:r1(100*q.x)};if(libre(q.i)&&P.idees.length<MAXI){P.idees.push(idee(T,{...q.i,src:'pertes'}));note('at',`À l’essai : ${mini(nomI(q.i))}.`,'vient de la relecture des pertes')}}
    /* une deuxième idée : la meilleure piste encore jamais essayée */const q2=O.find(z=>libre(z.i)&&z.z>=1.2);if(q2&&P.idees.length<MAXI){P.idees.push(idee(T,{...q2.i,src:'piste'}));note('at',`À l’essai : ${mini(nomI(q2.i))}.`,'nouvelle piste')}}
  /* 4. sinon, une idée au hasard : la curiosité fait partie du travail */
  if(pris.length>=40&&P.idees.length<MAXI-4&&P.nuits%2===0){const C=TOUTES().filter(i=>libre(i)&&posable(E,i));if(C.length){let s=(Math.floor(T/MIN)*48271)%2147483647;s=(s*16807)%2147483647;const i=C[s%C.length];P.idees.push(idee(T,{...i,src:'hasard'}));note('at',`À l’essai : ${mini(nomI(i))}.`,'par curiosité')}}
  return appris}

function guide(E,T,L,appris){const ch={...E.champ,f:[]},O=[],pa=paris(T),pt=F=>{const Z=[];for(const o of F){const x=res(ch,o);if(x!=null)Z.push([bloc(o.t),Math.pow(2,-(T-o.t)/DEMI),100*x])}return moy(Z)};
  for(const k of new Set(L.map(o=>o.k)))for(const s of [1,-1]){const m=pt(L.filter(o=>o.k===k&&o.s===s));if(m.n>=25&&m.m!=null)O.push({k,nom:nomF(k),s,g:r1(m.g*m.n/(m.n+40)),n:m.n,b:m.g-m.m/1.96,h:m.g+m.m/1.96})}
  const oui=O.filter(z=>z.b>0).sort((a,b)=>b.g-a.g).slice(0,3).map(({k,nom,s,g,n})=>({k,nom,s,g,n}));
  const M=[['À partir du 3e passage',L.filter(o=>o.n>2)],['L’heure d’ouverture US',L.filter(o=>ouvUS(o.t))],['Entre minuit et 7 h',L.filter(o=>o.hr<7)],['Contre le sens du marché',L.filter(o=>marche(o.am)*o.s<0)]].map(([t,F])=>({t,...pt(F)})).concat(O.map(z=>({t:`${z.nom}, en ${z.s>0?'long':'short'}`,n:z.n,g:z.g,h:z.h})));
  const non=M.filter(z=>z.n>=25&&z.g!=null&&(z.h!=null?z.h:z.g+(z.m||0)/1.96)<0).sort((a,b)=>a.g-b.g).slice(0,3).map(z=>({t:z.t,g:r1(z.g),n:z.n}));
  const h0=T-JO,hier=L.filter(o=>o.f>=h0),pris=hier.filter(o=>prend(E.champ,o)&&res(E.champ,o)!=null);
  return {t:T,j:pa.j,h:pa.h,m:pa.m,oui,non,n:L.length,hier:{n:hier.length,g:pris.length?r1(100*som(pris,o=>res(E.champ,o))/pris.length):null,appris}}}

/* ---------- appelé à chaque passage ---------- */
export function lisJournal(dos){const D=path.join(dos,'journal'),O=[];if(!fs.existsSync(D))return O;for(const f of fs.readdirSync(D).filter(f=>f.endsWith('.gz')).sort().slice(-120))for(const l of zlib.gunzipSync(fs.readFileSync(path.join(D,f))).toString().split('\n'))if(l)O.push(JSON.parse(l));return O}
/* ---------- l'historique des trades finis ----------
   histo.json : une ligne par trade fini de la version en place, du plus ancien au plus récent (quatorze jours au plus), et un compte par jour gardé pour toujours.
   [actif, entrée, sortie (minutes), sens, figure, passage, fin, résultat pour 100 $ risqués, prix d'entrée, stop, 1er TP partiel (minute), sens de la figure, 1 si la version l'aurait pris, plus haut atteint, sa minute, début de la figure (minute), part des tokens qui montaient, fois où la ligne avait déjà tenu, hauteur de la figure en %]. J : jour → [trades, gagnants, gains, pertes]
   28 déc., soir : un trade est écrit dès que la version en place en est sortie. Avant, il attendait la fin de tous les essais (stops plus larges…) : il manquait au total pendant des heures.
   lat : ce que valaient les trades ouverts, à chaque passage : [minute, valeur pour 100 $ risqués par trade, nombre] */
/* le décor, pour retrouver les cas ressemblants (« déjà vu ») : ajouté le 28 déc. au soir, les lignes d'avant sont complétées avec le journal */
const decorH=(a,o,ta)=>{while(a.length<15)a.push(null);a[15]=Math.round((ta||o.t-(o.ag||0)*MS)/MIN);a[16]=o.am??null;a[17]=o.nt??null;a[18]=o.h!=null?Math.round(o.h*100)/100:null;a[19]=o.yx??null/* vue aussi par une autre unité : un bit par unité */;if(o.no!=null)a[20]=o.no/* sa note à l'entrée */};
const HMAX=6500,HJ=14*JO,dernier=X=>X.cur?X.cur.c:X.b&&X.b.length?X.b[X.b.length-1].c:0;
export function histo(E,T,dos,L){const f=path.join(dos,'histo.json'),m=u=>Math.round(u/MIN);let H=null;try{H=JSON.parse(fs.readFileSync(f,'utf8'))}catch(e){}const neuf=!H||H.v!==1||!Array.isArray(H.L);if(neuf)H={v:1,T:0,depart:E.depart,J:{},L:[]};
  const cle=a=>a[0]+'|'+a[1]+'|'+a[3]+'|'+a[5],deja_=new Set(H.L.map(cle)),R=new Map((E.rec||[]).map(x=>[x.id,x])),N=[];
  const pose=(o,z,g)=>{const cE=champE(E,o),x=res(cE,o);if(x==null)return;const pr=pris(E,o),r=z?z.r:Math.round(100*x),tf=z&&z.tf||o.f,a=[o.q,m(z?z.t:g),m(tf),o.s,o.k,o.n,z?z.w:(W=>W[ixv(W,cE)[0]]||'')((cE.e?o.W1:o.W)||''),r,z?z.p:0,z&&z.sl||0,z&&z.tm?m(z.tm):0,o.fs,pr];if(deja_.has(cle(a)))return;deja_.add(cle(a));if(o.mx!=null)a.push(Math.max(r,Math.round(100*o.mx)),m(o.mt||tf));decorH(a,o,z&&z.F?z.F.ta:0);N.push(a);
    if(pr){const j=paris(tf).j,c=H.J[j]||(H.J[j]=[0,0,0,0]);c[0]++;if(r>0){c[1]++;c[2]+=r}else c[3]+=r}};
  for(const o of neuf?L:E.frais||[])if(neuf||!o.hi)pose(o,R.get(`${o.q}|${o.t/MIN}|${o.s}|${o.n}`),E.champ.e&&o.t1?o.t1:o.t);
  /* un trade ouvert que la version en place n'aurait pas pris (règle apprise depuis) : suivi pour apprendre, jamais compté à l'écran */
  for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es)ev.np=pris(E,ligne(ev,T))?0:1;
  for(const q in E.A)for(const ev of E.A[q].ev||[]){if(ev.es||ev.hi&&!neuf)continue;const z=petit(E,ev);if(!z.w||ouverte(z.w)||!z.tf)continue;ev.hi=1;pose(ligne(ev,z.tf),z,z.t)}
  if(!neuf&&H.L.some(a=>a.length<19)){const Jn=new Map((L||[]).map(o=>[`${o.q}|${o.t/MIN}|${o.s}|${o.n}`,[o,0]]));for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es)Jn.set(ev.id,[ligne(ev,T),ev.F.ta]);for(const a of H.L)if(a.length<19){const x=Jn.get(cle(a));if(x)decorH(a,x[0],x[1])}}
  H.L=H.L.concat(N).sort((a,b)=>a[2]-b[2]).filter(x=>T/MIN-x[2]<HJ/MIN).slice(-HMAX);H.T=T;/* la liste courte des trades finis, lue par la page : les mêmes trades comptés qu'ici */{const N0=new Set(H.L.filter(a=>!a[12]).map(cle));for(const x of E.rec||[])if(N0.has(`${x.q}|${m(x.t)}|${x.s}|${x.n}`))x.np=1}
  /* 28 déc., nuit : les premiers trades avaient été écrits sans prix d'entrée ni stop, et « Comme moi » les écartait. Retrouvés une seule fois ; le latent d'avant est refait avec eux */
  if(!H.st1){H.st1=1;try{const n=stops1(E,H,L);if(n){const l=Array.isArray(H.lat)?H.lat:[],i=l.findIndex(x=>x[0]%30),v=i<0?[]:l.slice(i);H.lat=refait(E,T,H).filter(x=>!v.length||x[0]<v[0][0]).concat(v)}}catch(e){H.st1=0}}
  if(!Array.isArray(H.lat))try{H.lat=refait(E,T,H)}catch(e){H.lat=[]}{let a=0,n=0;for(const q in E.A){const X=E.A[q],px=dernier(X);for(const ev of X.ev||[]){if(ev.es)continue;const v=valeur(E,ev,px);if(v!=null&&!ev.np){a+=100*v;n++}}}H.lat=H.lat.filter(x=>x[0]<m(T)&&m(T)-x[0]<HJ/MIN);H.lat.push([m(T),Math.round(a),n])}if(E.me&&E.me.mk.length)H.mk=E.me.mk;/* le simple achat de tout le marché : la deuxième ligne de la courbe */
  /* 29 déc. : le sens du marché, une mesure par demi-heure (part des tokens qui montent sur 4 h), pour la bande sous la courbe */{const A=new Map((H.am||[]).map(x=>[x[0],x]));for(const t in E.amb){const k=m(+t);if(k%30)continue;const [u,d]=E.amb[t];if(u+d>9)A.set(k,[k,Math.round(100*u/(u+d))])}if(!H.am)/* avant : ce que les trades avaient noté à leur entrée */for(const a of H.L){const k=Math.round(a[1]/30)*30;if(a[16]!=null&&!A.has(k))A.set(k,[k,a[16]])}H.am=[...A.values()].filter(x=>m(T)-x[0]<HJ/MIN).sort((a,b)=>a[0]-b[0])}
  const S=Object.values(H.J).reduce((a,c)=>a.map((v,i)=>v+c[i]),[0,0,0,0]);E.tot={c:1,n:S[0],w:S[1],g:S[2],p:S[3],J:Object.entries(H.J).sort((a,b)=>a[0]<b[0]?-1:1).slice(-30)};fs.writeFileSync(f+'.tmp',JSON.stringify(H));fs.renameSync(f+'.tmp',f);return H}
/* le stop est dans le journal, en bougies moyennes ; les bougies de ce moment-là sont encore gardées (dix jours). Le prix d'entrée exact n'est écrit nulle part : la dernière clôture, ramenée dans la bougie de l'entrée (un écart d'un pour cent ne change presque rien à une distance en %) */
export function stops1(E,H,L){const Jn=new Map((L||[]).map(o=>[`${o.q}|${o.t/MIN}|${o.s}|${o.n}`,o])),R=new Map();let n=0;const met=(a,p,d)=>{a[8]=+p.toPrecision(7);a[9]=+(p-a[3]*d).toPrecision(7);n++};const reste=[];
  for(const a of H.L){if(a[8]&&a[9]){const d=Math.abs(a[8]-a[9])/a[8],o=Jn.get(`${a[0]}|${a[1]}|${a[3]}|${a[5]}`);if(o&&o.r&&o.r[E.champ.s]>0)(R.get(a[0])||R.set(a[0],[]).get(a[0])).push(d/o.r[E.champ.s]);continue}
    const o=Jn.get(`${a[0]}|${a[1]}|${a[3]}|${a[5]}`),r=o&&o.r&&o.r[E.champ.s];if(!(r>0))continue;const b=(E.A[a[0]]||{}).b||[],t=a[1]*MIN,i=b.findIndex(k=>k.t+MS>t),A=i<0?b:b.slice(0,i);if(A.length<21||i<0){reste.push([a,r,b]);continue}const k=b[i],p=Math.max(k.l,Math.min(k.h,A[A.length-1].c)),at=APC.atr(A.slice(-21));if(!(at>0)||!(p>0)){reste.push([a,r,b]);continue}met(a,p,r*at);(R.get(a[0])||R.set(a[0],[]).get(a[0])).push(at/p)}
  /* token retiré depuis : sa bougie moyenne habituelle, sinon celle de tous */const md=x=>x.slice().sort((a,b)=>a-b)[x.length>>1],G=md([...R.values()].map(md));if(G>0)for(const [a,r] of reste){const x=R.get(a[0]);met(a,1,r*(x?md(x):G))}return n}
/* une seule fois : ce que valaient les trades ouverts depuis le lancement, refait avec les bougies de 15 min gardées (une mesure toutes les demi-heures) */
export function refait(E,T,H){const P=30,m=u=>Math.round(u/MIN),S=SORT[SORT[E.champ.x].d??E.champ.x],O=[],px=(q,t)=>{const b=(E.A[q]||{}).b||[];let a=0,z=b.length-1,r=0;while(a<=z){const k=(a+z)>>1;if(b[k].t/MIN+15<=t){r=b[k].c;a=k+1}else z=k-1}return r};
  for(const a of H.L){if(!a[12]||!a[9]||!a[8])continue;const p=a[3]*a[8],ri=p-a[3]*a[9];if(!(ri>0))continue;let pris=0;if(a[10]){const x=px(a[0],a[2]);pris=a[6]==='e'||a[6]==='p'?a[7]:a[6]==='c'?a[7]*S.a*S.p/(S.a*S.p+1-S.p):x?a[7]-100*(1-S.p)*Math.max(0,(a[3]*x-p)/ri):a[7]/3}O.push({q:a[0],s:a[3],d:a[1],f:a[2],tm:a[10],p,ri,pris})}
  for(const q in E.A)for(const ev of E.A[q].ev||[]){const z=petit(E,ev);if(ev.es||!z.w||!ouverte(z.w)||!z.sl||!pris(E,ligne(ev,T)))continue;const p=z.s*z.p,ri=p-z.s*z.sl;if(ri>0)O.push({q,s:z.s,d:m(z.t),f:1e12,tm:z.tm?m(z.tm):0,p,ri,pris:z.r})}
  const L=[];for(let t=Math.ceil(E.depart/MIN/P)*P;t<m(T);t+=P){let v=0,n=0;for(const o of O){if(!(o.d<=t&&t<o.f))continue;const x=px(o.q,t);if(!x)continue;const u=(o.s*x-o.p)/o.ri;v+=o.tm&&t>=o.tm?o.pris+100*(1-S.p)*Math.max(S.be?0:-1,u):100*Math.max(-1,u);n++}L.push([t,Math.round(v),n])}return L}
/* ---------- la pause ---------- 29 déc.
   Chaque figure, dans chaque sens : ses vingt derniers trades finis ont perdu ? En pause dès le passage suivant. EYE continue de les suivre sans les compter ; s'ils regagnent, la pause s'arrête. Moins de dix trades : trop tôt pour juger, il trade.
   E.pz : figure|sens → depuis quand, gain moyen pour 100 $, combien de trades. E.pzj : les pauses et les reprises, les plus récentes d'abord */
export const PN=20,PMIN=10;
export function pauses(E,T,H){if(!E.bas){E.pz=null;return null}const G=new Map(),A=E.pz||{},N={},J=E.pzj||(E.pzj=[]);for(const a of H.L){const k=casP(a[4],a[3]);let l=G.get(k);if(!l)G.set(k,l=[]);l.push(a[7])}
  for(const [k,L] of G){const V=L.slice(-PN);let p=A[k]||null;if(V.length>=PMIN){const g=som(V,x=>x)/V.length;if(g<=0){if(!p)J.unshift([T,k,1,r1(g),V.length]);p={t:p?p.t:T,g:r1(g),n:V.length}}else{if(p)J.unshift([T,k,0,r1(g),V.length]);p=null}}if(p)N[k]=p}J.length=Math.min(J.length,60);return E.pz=N}
/* 29 déc. : un trade fini pour EYE compte tout de suite dans ses notes. Avant, il attendait la fin de tous ses essais (stops plus larges…) ; ceux qui manquaient étaient presque tous des pertes, et les moyennes étaient trop belles.
   Un essai encore en cours vaut ce qu'il donnerait s'il se fermait maintenant */
export function finis(E,T){const O=[];for(const q in E.A){const X=E.A[q],px=dernier(X);for(const ev of X.ev||[]){if(ev.es||ev.fe)continue;const c=champE(E,ev),G=ev.L[c.e];if(!G||ouverte(G.w[ixv(G.w,c)[0]]))continue;const o=ligne(ev,ev.a.tf||T);for(const [g,R,W] of [[ev.L[0],o.R,o.W],[ev.L[1],o.R1,o.W1]])if(g)for(let k=0;k<3;k++)for(let x=0;x<SORT.length;x++){const i=ix(k,x);if(W[i]!==undefined&&ouverte(W[i])){const v=vaut(g,W[i],g.r[i],SORT[x],g.st[k],ev.s*px);R[i]=v==null?null:Math.round(v*1000)/1000}}O.push(o)}}return O}
/* 28 déc. : les drapeaux d'avant la correction étaient mal dessinés, et joués dans les deux sens. Ils restent dans l'historique, mais ne servent plus à apprendre */
const juste=(E,o)=>!o.fe&&!(String(o.k).startsWith('drp')&&o.t<(E.drp0||0));
/* une figure dans un graphique, vrai ou faux, et sa netteté : combien de fois ses deux lignes ont tenu */
export function cherche(b){const {L}=figures(b),k=b[b.length-1],fin=k.t+MS;for(const F of L){if(!(APC.H(F,fin)/k.c*100>=.6))continue;const at=APC.atr(b.slice(-21));if(!(at>0)||APC.cassee(F,k,at))continue;const d=decor(b,F,1,k.c,fin,at);return {fam:F.fam,net:(d.nt||0)+(d.nu||0)}}return null}
export function nuit(E,T,dos,dit){const J=lisJournal(dos),tousL=J.filter(o=>!o.g&&!o.es),L=tousL.concat(finis(E,T)).filter(o=>juste(E,o)).sort((a,b)=>a.t-b.t),G=J.filter(o=>o.g&&juste(E,o));try{const H=histo(E,T,dos,tousL);/* les figures qui perdent en ce moment */pauses(E,T,H)}catch(e){if(dit)dit('historique : '+e.message)}if(!E.app)E.app={nuits:0,idees:depart(E.depart),carnet:[],passe:[],vu:{},pertes:null,guide:null};const P=E.app,pa=paris(T);for(const v of [6,7,...(E.tpf<=T&&E.tpf?[2,9,10,11,12,13,14,15,16,17]:[])]){if(!P['a'+v]&&!P.idees.some(i=>i.c==='x'&&i.v===v)&&!P.vu['x'+v]&&E.champ.x!==v)P.idees.push(idee(T,{c:'x',v}));P['a'+v]=1}/* sorties ajoutées après le lancement : jugées à partir de leur mise en service */
  if(!P.drp&&E.drp0>E.depart){P.drp=1;P.carnet.unshift({t:T,n:P.nuits,k:'ok',nom:'Corrigé : seulement de vrais drapeaux, joués dans leur sens.',x:'les anciens ne comptent plus dans ses notes'})}
  if(!P.tpf&&E.tpf>E.depart){P.tpf=1;P.carnet.unshift({t:E.tpf,n:P.nuits,k:'ok',nom:'Changé : le TP partiel et le TP final sont posés à l’entrée, comme de vrais ordres.',x:'l’ancienne sortie continue à côté, pour comparer'})}
  /* 29 déc. : les règles de base sont en place, plus à l'essai. Ce qu'elles remplacent reste mesuré à côté : si l'ancienne façon fait nettement mieux, EYE y revient */
  if(E.bas&&!P.bas){P.bas=1;const cl=i=>cleI(i)+(i.ot?'x':'');P.idees=P.idees.filter(i=>!deja(E.champ,i));for(const i of [{r:['mq','>=',0],ot:1},{c:'x',v:8},{c:'x',v:15}])if(!P.idees.some(z=>cl(z)===cl(i)))P.idees.push(idee(T,i));P.carnet.unshift({t:E.bas,n:P.nuits,k:'ok',nom:'Règle de base : jamais contre le marché, et rien pendant qu’il tourne.',x:'en place, plus à l’essai'},{t:E.bas,n:P.nuits,k:'ok',nom:'Règle de base : break-even dès que le gain égale le risque.',x:'en place, plus à l’essai'},{t:E.bas,n:P.nuits,k:'ok',nom:'Règle de base : le marché tourne, la moitié du gain est gardée.',x:'le stop remonte tout seul'},{t:E.bas,n:P.nuits,k:'ok',nom:'Règle de base : une figure qui perd sur ses 20 derniers trades est mise en pause.',x:'EYE la suit sans la compter, et la reprend quand elle regagne'})}
  /* 29 déc. : rien autour de l'ouverture US. Les trades refusés sont suivis quand même ; d'autres horaires sont essayés à côté, et le meilleur prend la place */
  if(E.oj&&!P.oj){P.oj=1;P.idees=P.idees.filter(i=>!(i.r&&i.r[0]==='us')&&i.c!=='o');for(const v of [0,2,3,4,5,7])if(v!==(E.champ.o||0))P.idees.push(idee(T,{c:'o',v}));P.carnet.unshift({t:E.oj,n:P.nuits,k:'ok',nom:'Règle de base : aucun nouveau trade de 15 h 15 à 16 h, autour de l’ouverture US.',x:'d’autres horaires sont essayés à côté'})}
  /* 29 déc. : pas de trade en bout de triangle. Même façon : les refusés sont suivis, d'autres limites sont essayées à côté */
  if(E.pj&&!P.pj){P.pj=1;P.idees=P.idees.filter(i=>i.c!=='p');for(const v of [0,2,3,4])if(v!==(E.champ.p||0))P.idees.push(idee(T,{c:'p',v}));P.carnet.unshift({t:E.pj,n:P.nuits,k:'ok',nom:'Règle de base : aucun nouveau trade après les deux tiers d’un triangle.',x:'d’autres limites sont essayées à côté'})}
  /* les vieux essais de sorties non posées laissent leur place ; l'ancienne (2) reste, pour comparer */if(E.tpf&&!P.tpo){P.tpo=1;P.idees=P.idees.filter(i=>!(i.c==='x'&&i.v!==2&&!SORT[i.v].f))}
  /* la note des prochains trades, refaite avec les trades finis entre-temps */try{apprendNote(E,T,L)}catch(e){if(dit)dit('note : '+e.message)}
  /* 29 déc. : ses chances annoncées et ce qui est arrivé, le mérite de chaque calque, et ce que l'agenda lui a évité */if(E.me)try{const M=E.me,r=o=>res(E.champ,o);M.ch=apprendChance(L.filter(o=>o.n>0),r)||M.ch;M.pr=parole(L,r);M.sh=merite(L,r,CAL)||M.sh;const F=J.filter(o=>o.fe&&r(o)!=null);M.fe=F.length?[F.length,r1(100*som(F,r)),F.filter(o=>r(o)>0).length]:null}catch(e){if(dit)dit('idées : '+e.message)}
  /* une fois par jour, au premier passage après 6 h (Paris) */
  if(pa.h>=6&&E.nuit!==pa.j&&T-E.depart>=2*36e5){E.nuit=pa.j;/* le faussaire passe avant la relecture */if(E.me)try{const S=faussaire(E,T,cherche);if(S&&dit)dit(`faussaire : ${S.n} graphiques`)}catch(e){if(dit)dit('faussaire : '+e.message)}const a=apprend(E,T,L);P.guide=guide(E,T,L,a);if(dit)dit(`nuit ${P.nuits} : ${P.idees.length} idées à l’essai, ${a?'une règle change':'rien ne change'}`)}
  /* à l'écran : chaque version face à EYE sur les mêmes heures, ramenée à la moyenne d'EYE (sinon, deux périodes différentes seraient comparées) */
  const rec=L.filter(o=>o.t>=T-FEN),F0=rec.filter(o=>prend(E.champ,o)).map(o=>res(E.champ,o)).filter(x=>x!=null),g0=F0.length?som(F0,x=>x)/F0.length:null;
  const V=[{nom:'EYE en ce moment',pl:1,n:F0.length,g:g0==null?null:r1(100*g0)}].concat(P.idees.filter(i=>!deja(E.champ,i)).map(i=>{const d=duel(avec(E.champ,i),E.champ,rec.filter(o=>o.t>=i.ne));return {nom:nomI(i),n:d.n,g:d.d==null||g0==null?null:r1(100*(g0+d.d)),d:d.d==null?null:r1(100*d.d),z:r1(d.z||0),j:r1((T-i.ne)/JO),ne:i.ne,src:i.src||''}}));
  return E.N={t:T,...(E.bas?{pz:Object.entries(E.pz||{}).map(([k,v])=>{const [f,s]=k.split('|');return {k:f,s:+s,nom:nomF(f),...v}}).sort((a,b)=>a.g-b.g),pzj:(E.pzj||[]).slice(0,30)}:{}),nuits:P.nuits,nm:nomChamp(E.champ),notes:notes(E,T,L,G),V,carnet:P.carnet.slice(0,14),pertes:P.pertes,guide:P.guide,seuil:NTR,pr:suivante(E,T)}}
const nomChamp=c=>[nomFac('e',c.e),nomFac('s',c.s),nomFac('x',c.x),...(c.o?[nomFac('o',c.o)]:[]),...(c.p?[nomFac('p',c.p)]:[])].concat(c.f.map(r=>regle(r).nom));
const suivante=(E,T)=>{for(let t=T;t<T+2*JO;t+=MS){const p=paris(t);if(p.h>=6&&E.nuit!==p.j&&t-E.depart>=2*36e5)return Math.ceil(t/MS)*MS}return 0};
