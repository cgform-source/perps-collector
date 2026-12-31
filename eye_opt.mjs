// OPT, sa mémoire (29 déc.) : quels calques donnent vraiment le sens du prix, et dans quelle situation.
// Toutes les demi-heures, sur chaque marché suivi, EYE note ce que dit chacun des calques, puis il regarde de quel côté le prix est parti. Jamais sur le passé : seulement ce qui arrive après.
// Il note aussi, à chaque fois, quelle ligne le prix touchera en premier, celle du haut ou celle du bas, et il compte combien de fois il a eu raison.
// Aucun trade, aucun ordre : OPT éclaire le graphique, et il sait dire « pas de sens clair ».
import fs from 'node:fs'; import path from 'node:path';
import {IDC,MCC,RGSC,rgFind} from './eye_calc.mjs'; import {avis,CAL,MIN,en15} from './eye.mjs';
const Q15=9e5,H1=36e5,JO=864e5,NB=CAL.length;

/*<OPTC>*/
/* OPT, le calcul partagé entre la machine d'EYE et la page : les mesures d'un instant, toutes « à deux faces » (le miroir d'une hausse donne exactement l'inverse) : OPT ne peut donc pas prendre l'habitude de dire toujours hausse */
const OPTC=(()=>{const cl=(x,a,b)=>Math.max(a,Math.min(b,x)),ok=x=>x!=null&&isFinite(x);
  /* V : ce que disent les calques ; r : la situation {k, s} ; o : {am part des marchés qui montent, da sa variation, rs RSI, m1 et m4 l'élan de 1 h et 4 h en bougies moyennes, fg place dans la figure} */
  function mesures(V,r,o,n){const X=new Float64Array(3*n+8),k=r?r.k:'calme',b=k==='range'||k==='calme'?1:2;for(let i=0;i<n;i++){const v=V[i]==='+'?1:V[i]==='-'?-1:0;if(v){X[i]=v;X[b*n+i]=v}}const e=3*n;if(k==='sens')X[e]=r.s;if(k==='casse')X[e+1]=r.s;if(ok(o.am))X[e+2]=(o.am-50)/50;if(ok(o.da))X[e+3]=cl(o.da/40,-1,1);if(ok(o.rs))X[e+4]=(50-o.rs)/50;if(ok(o.m1))X[e+5]=cl(o.m1/3,-1.5,1.5);if(ok(o.m4))X[e+6]=cl(o.m4/8,-1.5,1.5);if(ok(o.fg))X[e+7]=cl(o.fg,-1,1);return X}
  const score=(W,X)=>{let s=0;for(let i=0;i<X.length;i++)if(X[i])s+=W[i]*X[i];return s};
  /* la tranche d'un score : q, les dix paliers mesurés en direct */const tranche=(q,s)=>{const a=Math.abs(s);let i=0;while(i<9&&a>q[i+1])i++;return i};
  /* la chance annoncée, en % : ce qui est vraiment arrivé quand OPT était sûr à ce point-là */const chance=(M,s)=>M&&M.c?M.c[tranche(M.q,s)]:50;
  /* d'où vient l'avis : la part de chaque calque, du plus fort au plus faible, comptée dans le sens d'OPT */
  const parts=(M,X,n,s)=>{const d=s>=0?1:-1,O=[];for(let i=0;i<n;i++){const v=M.w[i]*X[i]+M.w[n+i]*X[n+i]+M.w[2*n+i]*X[2*n+i];if(X[i])O.push([i,v*d,X[i]])}return O.sort((a,b)=>b[1]-a[1])};
  /* ---------- la prochaine ligne ----------
     les deux bords du moment : les deux lignes de la figure d'EYE, sinon le support et la résistance les plus proches. A : bougies fermées ; F : la figure ou null ; at : la bougie moyenne. [prix à l'instant t, pente par milliseconde] */
  function bornes(A,F,t,p,at){const y=l=>l.v+l.m*(t-l.t);if(F&&F.u&&F.d){const U=y(F.u),B=y(F.d);if(U-B>1.6*at&&p<U+.1*at&&p>B-.1*at)return {u:[U,F.u.m],d:[B,F.d.m],f:1}}
    const N=IDC.niveaux(IDC.prep(A.slice(-500),14)).filter(z=>z.fin<0);let hi=Infinity,lo=-Infinity,mx=-Infinity,mn=Infinity;for(const z of N){if(z.v>p+.8*at&&z.v<hi)hi=z.v;if(z.v<p-.8*at&&z.v>lo)lo=z.v}for(const q of A.slice(-96)){if(q.h>mx)mx=q.h;if(q.l<mn)mn=q.l}
    if(!(hi-p<=9*at))hi=Math.max(p+2.2*at,Math.min(p+6*at,mx));if(!(p-lo<=9*at))lo=Math.min(p-2.2*at,Math.max(p-6*at,mn));return {u:[hi,0],d:[lo,0],f:0}}
  /* z : la place du prix entre les deux bords. Plus il est près du haut, plus il a de chances de toucher le haut en premier : c'est vrai presque au point près. Les calques ne corrigent que ce qu'ils ont mérité (be, mesuré en direct) */
  const premier=(z,x,be)=>{const q=cl(z,.03,.97);return 1/(1+Math.exp(-Math.log(q/(1-q))-(be||0)*(x||0)))};
  /* la force de l'avis des calques, entre -1,5 et 1,5 */const force=(M,s)=>M&&M.q&&M.q[9]>0?cl(s/M.q[9],-1.5,1.5):0;
  /* la chance affichée, de 0 à 1 : l'annonce, corrigée de l'écart déjà constaté. R : dix cases de 50 à 100, [fois, juste, somme des annonces] */
  const vraie=(R,p)=>{const a=Math.max(p,1-p),z=R&&R[Math.min(9,Math.floor((a-.5)*20))];return cl(z?a+(z[1]-z[2])/(z[0]+400):a,.5,.98)};
  /* temps habituel pour y arriver, en bougies : [court, moyen, long]. a, b : distances aux deux bords, en bougies moyennes */const duree=(a,b)=>{const m=Math.max(1,1.5*Math.pow(Math.max(.2,a*b),.75));return [.35*m,m,2.5*m]};
  return {mesures,score,tranche,chance,parts,bornes,premier,force,vraie,duree,CLAIR:55,NET:.6}})();
