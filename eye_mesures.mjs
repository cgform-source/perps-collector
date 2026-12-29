// EYE : l'agenda, et les idées mesurées en direct (29 déc.).
// Une idée est un pari sur le marché. EYE compte ce qui se passe vraiment, et à côté ce que donne le hasard. Tant que l'écart n'est pas net, l'idée ne sert à rien d'autre qu'à être mesurée.
// Rien ici ne change un trade, sauf l'agenda : EYE n'entre pas juste avant la Fed, l'inflation US ou les résultats d'une entreprise.
import fs from 'node:fs';
const VUE=960,MIN=6e4,Q15=9e5,H1=36e5,JO=864e5,H6=6*H1,r1=x=>Math.round(x*10)/10,xyz=q=>q.includes(':')?1:0,mn=t=>Math.round(t/MIN);

/* ---------- l'agenda ---------- fichiers du collecteur, déjà publics. Minutes sans aucune entrée, [avant, après] l'heure annoncée */
export const PAUSE={fed:[30,45],cpi:[30,15],min:[15,15],parle:[15,45],av:[150,30],ap:[45,60]};
const lisJ=f=>{try{return JSON.parse(fs.readFileSync(f,'utf8'))}catch(e){return null}};
/* {G : la Fed et l'inflation, pour tous les marchés : [heure, sorte], R : les résultats, par action : [heure, avant ou après la séance]}. Fichier absent : l'agenda d'avant reste */
export function agenda(T,A,lis=lisJ){const f=lis('data/feed.json'),r=lis('data/radar_state.json'),z=t=>t>T-JO&&t<T+21*JO;let G=[],R={};
  if(f&&Array.isArray(f.fed)){for(const e of f.fed){const t=Date.parse(e.when),x=String(e.title||'');if(!z(t))continue;const k=e.type==='CPI'?'cpi':e.type==='SPEECH'?'parle':e.type==='FOMC'?(/minutes|compte rendu/i.test(x)?'min':/discours|speech/i.test(x)?'parle':'fed'):null;if(k)G.push([t,k])}G.sort((a,b)=>a[0]-b[0])}else G=(A&&A.G||[]).filter(x=>z(x[0]));
  const b=r&&r.cache&&r.cache.earn&&r.cache.earn.by;if(b){for(const s in b){const e=b[s],w=/avant/.test(e.when)?'av':/apr/.test(e.when)?'ap':null;if(w&&z(e.t))R['xyz:'+s]=[e.t,w]}}else for(const q in A&&A.R||{})if(z(A.R[q][0]))R[q]=A.R[q];
  return {G,R}}
/* à cette minute, EYE attend-il quelque chose ? [sorte, fin de l'attente] */
export function gene(A,q,t){if(!A)return null;const dans=(h,k)=>{const [a,b]=PAUSE[k];return t>=h-a*MIN&&t<h+b*MIN?[k,h+b*MIN]:null};for(const [h,k] of A.G||[]){const x=dans(h,k);if(x)return x}const r=A.R&&A.R[q];return r?dans(r[0],r[1]):null}

/* ---------- compter : combien de fois sur cent, et la marge ---------- les cas d'un même quart de journée se ressemblent, ils comptent ensemble. L : [minute, valeur] */
export function part(L){const n=L.length;if(!n)return {n:0,g:null,m:null,J:0};const g=L.reduce((a,x)=>a+x[1],0)/n,B=new Map();for(const [t,x] of L){const b=Math.floor((t*MIN+H1)/H6);B.set(b,(B.get(b)||0)+x-g)}let v=0;for(const u of B.values())v+=u*u;const J=B.size;return {n,g,m:J>2?1.96*Math.sqrt(v*J/(J-1))/n:null,J}}
/* l'idée est-elle prouvée ? 1 oui, -1 c'est le contraire, 0 pas encore. Il faut soixante cas, trois jours, dix quarts de journée, et un écart net */
export function verdict(p,h,L){if(p.n<60||p.J<10||p.m==null||!(L[L.length-1][0]-L[0][0]>=3*1440))return 0;const z=(p.g-h)/(p.m/1.96||1e9);return z>=2.6?1:z<=-2.6?-1:0}

