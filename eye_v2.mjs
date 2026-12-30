// EYE V2 : un deuxième moteur, à côté du premier. Mêmes bougies, mêmes figures que le premier (et que l'écran), mêmes sorties ; d'autres règles d'entrée, un autre stop.
// Il se place comme un trader : un ordre limite posé d'avance sur la ligne, cinq places, trois trades au plus du même côté. Tout est fictif, écrit et compté à part : il ne change rien au premier moteur, et s'il tombe en panne, le premier continue.
// Tous les actifs avancent ensemble, minute par minute : une place est prise ou libérée à la bonne heure, jamais en voyant la suite.
import fs from 'node:fs'; import path from 'node:path';
import * as M from './eye.mjs'; import {APC} from './eye_calc.mjs'; import {gene,sensNews} from './eye_mesures.mjs'; import {suivis,choix} from './eye_suivi.mjs';
const {MIN,Q15,SORT,ixv,champE,ouverte,prepare,minute,suivi,sommet,petit,ligne,marcheA,famille,dansO,decor,joue,valeur,paris}=M,MS=Q15,JO=864e5,HJ=14*JO,HMAX=6500,haut=APC.haut,bas=APC.bas,sig=(x,n=7)=>+(+x).toPrecision(n),m_=u=>Math.round(u/MIN);
/* st, at : le stop, derrière la dernière mèche, jamais à moins de st % du prix ni de « at » bougie moyenne · n0, n1 : la ligne a déjà tenu de n0 à n1 fois · pt : fin du chemin vers la pointe, en % · vi : le prix a couru vers la ligne, en bougies moyennes sur 4 h
   pl places, mi dollars par position (400 $, cinq places), cs trades au plus du même côté · np, nm, g : les np derniers contacts d'une figure dans ce marché, jugés à partir de nm ; plus de g : mise entière, moins de −g : pause, entre les deux : demi-mise · ex : traversée, pas frôlée */
export const R2={st:.5,at:1,n0:2,n1:5,pt:85,vi:-1.5,pl:5,mi:400,cs:3,np:20,nm:10,g:.1,ex:1e-4};
/* o pause de l'ouverture US · a Fed, inflation ou résultats bientôt · i news contre le trade · p trop près de la pointe · n ligne touchée trop souvent · d pas assez · v le prix fonce sur la ligne · z figure en pause dans ce marché · cs déjà trois du même côté · pl plus de place · f ligne frôlée, ordre pas rempli */
export const NEUF=T=>({v:1,de:T,A:{},L:[],G:{},N:[],R:[],lat:[],nb:0,p1:{O:{},L:[],lat:[],vu:{}}});
export const genre=k=>/^(tri_|sym$)/.test(k)?'tri':/^bis/.test(k)?'bis':/^drp/.test(k)?'drp':/^can/.test(k)?'can':'ran',pointu=k=>/^(tri_|sym$|bis_)/.test(k);
/* la mise d'une figure dans un marché : 1 entière, .5 demi, 0 pause */
export const mise=(V,c)=>{const L=(V.G[c]||[]).slice(-R2.np);if(L.length<R2.nm)return {x:1,n:L.length,g:null};const g=L.reduce((a,b)=>a+b,0)/L.length;return {x:g>R2.g?1:g<-R2.g?0:.5,n:L.length,g:Math.round(g*100)/100}};
const cas=(E,q,k,t)=>genre(k)+'|'+((marcheA(E,t,famille(q))||{}).s||0);
/* ce que les règles disent d'une ligne : raison de refus, ou rien. A : bougies fermées à cet instant */
export function regle(E,q,A,F,s,p,t){const at=APC.atr(A.slice(-21));if(!(at>0)||A.length<120)return {r:'?'};const d=decor(A,F,s,p,t,at),av=pointu(F.key)?Math.round(100*APC.avance(F,t)):null,o={nt:d.nt,m4:d.m4,av,at};
  o.r=dansO(1,t)?'o':E.ag&&gene(E.ag,q,t)?'a':E.nws&&s*sensNews(E.nws,q,t)<0?'i':av!=null&&av>R2.pt?'p':d.nt>R2.n1?'n':d.nt<R2.n0?'d':d.m4!=null&&d.m4<R2.vi?'v':'';return o}