/*</OPTC>*/
export {OPTC};
const NF=3*NB+8,FR=Float64Array.from({length:NF},(_,i)=>i<NB?500:i<3*NB?900:i<NF-6?400:300),POIDS=.05,DEMI=14*JO,HAUT=2,DUREE=24*Q15;
const b64=a=>Buffer.from(new Float32Array(a).buffer).toString('base64'),f64=s=>{const b=Buffer.from(s,'base64');return Float64Array.from(new Float32Array(b.buffer.slice(b.byteOffset,b.byteOffset+b.length)))},NT=NF*(NF+1)/2;

/* la situation d'un marché, comme « Les calques tout seuls » : range, sens, cassure ou calme */
export function situation(A){if(A.length<120)return {k:'calme',s:0};const B=A.slice(-700),c=B.map(k=>k.c),E=[20,50,200].map(n=>IDC.ema(c,n).slice(-220));try{return MCC.situ(B.slice(-220),E,null,w=>rgFind(w,Q15,RGSC[1]))||{k:'calme',s:0}}catch(e){return {k:'calme',s:0}}}
/* un marché, maintenant : ce que disent les calques, et tout ce qu'il faut pour en tirer un sens */
export function instant(E,q,X,T){const B_=en15(X),A=B_.b,e=A.length-1;if(e<220)return null;const f_=A[e],C=B_.cur||{t:f_.t+Q15,o:f_.c,h:f_.c,l:f_.c,c:f_.c,v:0};if(!(C.c>0))return null;let s=0;for(let i=e-19;i<=e;i++)s+=Math.max(A[i].h-A[i].l,Math.abs(A[i].h-A[i-1].c),Math.abs(A[i].l-A[i-1].c));const at=s/20,p=C.c;if(!(at>0)||at/p<2e-4)return null;
  const v=avis(A.slice(-500).concat([C]),p,null,{L:A.concat([C]),pl:E.pl?E.pl[q]:undefined,f:4}),r=situation(A),b=Math.floor(T/Q15)*Q15,am=E.amb[b]||E.amb[b-Q15],a4=E.amb[b-4*Q15]||E.amb[b-5*Q15],pc=z=>z&&z[0]+z[1]>9?100*z[0]/(z[0]+z[1]):null,F=X.F,y=(l,t)=>l.v+l.m*(t-l.t);let fg=null;if(F){const U=y(F.u,T),D=y(F.d,T);if(U>D)fg=1-2*(p-D)/(U-D)}
  const m=pc(am),n=pc(a4),o={am:m,da:m!=null&&n!=null?m-n:null,rs:v.rs,m1:(p-A[Math.max(0,e-3)].c)/at,m4:(p-A[Math.max(0,e-15)].c)/at,fg};return {V:v.V,r:{k:r.k,s:r.s},o,p,at}}