export const neufM=()=>({v:1,T:0,cas:[],vo:[],pt:[],pa:[],gb:[],ga:[],mk:[]});
const garde=(L,n)=>L.length>n?L.slice(-n):L;

/* ---------- 36. Par où sortent les autres ? ---------- une figure casse : les figures du même genre qui ont cassé juste avant étaient-elles sorties du même côté ? */
const VOIS=90,VMIN=6,VNET=.65;
/* voisins déjà sortis avant la minute t : [vers le haut, vers le bas] */
export function voisins(M,q,x,t){let u=0,d=0;for(let i=M.cas.length-1;i>=0;i--){const c=M.cas[i];if(c[0]>=t)continue;if(t-c[0]>VOIS)break;if(c[2]===x&&c[3]!==q)c[1]>0?u++:d++}return [u,d]}
const partV=([u,d])=>u+d>=VMIN?Math.round(100*u/(u+d)):null;

/* ---------- 37. La pointe est une date ---------- les deux lignes se croisent à une heure connue d'avance : le prix y fait-il un virage plus souvent qu'ailleurs ? */
export function pointe(E,q,X,fin){const F=X.F,x=F&&F.tx;if(!F||!['tri','bis','sym'].includes(F.fam)||!(x>=fin+8*Q15&&x<=fin+96*Q15))return;const L=X.pt=(X.pt||[]).filter(t=>fin-t<96*Q15);if(L.some(t=>Math.abs(t-x)<=6*Q15))return;L.push(x);E.me.pa.push([Math.round(x/MIN),q])}
/* un virage : à deux bougies près, le plus haut (ou le plus bas) des huit bougies d'avant et des huit d'après, avec un vrai mouvement de chaque côté */
export function virage(A,t){const j0=(t-A[0].t)/Q15|0;if(j0<34||j0+11>A.length||A[j0].t>t||A[j0].t+Q15<=t)return null;let s=0;for(let i=j0-20;i<j0;i++)s+=Math.max(A[i].h-A[i].l,Math.abs(A[i].h-A[i-1].c),Math.abs(A[i].l-A[i-1].c));const at=s/20;if(!(at>0))return null;
  for(let j=j0-2;j<=j0+2;j++)for(const h of [1,-1]){const v=k=>h>0?k.h:-k.l,w=k=>h>0?k.l:-k.h;let ok=true,a=Infinity,b=Infinity;for(let g=1;g<=8&&ok;g++){if(v(A[j-g])>v(A[j])||v(A[j+g])>v(A[j]))ok=false;a=Math.min(a,w(A[j-g]));b=Math.min(b,w(A[j+g]))}if(ok&&v(A[j])-a>=1.5*at&&v(A[j])-b>=1.5*at)return 1}return 0}

/* ---------- 46. Avec ou sans news ? ---------- une grande bougie part. Deux bornes à égale distance : elle continue, ou elle revient. Seulement les marchés dont le dashboard suit les news */
export function grande(E,q,X,k,fin){const S=E.suivis;if(!S||!S.has(q))return;const A=X.b,e=A.length-1;if(e<60||!(k.v>0))return;let s=0;for(let i=e-20;i<e;i++)s+=Math.max(A[i].h-A[i].l,Math.abs(A[i].h-A[i-1].c),Math.abs(A[i].l-A[i-1].c));const at=s/20,c=k.c-k.o;if(!(Math.abs(c)>=2.5*at))return;const v=A.slice(e-40,e).map(z=>z.v).sort((a,b)=>a-b)[20];if(!(k.v>=2*v))return;if((X.gb||[]).some(g=>fin-g.t<4*Q15))return;(X.gb=X.gb||[]).push({t:fin,d:Math.sign(c),p:k.c,q:.5*Math.abs(c),f:fin+16*Q15});E.me.gx=(E.me.gx||[]).filter(g=>fin/MIN-g[0]<240);E.me.gx.push([mn(fin),q,Math.sign(c)])}
export function avanceG(E,q,X,m){if(!X.gb.length)return;X.gb=X.gb.filter(g=>{if(m.t<g.t)return true;const h=g.d>0?m.h>=g.p+g.q:m.l<=g.p-g.q,b=g.d>0?m.l<=g.p-g.q:m.h>=g.p+g.q;if(!h&&!b)return m.t<g.f;if(h!==b)E.me.ga.push([mn(g.t),q,g.d,h?1:0]);return false})}
/* les news connues, par marché : heures de publication. S : les marchés dont les news sont suivies */
export function presse(T,lis=lisJ){const f=lis('data/feed.json');if(!f||!f.proj||!f.proj.by)return null;const S=new Set(Object.keys(f.proj.by)),N=new Map(),bas=new Map([...S].map(q=>[q.replace(/^.*:/,''),q])),met=(q,t)=>{q=S.has(q)?q:bas.get(q);const x=typeof t==='number'?t:Date.parse(t);if(!q||!(x>T-3*JO))return;(N.get(q)||N.set(q,[]).get(q)).push(x)};
  for(const r of f.react&&f.react.rows||[])met(r.c,r.t);for(const [o,g] of [[f.gnews&&f.gnews.by,'t'],[f.sec&&f.sec.by,'t'],[f.x&&f.x.tickers,'t']])for(const s in o||{})for(const r of o[s]||[])met(s,r[g]);return {S,N}}