const pris=ev=>ev.pr===1,vit=ev=>!ev.hi,/* un trade, pour l'écran : comme ceux du premier moteur, avec sa mise */habille=(ev,o)=>({...o,...(ev.pc!=null?/^bis/.test(ev.F.key)?{ab:ev.pc}:{av:ev.pc}:{}),mi:ev.mi,pr:ev.pr,...(ev.rf?{rf:ev.rf}:{}),...(ev.vp?{vp:ev.vp}:{})});
/* combien de places prises à cet instant ? (un trade fini plus tard que t occupait encore sa place) */
function places(V,t){let n=0,h=0,b=0;const f=(s)=>{n++;s>0?h++:b++};for(const q in V.A)for(const ev of V.A[q].ev)if(pris(ev)&&(!ev.hi||ev.a.tf>t))f(ev.s);return {n,h,b}}
export function v2({E,L,T,dos,dit=()=>{},fil={}}){const V=E.V2&&E.V2.v===1?E.V2:(E.V2=NEUF(T)),Ev={...E,champ:{id:'v2',e:0,s:1,x:E.champ.x,f:[]},rec:[]},frais=[];
  const Z={},temps=[];
  for(const {q,X,M:Mi} of L){const z=V.A[q]||(V.A[q]={F:null,F4:null,nc:0,n4:0,pas:0,cur:null,lm:0,ev:[]});Z[q]={z,X,fi:(fil[q]||[]).slice()};
    /* des minutes manquent (un passage sans la V2) : les trades ouverts traversent le trou avec les bougies de 15 min, sans aucune entrée */const de=Mi.length?Mi[0].t:T;if(z.lm&&de>z.lm+MIN&&z.ev.length)for(const k of X.b)if(k.t>z.lm&&k.t+MS<=de)temps.push([k.t+MS-MIN,q,{t:k.t+MS-MIN,o:k.o,h:k.h,l:k.l,c:k.c},1]);
    for(const m of Mi)if(m.t>z.lm)temps.push([m.t,q,m,0])}
  temps.sort((a,b)=>a[0]-b[0]||(a[1]<b[1]?-1:a[1]>b[1]?1:0));
  const fermees=(X,t)=>{const b=X.b;let a=0,y=b.length-1,r=-1;while(a<=y){const k=(a+y)>>1;if(b[k].t+MS<=t){r=k;a=k+1}else y=k-1}return b.slice(0,r+1)};
  const refus=(q,s,k,t,r,o)=>{const d=V.N[V.N.length-1],c=[m_(t),q,s,k,r,o.nt??null,o.m4??null,o.av??null];/* une fois par ligne et par bougie */for(let i=V.N.length-1;i>=0&&V.N[i][0]>c[0]-15;i--){const n=V.N[i];if(n[1]===q&&n[2]===s&&n[4]===r)return}V.N.push(c)};
  function fin(q,ev){/* le trade de cette combinaison est fermé : une ligne d'historique, un résultat de plus pour sa figure */const z=petit(Ev,ev);if(ev.hi||!z.w||ouverte(z.w)||!z.tf)return;ev.hi=1;V.nb++;if(ev.pr)V.R.push(habille(ev,z));const o=ligne(ev,z.tf),r=z.r;(V.G[ev.cs]=V.G[ev.cs]||[]).push(r/100);V.G[ev.cs]=V.G[ev.cs].slice(-R2.np);
    const a=[ev.q,m_(z.t),m_(z.tf),z.s,z.k,'v2',z.w,r,z.p,z.sl||0,z.tm?m_(z.tm):0,z.fs,ev.pr,ev.mx!=null?Math.max(r,Math.round(100*ev.mx)):null,m_(ev.mt||z.tf),m_(z.F.ta),o.am??null,o.nt??null,o.h!=null?Math.round(o.h*100)/100:null,o.yx??null,o.no??null,ev.pr?null:ev.rf,/^bis/.test(z.k)?null:ev.pc??null,/^bis/.test(z.k)?ev.pc??null:null,ev.vp||null,ev.mi];V.L.push(a)}
  /* un contact : les règles, puis la place */
  function contact(q,z,X,F,s,p,m,quatre){const A=fermees(X,m.t),o=regle(E,q,A,F,s,p,m.t);if(o.r){if(o.r!=='?')refus(q,s,F.key,m.t,o.r,o);return null}
    const ev=prepare(E,q,{b:A,cur:z.cur,dj:'',ev:[]},F,s,p,m,1);if(!ev)return null;const P=s*p,at=ev.at,st=Math.min(ev.st[1],P-R2.st/100*p,P-R2.at*at);ev.st=[Math.min(ev.st[0],P-R2.st/100*p),st,Math.min(ev.st[2],st)];ev.L=[{...ev.L[0],st:ev.st},null];ev.Z.st=ev.Z.st.map((x,i)=>M.CHX[i][0]==='x'?st:x);
    ev.n='v2';ev.id=`${q}|${m.t/MIN}|${s}|v2`;ev.xo=E.champ.x;ev.cs=cas(E,q,F.key,m.t);ev.pc=o.av;if(quatre)ev.nq=F.nq;if(T-m.t>MS)delete ev.yx;return ev}
  const lisF=(q,z,fi,t)=>{while(fi.length&&fi[0][0]<=t){const [fe,F,F4,c]=fi.shift();if(fe<=z.lm&&z.lm)continue;z.F=F;z.F4=F4&&F4.nq>=5?F4:null;z.nc=0;z.n4=0;const Mk=z.ev.some(vit)?marcheA(E,fe,famille(q)):null;if(Mk&&(Mk.s||Mk.to))for(const ev of z.ev){const G=ev.L[0];if(ev.t>=fe||!(Mk.to||Mk.s*ev.s<0&&ev.mq!==-1)||G.pt||!(ev.s*c>G.P))continue;G.pt=G.P+SORT[M.BASEX].to*(ev.s*c-G.P);G.pa=fe}}};
  let i=0;while(i<temps.length){const t=temps[i][0];let j=i;while(j<temps.length&&temps[j][0]===t)j++;const C=[];
    for(let k=i;k<j;k++){const [,q,m,trou]=temps[k],{z,X,fi}=Z[q];
      /* 1. une bougie de 15 min vient de fermer : la figure est relue, et le stop d'un trade en gain remonte si le marché tourne */
      lisF(q,z,fi,t);
      const bk=Math.floor(t/MS)*MS;if(z.cur&&z.cur.t!==bk)z.cur=null;
      /* 2. les trades ouverts */
      for(const ev of z.ev){if(ev.t>=t)continue;/* l'ouverture US : ce que valait le trade juste avant la pause, pour l'option « clôturer avant » */if(!ev.hi&&ev.vp==null&&dansO(1,t)&&!dansO(1,t-MIN)){const v=valeur(Ev,ev,m.o);if(v!=null)ev.vp=[m_(t),Math.round(100*v)]}const G=ev.L[0],s=ev.s,H=s>0?m.h:-m.l,av=ev.hi;minute(G,ev,m,false);suivi(Ev,ev,m);sommet(Ev,ev,m);if(!(H<=ev.bh))ev.bh=H;if(!av){fin(q,ev);if(ev.hi&&pris(ev))z.pas=petit(Ev,ev).w==='c'?0:Math.max(t+MIN,ev.t+MS)}}
      /* 3. le prix traverse-t-il une ligne, en venant de l'intérieur ? */
      if(!trou&&t>=V.de&&!X.dort&&!z.ev.some(ev=>pris(ev)&&!ev.hi)&&t>=z.pas)for(const [F,n4] of [[z.F,0],[z.F4,1]]){if(!F||(n4?z.n4:z.nc))continue;const U=haut(F,t),B=bas(F,t);if(!(U>B)||m.o>=U||m.o<=B){n4?z.n4=1:z.nc=1;continue}const x=m.l<=B,y=m.h>=U;if(!x&&!y)continue;if(x&&y){n4?z.n4=1:z.nc=1;continue}const s=x?1:-1,p=x?B:U;if(!joue(F,s))continue;if(!(x?m.l<B*(1-R2.ex):m.h>U*(1+R2.ex))){refus(q,s,F.key,t,'f',{});continue}
        if(z.ev.some(ev=>!ev.hi&&ev.s===s&&ev.t>t-MS))continue;const ev=contact(q,z,X,F,s,p,m,n4);if(ev){C.push({q,z,ev,m});break}}
      /* 4. la bougie en cours */if(!trou){const c=z.cur;if(c){c.h=Math.max(c.h,m.h);c.l=Math.min(c.l,m.l);c.c=m.c;c.b+=m.b||0;c.v=c.b*m.c}else z.cur={t:bk,o:m.o,h:m.h,l:m.l,c:m.c,b:m.b||0,v:m.v||0}}z.lm=Math.max(z.lm,t)}
    /* 5. les places : les lignes qui ont tenu trois ou quatre fois passent devant, et gardent la dernière place libre pour elles */
    if(C.length){const bon=e=>e.d.nt===3||e.d.nt===4;C.sort((a,b)=>bon(b.ev)-bon(a.ev)||(b.ev.no??50)-(a.ev.no??50)||(a.q<b.q?-1:1));for(const {q,z,ev,m} of C){const pl=places(V,t),g=mise(V,ev.cs);ev.mi=g.x;ev.rf=!g.x?'z':pl.n>=R2.pl||pl.n>=R2.pl-1&&!bon(ev)?'pl':(ev.s>0?pl.h:pl.b)>=R2.cs?'cs':'';ev.pr=ev.rf?0:1;if(ev.rf){refus(q,ev.s,ev.F.key,t,ev.rf,{nt:ev.d.nt,m4:ev.d.m4,av:ev.pc});/* suivi quand même, une fois à la fois : sa figure continue d'être jugée */if(z.ev.some(e=>!e.hi))continue}
        z.ev.push(ev);minute(ev.L[0],ev,m,true);suivi(Ev,ev,m);fin(q,ev);if(ev.hi&&pris(ev))z.pas=ev.t+MS}}
    i=j}
  /* 31 déc. : un passage qui finit pile sur un quart d'heure laissait de côté la bougie qui vient de fermer. Figure pas relue, stop pas remonté : la V2 sortait alors d'un trade où la V1 restait. Elle est lue maintenant */
  for(const q in Z)lisF(q,Z[q].z,Z[q].fi,T);
  /* rangement : un trade fini reste le temps que ses autres stops et sorties finissent aussi (pour les réglages du dashboard) */
  for(const q in V.A){const z=V.A[q];z.ev=z.ev.filter(ev=>{if(!ev.hi||ev.Z&&ev.Z.w.some(ouverte)&&T<ev.fin+MIN)return true;frais.push({...ligne(ev,ev.a.tf||T),n:'v2'});return false});if(!E.A[q]&&!z.ev.some(vit))delete V.A[q]}
  V.L=V.L.filter(a=>m_(T)-a[2]<HJ/MIN).slice(-HMAX);V.N=V.N.filter(a=>m_(T)-a[0]<3*JO/MIN).slice(-3000);
  V.R=V.R.filter(o=>T-o.tf<JO).slice(-60);const P1=premier(E,V,T,dos);
  ecritV(E,V,Ev,T,dos,frais,Z,fermees,P1);const O=places(V,T);dit(`EYE V2 : ${O.n} places prises, ${V.L.filter(a=>a[12]).length} trades finis (${V.L.length} contacts suivis), ${V.N.filter(a=>a[0]>m_(T)-1440).length} refus en 24 h`);return V}