export const neufO=()=>({v:1,n:0,A:null,B:null,h:0,t:0,m:null,R:Array.from({length:10},()=>[0,0]),J:{},L:Array.from({length:NB},()=>[0,0,0,0]),q:null});
/* l'aide des calques pour deviner la première ligne : zéro tant qu'ils n'ont rien prouvé. Les marchés bougent ensemble : mille réponses d'une même matinée n'en valent que quelques-unes, d'où ce gros frein */const pente=O=>O.g?Math.max(-.35,Math.min(.35,O.g[0]/(O.g[1]+3000))):0,FAMO={tri:'tri',bis:'bis',drp:'drp',canal:'can',can:'can',ran:'range',sym:'tri'};
/* à chaque passage : une question par marché, avec la réponse d'OPT à ce moment-là */
export function demande(E,T,now=Date.now,limite=60e3){const O=E.opt=E.opt||neufO(),h=Math.floor(T/(H1/2));if(O.h===h)return 0;O.h=h;const t0=now();let n=0;for(const q in E.A){if(now()-t0>limite)break;const X=E.A[q];if(X.dort||X.pl>60)continue;let z=null;try{z=instant(E,q,X,T)}catch(e){continue}if(!z)continue;const x=OPTC.mesures(z.V,z.r,z.o,NB),d={t:T,p:z.p,h:HAUT*z.at,V:z.V,r:z.r,o:Object.fromEntries(Object.entries(z.o).map(([k,v])=>[k,v==null?null:Math.round(v*100)/100]))};if(O.m){d.s=OPTC.score(O.m.w,x);d.c=OPTC.chance(O.m,d.s);d.b=OPTC.tranche(O.m.q,d.s)}
    /* et la ligne touchée en premier */try{const L=OPTC.bornes(en15(X).b,X.F,T,z.p,z.at),h=L.u[0]-L.d[0],zz=(z.p-L.d[0])/h,fx=O.m?OPTC.force(O.m,d.s):0;if(h>0&&zz>.01&&zz<.99)d.l={u:L.u,b:L.d,z:+zz.toFixed(4),x:+fx.toFixed(3),p:+OPTC.premier(zz,fx,pente(O)).toFixed(4),k:L.f&&X.F?FAMO[X.F.fam]||'fig':z.r.k}}catch(e){}
    (X.op=X.op||[]).push(d);n++}return n}