/* une news de moins d'une heure avant la bougie, ou pendant ; ou la Fed et l'inflation, pour tous */
const avecN=(P,A,q,fin)=>{const de=fin-Q15-H1,a=fin+5*MIN;return (P.N.get(q)||[]).some(t=>t>=de&&t<=a)||(A&&A.G||[]).some(g=>g[0]>=de&&g[0]<=a)?1:0};

/* ---------- 22. le simple achat de tout le marché ---------- la même somme sur chaque marché suivi, sans rien faire d'autre. [minute, valeur de 1 $] ; un marché qui arrive ou s'en va ne change rien à la valeur déjà acquise */
export function marcheTout(E,T){const M=E.me,P=30*MIN;let L=M.mk;const px=new Map();for(const q in E.A){const b=E.A[q].b;if(b&&b.length>30&&!E.A[q].dort)px.set(q,b)}const val=(b,t)=>{let a=0,z=b.length-1,r=0;while(a<=z){const k=(a+z)>>1;if(b[k].t+Q15<=t){r=k+1;a=k+1}else z=k-1}return r&&t-b[r-1].t<=4*Q15?b[r-1].c:0};
  if(!L.length)L=[[mn(Math.ceil(E.depart/P)*P),1]];let [t0,v]=L[L.length-1];for(let t=t0*MIN+P;t<=T;t+=P){let s=0,n=0;for(const b of px.values()){const x=val(b,t-P),y=val(b,t);if(x>0&&y>0){s+=Math.max(-.5,Math.min(.5,y/x-1));n++}}if(n>=20)v*=1+s/n;L.push([mn(t),+v.toPrecision(7)])}M.mk=garde(L,1400)}

/* ---------- 15. À qui le mérite ? ---------- (Shapley, 1953) chaque calque dit oui, non, ou rien. On les fait entrer un par un, dans un ordre au hasard, cent fois : un trade est pris quand les oui l'emportent.
   Le mérite d'un calque : ce que son arrivée change en moyenne. La somme des mérites est exactement ce que rapportent les trades choisis par tous. En $ pour 100 trades de 100 $ risqués */
export function merite(L,res,CAL,tours=100){const n=CAL.length,O=[];for(const o of L){const r=res(o);if(r==null||!o.V)continue;const v=new Int8Array(n);let k=0;for(let i=0;i<n;i++){const x=o.V[i],a=x==='+'?o.s:x==='-'?-o.s:0;v[i]=a;if(a)k++}if(k)O.push({v,r:100*Math.max(-1.5,Math.min(5,r)),b:Math.floor((o.t+H1)/H6)})}const N=O.length;if(N<120)return null;
  const bl=[...new Set(O.map(o=>o.b))],ib=new Map(bl.map((b,i)=>[b,i])),J=bl.length,S=Array.from({length:n},()=>new Float64Array(J)),C=new Int32Array(n);for(const o of O)for(let i=0;i<n;i++)if(o.v[i])C[i]++;let g=1234567;const al=m=>{g=(g*48271)%2147483647;return g%m},ordre=[...Array(n).keys()];
  for(let k=0;k<tours;k++){for(let i=n-1;i>0;i--){const j=al(i+1);[ordre[i],ordre[j]]=[ordre[j],ordre[i]]}/* et le même ordre à l'envers : deux fois moins de hasard */for(const R of [ordre,ordre.slice().reverse()])for(const o of O){let s=0;const b=ib.get(o.b);for(const i of R){const a=o.v[i];if(!a)continue;const av=s>0;s+=a;if(s>0!==av)S[i][b]+=av?-o.r:o.r}}}
  const f=1/(2*tours)*100/N;let tot=0,pris=0;for(const o of O){let s=0;for(let i=0;i<n;i++)s+=o.v[i];if(s>0){tot+=o.r;pris++}}
  return {n:N,pris,tot:r1(100*tot/N),L:CAL.map((c,i)=>{let s=0;for(const x of S[i])s+=x;const mo=s/J;let v=0;for(const x of S[i])v+=(x-mo)**2;return [c,r1(s*f),J>2?r1(1.96*Math.sqrt(v*J/(J-1))*f):null,C[i]]}).sort((a,b)=>b[1]-a[1])}}