/* le premier moteur, avec le même portefeuille que le deuxième : cinq places, trois trades au plus du même côté, dans l'ordre d'arrivée. Ses trades ne changent pas ; ici, on regarde seulement lesquels auraient eu une place */
const pourquoi=(V,x)=>{/* ce que la V2 a fait de cette ligne : prise (P), refusée et pourquoi, déjà en trade sur ce token (dj), ou rien vu (x) */const [q,m0]=x.id.split('|'),m=+m0,L=[];for(const ev of (V.A[q]&&V.A[q].ev)||[])if(pris(ev))L.push([m_(ev.t),ev.s,ev.hi?m_(ev.a.tf):1/0]);for(const a of V.L)if(a[0]===q&&a[12])L.push([a[1],a[3],a[2]]);if(L.some(a=>a[1]===x.s&&Math.abs(a[0]-m)<45))return 'P';if(L.some(a=>a[0]<=m&&a[2]>m))return 'dj';let r='x',d=1e9;for(let i=V.N.length-1;i>=0&&V.N[i][0]>m-60;i--){const n=V.N[i];if(n[1]!==q||n[2]!==x.s)continue;const e=Math.abs(n[0]-m)+(n[4]==='f'?5:0);if(Math.abs(n[0]-m)<45&&e<d){d=e;r=n[4]}}return r};
export function premier(E,V,T,dos){const p=V.p1||(V.p1={O:{},L:[],lat:[],vu:{}});let H=[];try{H=JSON.parse(fs.readFileSync(path.join(dos,'histo.json'),'utf8')).L}catch(e){}const fini=new Map(H.map(a=>[`${a[0]}|${a[1]}|${a[3]}|${a[5]}`,a])),N=[],vif=new Map();
  const voit=(id,t,s,np)=>{/* un vieux trade ne revient pas : la liste des déjà vus ne garde que trois jours */if(t<V.de||t<T-2*JO||p.vu[id]!==undefined)return;if(np){p.vu[id]=t;return}N.push({id,t,s})};
  for(const q in E.A)for(const ev of E.A[q].ev||[]){if(ev.es||ev.fe)continue;vif.set(ev.id,ev);voit(ev.id,ev.t,ev.s,ev.np)}for(const [id,a] of fini)voit(id,a[1]*MIN,a[3],!a[12]);
  for(const id in p.O)if(fini.has(id))p.O[id].tf=fini.get(id)[2]*MIN;for(const x of N){const a=fini.get(x.id);if(a)x.tf=a[2]*MIN}
  N.sort((a,b)=>a.t-b.t||(a.id<b.id?-1:1));for(const x of N){p.vu[x.id]=x.t;const L=Object.values(p.O).filter(o=>!o.tf||o.tf>x.t);if(L.length>=R2.pl||L.filter(o=>o.s===x.s).length>=R2.cs)continue;p.O[x.id]={s:x.s,t:x.t,r:pourquoi(V,x),...(x.tf?{tf:x.tf}:{})}}
  for(const id in p.O){const a=fini.get(id);if(a){const b=a.slice();while(b.length<26)b.push(null);b[26]=p.O[id].r||'x';p.L.push(b);delete p.O[id]}else if(!vif.has(id))delete p.O[id]}
  for(const id in p.vu)if(T-p.vu[id]>3*JO)delete p.vu[id];p.L=p.L.filter(a=>m_(T)-a[2]<HJ/MIN).slice(-HMAX);
  let l=0,n=0;for(const id in p.O){const ev=vif.get(id),X=E.A[ev.q],c=X.cur?X.cur.c:X.b.length?X.b[X.b.length-1].c:0,v=valeur(E,ev,c),s=ev.st[champE(E,ev).s];n++;if(v!=null)l+=v*(ev.s*ev.p-s)/ev.p*R2.mi}
  const g=p.L.reduce((a,x)=>a+dol(x),0);p.lat=p.lat.filter(x=>x[0]<m_(T)&&m_(T)-x[0]<HJ/MIN);p.lat.push([m_(T),Math.round(g*100)/100,Math.round(l*100)/100,n]);return {O:Object.keys(p.O),/* finis depuis un jour */f:p.L.filter(a=>m_(T)-a[2]<1440).map(a=>`${a[0]}|${a[1]}|${a[3]}|${a[5]}`),tot:{n:p.L.length,w:p.L.filter(a=>a[7]>0).length,g:Math.round(g*100)/100,l:Math.round(l*100)/100,o:n}}}