/* chaque minute : une borne est-elle touchée ? */
export function avanceO(E,X,m){X.op=X.op.filter(d=>{if(m.t<d.t)return true;
    if(!d.r2){const u=m.h>=d.p+d.h,b=m.l<=d.p-d.h;if(u||b||m.t>=d.t+DUREE){if(!(u&&b))E.optR.push([{...d},u?1:b?-1:Math.max(-1,Math.min(1,(m.c-d.p)/d.h))]);d.r2=1;/* il ne reste que la première ligne à attendre : on allège */delete d.V;delete d.o;delete d.r;delete d.p;delete d.h}}
    const l=d.l;if(l){const t=m.t-d.t,u=m.h>=l.u[0]+l.u[1]*t,b=m.l<=l.b[0]+l.b[1]*t;if(u||b){if(u!==b)E.optR.push([{t:d.t,l},u?1:-1,1]);delete d.l}else if(t>=JO)delete d.l}
    return !d.r2||!!d.l})}
/* la réponse arrive : OPT apprend */
export function apprendO(E,T){const O=E.opt;if(!O)return;const R=E.optR||[];E.optR=[];const A=O.A?f64(O.A):new Float64Array(NT),B=O.B?f64(O.B):new Float64Array(NF),k=O.t?Math.pow(2,-(T-O.t)/DEMI):1;if(k<1){for(let i=0;i<NT;i++)A[i]*=k;for(let i=0;i<NF;i++)B[i]*=k;for(const r of O.R){r[0]*=k;r[1]*=k}for(const r of O.R2||[])for(let i=0;i<3;i++)r[i]*=k;for(const z in O.S||{})for(let i=0;i<2;i++)O.S[z][i]*=k;if(O.g){O.g[0]*=k;O.g[1]*=k}for(const l of O.L)for(let i=0;i<4;i++)l[i]*=k}O.t=T;
  O.R2=O.R2||Array.from({length:10},()=>[0,0,0]);O.S=O.S||{};O.J2=O.J2||{};O.g=O.g||[0,0];O.n2=O.n2||0;
  for(const [d,y,li] of R)if(li){const l=d.l,a=Math.max(l.p,1-l.p),j=l.p>=.5===y>0?1:0,z=O.R2[Math.min(9,Math.floor((a-.5)*20))],c=new Date(d.t).toISOString().slice(0,10),J=O.J2[c]=O.J2[c]||[0,0,0,0],q=Math.max(.03,Math.min(.97,l.z));z[0]++;z[1]+=j;z[2]+=a;O.n2++;J[2]++;J[3]+=j;if(l.x){O.g[0]+=l.x*((y>0?1:0)-q);O.g[1]+=l.x*l.x*q*(1-q)}
      /* une annonce : seulement quand elle est nette */if(a>=OPTC.NET){J[0]++;J[1]+=j;const s=O.S[l.k]=O.S[l.k]||[0,0];s[0]++;s[1]+=j}}
  for(const [d,y,li] of R){if(li)continue;const x=OPTC.mesures(d.V,d.r,d.o,NB),I=[];for(let i=0;i<NF;i++)if(x[i])I.push(i);for(const i of I){B[i]+=POIDS*x[i]*y;for(const j of I)if(j<=i)A[i*(i+1)/2+j]+=POIDS*x[i]*x[j]}O.n++;
    /* le compte de chaque calque : quand il parlait, le prix est-il allé de son côté ? [calme : fois, juste ; mouvement : fois, juste] */if(Math.abs(y)===1){const g=d.r.k==='range'||d.r.k==='calme'?0:2;for(let i=0;i<NB;i++)if(x[i]){O.L[i][g]++;if(x[i]===y)O.L[i][g+1]++}
      if(d.b!=null&&d.s){const j=d.s>0===y>0?1:0,z=O.R[d.b];z[0]++;z[1]+=j;const c=new Date(d.t).toISOString().slice(0,10),J=O.J[c]=O.J[c]||[0,0,0,0];J[2]++;J[3]+=j;if(d.c>=OPTC.CLAIR){J[0]++;J[1]+=j}}}}
  for(const J of [O.J,O.J2]){const js=Object.keys(J).sort();while(js.length>60)delete J[js.shift()]}O.A=b64(A);O.B=b64(B);if(O.n<300)return;
  /* moindres carrés, avec un frein sur chaque mesure */const L=Array.from({length:NF},(_,i)=>{const l=new Float64Array(NF);for(let j=0;j<=i;j++)l[j]=A[i*(i+1)/2+j];l[i]+=FR[i];return l}),y=Float64Array.from(B);for(let i=0;i<NF;i++)for(let j=i;j<NF;j++){let v=L[j][i];for(let q=0;q<i;q++)v-=L[i][q]*L[j][q];if(j===i){if(!(v>1e-12))return;L[i][i]=Math.sqrt(v)}else L[j][i]=v/L[i][i]}for(let i=0;i<NF;i++){let v=y[i];for(let q=0;q<i;q++)v-=L[i][q]*y[q];y[i]=v/L[i][i]}for(let i=NF-1;i>=0;i--){let v=y[i];for(let q=i+1;q<NF;q++)v-=L[q][i]*y[q];y[i]=v/L[i][i]}
  /* les paliers de certitude : les scores d'en ce moment, sur tous les marchés */const w=Array.from(y),S=[];for(const q in E.A)for(const d of E.A[q].op||[])if(d.V)S.push(Math.abs(OPTC.score(w,OPTC.mesures(d.V,d.r,d.o,NB))));S.sort((a,b)=>a-b);if(S.length>=50){const q=[];for(let i=0;i<=10;i++)q.push(S[Math.min(S.length-1,Math.round(i/10*(S.length-1)))]);O.q=O.q?O.q.map((v,i)=>.8*v+.2*q[i]):q}if(!O.q)return;
  /* la chance de chaque palier : ce qui est arrivé, ramené vers 50 quand il y a peu de cas ; plus sûr ne peut pas vouloir dire moins juste */const K=60,P=O.R.map(([n,k])=>[(k+K*.5)/(n+K),n+K,1]),Z=[];for(const b of P){Z.push(b.slice());while(Z.length>1&&Z[Z.length-2][0]>Z[Z.length-1][0]){const z=Z.pop(),u=Z[Z.length-1];u[0]=(u[0]*u[1]+z[0]*z[1])/(u[1]+z[1]);u[1]+=z[1];u[2]+=z[2]}}
  const r4=x=>+x.toPrecision(4);O.m={t:T,n:O.n,w:w.map(r4),q:O.q.map(r4),c:Z.flatMap(z=>Array(z[2]).fill(Math.round(1000*z[0])/10))}}
/* ce que lit la page : opt.json */
export function ecritO(E,T,dos){const O=E.opt;if(!O)return;const f=path.join(dos,'opt.json'),J=Object.entries(O.J).sort((a,b)=>a[0]<b[0]?-1:1).slice(-30),so=J.reduce((a,[,v])=>a.map((x,i)=>x+v[i]),[0,0,0,0]);
  fs.writeFileSync(f+'.tmp',JSON.stringify({v:1,t:T,n:O.n,m:O.m,J,so,cal:CAL,L:O.L.map(l=>l.map(x=>Math.round(x))),R:O.R.map(r=>r.map(x=>Math.round(x))),l:O.R2?{n:O.n2,b:+pente(O).toFixed(3),R:O.R2.map(r=>[Math.round(r[0]),Math.round(r[1]),+r[2].toFixed(1)]),J:Object.entries(O.J2).sort((a,b)=>a[0]<b[0]?-1:1).slice(-30),S:Object.fromEntries(Object.entries(O.S).map(([k,v])=>[k,v.map(x=>Math.round(x))]))}:null,a:Object.values(E.A).reduce((a,X)=>a+(X.op?X.op.filter(d=>d.V).length:0),0)}));fs.renameSync(f+'.tmp',f)}