/* ---------- 5. Quand il dit 70 ---------- la chance de gagner, annoncée à l'entrée et jamais changée. Elle vient des trades déjà finis qui avaient la même note, ramenée vers la moyenne quand il y en a peu ; une meilleure note ne peut pas donner une chance plus basse */
export function apprendChance(L,res){const N=Array(10).fill(0),W=Array(10).fill(0);let n=0,w=0;for(const o of L){if(o.no==null)continue;const r=res(o);if(r==null)continue;const i=Math.min(9,Math.floor(o.no/10));N[i]++;n++;if(r>0){W[i]++;w++}}if(n<120)return null;const p=w/n,K=30,B=N.map((k,i)=>[(W[i]+K*p)/(k+K),k+K,1]),O=[];for(const b of B){O.push(b.slice());while(O.length>1&&O[O.length-2][0]>O[O.length-1][0]){const z=O.pop(),y=O[O.length-1];y[0]=(y[0]*y[1]+z[0]*z[1])/(y[1]+z[1]);y[1]+=z[1];y[2]+=z[2]}}return {n,p:r1(100*p),c:O.flatMap(o=>Array(o[2]).fill(r1(100*o[0])))}}
export function chance(C,no){if(!C||no==null)return null;const x=Math.max(0,Math.min(9,no/10-.5)),i=Math.min(8,Math.floor(x));return Math.round(C.c[i]+(C.c[i+1]-C.c[i])*(x-i))}
/* la vérification : ce qu'il annonçait, et ce qui est arrivé. Tranches de chances, seulement les trades annoncés à leur entrée */
export function parole(L,res){const T=[[0,30],[30,40],[40,50],[50,60],[60,70],[70,101]],O=L.filter(o=>o.ch!=null&&res(o)!=null);if(!O.length)return null;const B=T.map(([a,z])=>{const F=O.filter(o=>o.ch>=a&&o.ch<z),n=F.length;return n?[a,Math.round(F.reduce((s,o)=>s+o.ch,0)/n),Math.round(100*F.filter(o=>res(o)>0).length/n),n]:[a,null,null,0]});const d=O.reduce((s,o)=>s+(res(o)>0?100:0)-o.ch,0)/O.length;return {n:O.length,B,d:r1(d)}}

/* ---------- 1. Le faussaire ---------- chaque nuit, de faux graphiques : les vraies bougies d'un marché, mais montée ou baisse tirée à pile ou face. EYE cherche ses figures dedans, exactement comme dans les vrais.
   Une figure que le hasard fabrique souvent ne prouve rien. Sa netteté : combien de fois les deux lignes ont tenu */