/* ce que lit la page : v2.json (ouverts, ordres, mises), v2_histo.json, v2_suivis.json, v2_choix.json : mêmes formats que ceux du premier moteur */
export const dol=(a)=>a[9]>0&&a[8]>0?a[7]/100*Math.abs(a[8]-a[9])/a[8]*R2.mi*(a[25]??1):0;
function ecritV(E,V,Ev,T,dos,frais,Z,fermees,P1){const w=(f,o)=>{const p=path.join(dos,f);fs.writeFileSync(p+'.tmp',JSON.stringify(o));fs.renameSync(p+'.tmp',p)},O=[],A=[],px={};
  for(const q in V.A){const z=V.A[q],X=E.A[q];if(!X||!X.b)continue;const c=X.cur?X.cur.c:X.b.length?X.b[X.b.length-1].c:0;px[q]=c;for(const ev of z.ev){if(ev.hi)continue;O.push(habille(ev,petit(Ev,ev)))}
    /* les ordres : pour chaque ligne d'une figure en cours, posé d'avance, ou pourquoi il ne l'est pas */if(z.ev.some(ev=>pris(ev)&&!ev.hi)||X.dort||!(c>0))continue;for(const [F,n4] of [[z.F,0],[z.F4,1]]){if(!F||(n4?z.n4:z.nc))continue;const U=haut(F,T),B=bas(F,T);if(!(U>B)||c>=U||c<=B)continue;const b=fermees(X,T);for(const s of [1,-1]){if(!joue(F,s))continue;const p=s>0?B:U,o=regle(E,q,b,F,s,p,T);if(o.r==='?')continue;const g=mise(V,cas(E,q,F.key,T));A.push([q,s,F.key,sig(p),Math.round(1e4*Math.abs(c-p)/c)/100,o.r||(g.x?'':'z'),o.nt,o.m4,o.av,g.x,n4?1:0,...(T<z.pas?[m_(z.pas)]:[])])}}}
  /* les ordres les plus proches du prix, autant que de places libres : posé (P), ou retiré et pourquoi */A.sort((a,b)=>a[4]-b[4]);{const lib=Math.max(0,R2.pl-places(V,T).n),pres=A.filter(a=>!a[5]&&!a[11]).slice(0,lib),av=V.pose||{},ne={};V.J=V.J||[];for(const a of pres){const k=a[0]+'|'+a[1];ne[k]=a[2];if(!av[k])V.J.push([m_(T),a[0],a[1],a[2],'P',a[6]])}for(const k in av)if(!ne[k]){const a=A.find(z=>z[0]+'|'+z[1]===k);if(a&&'vnpzai'.includes(a[5])&&a[5])V.J.push([m_(T),a[0],a[1],a[2],a[5],a[6]])}V.pose=ne;V.J=V.J.filter(x=>m_(T)-x[0]<1440).slice(-60)}
  let l=0,n=0;for(const q in V.A)for(const ev of V.A[q].ev)if(pris(ev)&&!ev.hi){const v=valeur(Ev,ev,px[q]);if(v!=null){l+=v*(ev.s*ev.p-ev.st[1])/ev.p*R2.mi*ev.mi;n++}}const F_=V.L.filter(a=>a[12]),g=F_.reduce((a,x)=>a+dol(x),0);V.lat=V.lat.filter(x=>x[0]<m_(T)&&m_(T)-x[0]<HJ/MIN);V.lat.push([m_(T),Math.round(g*100)/100,Math.round(l*100)/100,n]);
  const G={};for(const c in V.G){const x=mise(V,c);G[c]=[x.x,x.g,x.n]}
  w('v2.json',{v:1,maj:T,de:V.de,rg:R2,O:O.sort((a,b)=>b.t-a.t),R:V.R.slice().reverse(),p1:P1,A,J:V.J,G,N:V.N.filter(a=>m_(T)-a[0]<1440),tot:{n:F_.length,w:F_.filter(a=>a[7]>0).length,g:Math.round(g*100)/100,l:Math.round(l*100)/100,o:n},ma:[0,1].map(f=>(marcheA(E,T,f)||{}).s||0)});
  w('v2_histo.json',{v:1,T,depart:V.de,L:V.L,lat:V.lat,L1:V.p1.L,lat1:V.p1.lat});
  const e={depart:V.de,A:Object.fromEntries(Object.entries(V.A).filter(([q])=>E.A[q]).map(([q,z])=>[q,{ev:z.ev,b:E.A[q].b,cur:E.A[q].cur}])),frais,tpf:V.de};suivis(e,T,dos,'v2_');choix(e,T,dos,'v2_')}