const NET=14;
export function melange(b,al){/* chaque bougie garde sa taille, sa place et son volume ; seul son sens est tiré à pile ou face. Les moments calmes et agités restent les mêmes, il ne reste aucune intention dans le dessin */const O=[{...b[0]}];let p=b[0].c;for(let i=1;i<b.length;i++){const q=b[i-1].c,k=b[i],f=al(2)?x=>x/q:x=>q/x,o=p*f(k.o),c=p*f(k.c),x=p*f(k.h),y=p*f(k.l);O.push({t:k.t,o,h:Math.max(x,y),l:Math.min(x,y),c,v:k.v});p=c}return O}
export function faussaire(E,T,cherche,combien=200,limite=45e3){const Q=Object.keys(E.A).filter(q=>{const X=E.A[q];return X.b.length>=400&&!X.dort&&!(X.pl>30)});if(Q.length<20)return null;let g=(mn(T)*48271)%2147483647||7;const al=m=>{g=(g*48271)%2147483647;return g%m},t0=Date.now(),D={};let n=0,r=0,f=0;
  const lis=(b,i)=>{const F=cherche(b);if(!F)return 0;const z=D[F.fam]=D[F.fam]||[Array(NET+1).fill(0),Array(NET+1).fill(0)];z[i][Math.min(NET,F.net)]++;return 1};
  for(let k=0;k<combien&&Date.now()-t0<limite;k++){const b=E.A[Q[al(Q.length)]].b,W=Math.min(VUE,Math.floor(b.length*.95)),i=al(b.length-W+1),w=b.slice(i,i+W);r+=lis(w,0);f+=lis(melange(w,al),1);n++}
  /* les nuits s'ajoutent, les anciennes comptent de moins en moins */const A=E.me.fa&&E.me.fa.v===2?E.me.fa:null,K=.8,S={v:2,t:T,k:(A?A.k:0)+1,n:n+(A?K*A.n:0),r:r+(A?K*A.r:0),f:f+(A?K*A.f:0),D:{}};for(const x of new Set([...Object.keys(D),...Object.keys(A&&A.D||{})]))S.D[x]=[0,1].map(i=>Array.from({length:NET+1},(_,j)=>r1((D[x]?D[x][i][j]:0)+(A&&A.D[x]?K*A.D[x][i][j]:0))));S.n=r1(S.n);S.r=r1(S.r);S.f=r1(S.f);return E.me.fa=S}
/* sur cent graphiques au hasard, combien montrent une figure de cette sorte au moins aussi nette ? */
export function partF(A,fam,net){const z=A&&A.D[fam];if(!z||!(A.n>=100))return null;let s=0;for(let j=Math.min(NET,net);j<=NET;j++)s+=z[1][j];return r1(100*s/A.n)}

/* ---------- fin d'un passage : ce qui demande de connaître tous les marchés en même temps ---------- J : les trades finis dans ce passage */
export function finMesures(E,T,J,P){const M=E.me,de=M.T;M.cas.sort((a,b)=>a[0]-b[0]);
  for(const [t,d,x,q] of M.cas){if(t<=de)continue;const v=voisins(M,q,x,t),n=v[0]+v[1],k=Math.max(...v)/n;if(n>=VMIN&&k>=VNET)M.vo.push([t,(v[0]>v[1]?1:-1)===d?1:0,x,d])}
  /* chaque nouveau trade note ce que disaient ses voisins, et la dernière grande bougie de son marché (1 : EYE va où l'idée le dit, -1 : contre) */
  const gn=(q,t,s)=>{if(!P||!M.gx)return null;const g=M.gx.filter(z=>z[1]===q&&z[0]<=t&&t-z[0]<=120).pop();return g?(avecN(P,E.ag,q,g[0]*MIN)?1:-1)*g[2]*s:null},met=(o,q,t,s)=>{if(o.vo===undefined)o.vo=partV(voisins(M,q,xyz(q),mn(t)));if(o.gn===undefined)o.gn=gn(q,mn(t),s)};
  for(const q in E.A)for(const ev of E.A[q].ev||[])if(mn(ev.t)>de)met(ev,q,ev.t,ev.s);for(const o of J)if(!o.g&&mn(o.t)>de)met(o,o.q,o.t,o.s);
  /* les pointes passées depuis onze bougies ; à la même heure, six autres marchés du même genre, sans pointe : le hasard */
  const pr=new Map();for(const [x,q] of M.pa)(pr.get(q)||pr.set(q,[]).get(q)).push(x);const Q=Object.keys(E.A);M.pa=M.pa.filter(([x,q])=>{const X=E.A[q];if(!X)return false;const A=X.b,fin=A.length?A[A.length-1].t+Q15:0;if(fin<x*MIN+11*Q15)return T-x*MIN<JO;const r=virage(A,x*MIN);if(r==null)return false;let n=0,k=0,g=(x*48271)%2147483647||7;for(let i=0;i<40&&n<6;i++){g=(g*48271)%2147483647;const o=Q[g%Q.length];if(o===q||xyz(o)!==xyz(q)||(pr.get(o)||[]).some(y=>Math.abs(y-x)<=150))continue;const w=E.A[o].b.length>60?virage(E.A[o].b,x*MIN):null;if(w==null)continue;n++;k+=w}if(n>=3)M.pt.push([x,r,+(k/n).toFixed(3),xyz(q)]);return false});
  /* les grandes bougies jugées : une demi-heure d'attente, pour que la news ait le temps d'arriver */
  if(P)M.ga=M.ga.filter(([t,q,d,ok])=>{if(T/MIN-t<30)return true;M.gb.push([t,avecN(P,E.ag,q,t*MIN),ok,xyz(q),d]);return false});M.ga=garde(M.ga,200);
  /* La tresse et OPT lisent les grandes bougies des deux dernières heures, avec ou sans news derrière */if(P)for(const g of M.gx||[])g[3]=avecN(P,E.ag,g[1],g[0]*MIN);
  marcheTout(E,T);M.cas=M.cas.filter(c=>T/MIN-c[0]<=VOIS+60);M.vo=garde(M.vo,4000);M.pt=garde(M.pt,2500);M.gb=garde(M.gb,2500);M.T=mn(T)}

/* ---------- ce que lit la page ---------- */
export function ecranM(E,T){const M=E.me;if(!M)return null;const pc=x=>x==null?null:r1(100*x),A=E.ag||{G:[],R:{}},o={ag:{G:A.G.filter(g=>g[0]>T-2*H1&&g[0]<T+7*JO),R:Object.entries(A.R).filter(([,z])=>z[0]>T-2*H1&&z[0]<T+7*JO).map(([q,z])=>[q,...z]).sort((a,b)=>a[1]-b[1]).slice(0,40),P:PAUSE}};
  {const p=part(M.vo.map(v=>[v[0],v[1]])),n=M.vo.length;let hz=.5;if(n){/* deux pièces truquées : si les figures sortent souvent en haut, deux voisines sont souvent d'accord par hasard */const u=M.vo.reduce((a,v)=>a+(v[3]>0?1:0),0)/n,w=M.vo.reduce((a,v)=>a+((v[1]?v[3]:-v[3])>0?1:0),0)/n;hz=u*w+(1-u)*(1-w)}o.vo={n,g:pc(p.g),m:pc(p.m),h:pc(hz),v:n?verdict(p,hz,M.vo):0,w:[0,1].map(x=>voisins(M,'',x,mn(T)+1))}}
  {const L=M.pt,p=part(L.map(v=>[v[0],v[1]-v[2]])),g=L.length?L.reduce((a,v)=>a+v[1],0)/L.length:null,h=L.length?L.reduce((a,v)=>a+v[2],0)/L.length:null;o.pt={n:L.length,g:pc(g),h:pc(h),m:pc(p.m),v:L.length?verdict(p,0,L):0,a:M.pa.length}}
  {const f=(x,w)=>{const L=M.gb.filter(v=>v[1]===x).map(v=>[v[0],w?v[2]:1-v[2]]),p=part(L);return {n:p.n,g:pc(p.g),m:pc(p.m),v:p.n?verdict(p,.5,L):0}};o.gb={a:f(1,1),s:f(0,0),x:(M.gx||[]).filter(g=>T/MIN-g[0]<=120).map(g=>[g[0],g[1],g[2],g[3]||0])}}
  if(M.fa){const {t,k,n,r,f,D}=M.fa;o.fa={t,k,n,r:r1(100*r/n),f:r1(100*f/n),D:Object.fromEntries(Object.entries(D).map(([x,z])=>[x,z.map(l=>{let s=0;return l.slice().reverse().map(v=>r1(100*(s+=v)/n)).reverse()})]))}}
  if(M.ch)o.ch={n:M.ch.n,p:M.ch.p,c:M.ch.c,...(M.pr?{pr:M.pr}:{})};if(M.sh)o.sh=M.sh;if(M.fe)o.fe=M.fe;return o}
