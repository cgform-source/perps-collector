// EYE : une seule fois, puis plus rien. Les trades d'avant le 28 déc. au soir ont été écrits avec l'heure de fin de TOUS leurs essais (stops plus larges, autres sorties), pas celle de la version en place :
// des trades déjà stoppés passaient pour ouverts, et la courbe d'avant montrait des gains qui n'ont jamais existé. Les résultats, eux, étaient justes : ils ne changent pas.
// Ici : bougies d'une minute relues chez Hyperliquid (elles y restent trois jours et demi), vraie heure de sortie, prix d'entrée et stop retrouvés, courbe et comptes par jour refaits. Quelques dizaines d'actifs par passage.
import fs from 'node:fs'; import path from 'node:path'; import zlib from 'node:zlib';
import {MIN,lit,paris,petit} from './eye.mjs';
const P=30,S={a:.5,p:.5},m=u=>Math.round(u/MIN),cle=a=>a[0]+'|'+a[1]+'|'+a[3]+'|'+a[5],sig=x=>+x.toPrecision(7);
/* un trade ancien : on connaît sa minute d'entrée, son risque en %, son résultat et la façon dont il a fini. M : minute → bougie */
export function retrouve(M,a,z){const s=a[3],ri0=a[8]>0&&a[9]>0?Math.abs(a[8]-a[9])/a[8]:0,k=M.get(a[1]),k0=M.get(a[1]-1);if(!k||!(ri0>0))return null;
  /* la ligne touchée : plus bas que tout ce que la minute d'avant avait fait, plus haut que le creux de celle-ci (à l'envers pour un short) */
  const lo=s>0?k.l:-k.h,hi=Math.max(lo,Math.min(s*k.o,k0?(s>0?k0.l:-k0.h):1e15)),r=a[7]/100,H=x=>s>0?x.h:-x.l,L=x=>s>0?x.l:-x.h;let mieux=null;
  /* plusieurs prix d'entrée possibles dans cette minute : on garde celui qui redonne le résultat écrit */
  for(const u of [.5,.25,.75,0,1,.1,.9]){const pl=lo+(hi-lo)*u,R=Math.abs(pl)*ri0,st=pl-R;let f=0,tm=0,mx=0,mt=a[1],e=9;const vu=(t,v)=>{if(v>mx){mx=v;mt=t}};
    if(a[6]==='t'){f=a[1]+1440;e=0;for(let t=a[1]+1;t<=Math.min(f,z);t++){const x=M.get(t);if(x)vu(t,(H(x)-pl)/R)}}
    else for(let t=a[1];t<=z&&!f;t++){const x=M.get(t);if(!x)continue;const e0=t===a[1];
      if(a[6]==='s'){if(L(x)<=st){f=t;const y=((e0?st:Math.min(st,s*x.o))-pl)/R;e=Math.abs(y-r);break}if(!e0)vu(t,(H(x)-pl)/R)}
      else{const y1=pl+R*(a[6]==='c'?r/1.5:2*r),y2=pl+R*r/.75;if(!tm&&L(x)<=st){e=8;break}/* stoppé avant : ce n'est pas le bon prix d'entrée */
        if(!e0&&!tm&&H(x)>=y1*(1-Math.sign(y1)*1e-5))tm=t;
        if(a[6]==='c'&&!e0&&H(x)>=y2-Math.abs(y2-pl)*.02){f=t;tm=tm||t;e=0;vu(t,r);break}
        if(tm&&a[6]!=='c'&&t>tm&&L(x)<=pl){f=t;e=0;break}
        if(!e0)vu(t,tm?r/(a[6]==='c'?3:1)+.5*(H(x)-pl)/R:(H(x)-pl)/R)}}
    if(f&&(!mieux||e<mieux.e-1e-9)){mieux={f,tm,p:s*pl,sl:s*st,mx:Math.max(r,mx),mt,e};if(e<.02)break}}
  return mieux}
/* ce que valait un trade ouvert à la minute t, pour 100 $ risqués */
const vaut=(o,x)=>{const u=(o.s*x-o.s*o.p)/o.ri;return o.tm&&o.t>=o.tm?o.pris+100*(1-S.p)*Math.max(0,u):100*Math.max(-1,u)};
export async function repare({dos,hl,dit=console.log,par=70,limite=6*6e4,now=Date.now}){const f=path.join(dos,'histo.json');let H;try{H=JSON.parse(fs.readFileSync(f,'utf8'))}catch(e){return}if(!H||H.v!==1||!Array.isArray(H.L)||!Array.isArray(H.lat)||H.rp===1)return;const t0=now();
  let E=null;try{E=JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(dos,'etat.json.gz'))).toString())}catch(e){return}
  /* premier relevé fait en direct : à partir de là, la courbe est juste */const vif=(H.lat.find(x=>x[0]%P)||[0])[0];if(!vif){H.rp=1;fs.writeFileSync(f,JSON.stringify(H));return}
  const G=H.rp||(H.rp={V:{},F:{},ok:[],nu:0,rate:0}),fait=new Set(G.ok),Q={},met=(q,o)=>(Q[q]||(Q[q]=[])).push(o);
  for(const a of H.L)if(a[1]<vif&&!fait.has(a[0]))met(a[0],{a});
  for(const q in E.A)if(!fait.has(q))for(const ev of E.A[q].ev||[]){if(ev.es||ev.np||ev.hi||m(ev.t)>=vif)continue;const z=petit(E,ev);if(z&&z.w&&z.sl&&!z.tf)met(q,{z,t:m(z.t)})}
  const L=Object.keys(Q).sort((a,b)=>Q[b].length-Q[a].length);let n=0;
  for(const q of L){if(n>=par||now()-t0>limite)break;const D=Math.min(...Q[q].map(o=>o.a?o.a[1]:o.t))-3;let K;try{K=await lit(hl,q,'1m',Math.max(D*MIN,now()-4990*MIN),vif*MIN)}catch(e){if(e.message==='429')break;/* actif retiré de la cote : ses trades gardent leur ancienne heure, mais ne comptent plus dans la courbe */G.rate++;G.ok.push(q);n++;continue}n++;
    const M=new Map(K.map(k=>[k.t/MIN,k])),O=[];
    for(const {a,z} of Q[q]){if(a){let p=a[8],sl=a[9],fin=a[2],tm=a[10]||0;if(a[13]==null){const v=retrouve(M,a,vif);if(!v){G.nu++;continue}G.F[cle(a)]=[v.f,sig(v.p),sig(v.sl),v.tm||0,Math.round(100*v.mx),v.mt];p=v.p;sl=v.sl;fin=v.f;tm=v.tm}const pris=tm?a[6]==='c'?a[7]/3:a[7]:0;O.push({s:a[3],d:a[1],f:fin,tm,p,ri:Math.abs(p-sl),pris})}
      else O.push({s:z.s,d:m(z.t),f:1e12,tm:z.tm?m(z.tm):0,p:z.p,ri:Math.abs(z.p-z.sl),pris:z.r})}
    for(const o of O){if(!(o.ri>0))continue;for(let t=Math.ceil(o.d/P)*P;t<Math.min(o.f,vif);t+=P){let k=null;for(let u=t-1;u>t-20&&!k;u--)k=M.get(u);if(!k)continue;const c=G.V[t]||(G.V[t]=[0,0]);c[0]+=vaut({...o,t},k.c);c[1]++}}
    G.ok.push(q)}
  const reste=L.length-n;
  if(reste<=0){/* tout est relu : l'historique et la courbe sont refaits d'un coup */let ch=0;for(const a of H.L){const v=G.F[cle(a)];if(!v)continue;if(Math.abs(a[2]-v[0])>2)ch++;a[2]=v[0];a[8]=v[1];a[9]=v[2];a[10]=v[3];if(a.length<15)while(a.length<15)a.push(null);a[13]=v[4];a[14]=v[5]}
    H.L.sort((a,b)=>a[2]-b[2]);H.J={};for(const a of H.L){if(!a[12])continue;const j=paris(a[2]*MIN).j,c=H.J[j]||(H.J[j]=[0,0,0,0]);c[0]++;if(a[7]>0){c[1]++;c[2]+=a[7]}else c[3]+=a[7]}
    const a0=[];for(let t=Math.ceil(H.depart/MIN/P)*P;t<vif;t+=P){const c=G.V[t]||[0,0];a0.push([t,Math.round(c[0]),c[1]])}H.lat=a0.concat(H.lat.filter(x=>x[0]>=vif));dit(`historique réparé : ${ch} heures de sortie corrigées, ${G.nu} trades sans bougie, ${G.rate} actifs absents`);H.rp=1}
  else dit(`historique : ${n} actifs relus, ${reste} au prochain passage`);
  fs.writeFileSync(f+'.tmp',JSON.stringify(H));fs.renameSync(f+'.tmp',f)}

/* 29 déc., matin (contrôle complet) : pour 47 trades, la sortie retrouvée tombait après la fin de tous leurs essais, ce qui est impossible. Fermés par l'heure limite : la figure s'arrêtait avant 24 h. Les autres : mauvais prix d'entrée deviné.
   Ici, la fin de tous les essais sert de borne. La courbe perd ce qu'elle comptait en trop. Une seule fois. */
const BORNES={"TAO|29972412|1|1":29972439,"FIL|29972299|1|1":29972481,"WLD|29972334|1|1":29972407,"PUMP|29972947|-1|1":29972973,"SPX|29973029|-1|1":29973030,"PUMP|29973336|1|1":29973350,"EIGEN|29973388|-1|1":29973505,"ZETA|29972298|1|2":29972441,"BIO|29973500|-1|2":29973525,"xyz:RAMP|29973359|1|1":29973446,"xyz:RAMP|29972250|1|1":29972674,"NEAR|29973712|1|2":29973724,"xyz:STRIPE|29972297|-1|1":29972572,"xyz:PURRDAT|29972974|1|1":29973015,"XMR|29972399|-1|1":29972786,"HYPE|29973846|1|1":29973847,"xyz:KRAKEN|29972438|-1|1":29972664,"NEAR|29973800|1|4":29973800,"FOGO|29973861|1|2":29973871,"xyz:SKHX|29973797|1|1":29973910,"xyz:PURRDAT|29973953|1|1":29973955,"xyz:NATGAS|29973964|1|1":29973964,"DOGE|29973862|1|1":29973982,"ZEC|29973876|1|1":29973971,"CASHCAT|29973822|1|1":29973835,"JUP|29974003|1|2":29974005,"FET|29974030|1|1":29974030,"xyz:PLATINUM|29974067|1|2":29974067,"TRUMP|29974152|1|1":29974218,"xyz:KRAKEN|29974299|1|3":29974299,"WIF|29974264|-1|1":29974272,"0G|29973020|-1|2":29973524,"xyz:META|29974470|1|1":29974470,"BIGTIME|29974470|1|1":29974471,"ZK|29974476|1|1":29974500,"CASHCAT|29974411|-1|2":29974423,"ZK|29974530|-1|2":29974541,"XTEN|29974361|1|3":29974580,"LINK|29973747|-1|1":29974408,"ETC|29973748|-1|1":29974360,"xyz:SOXL|29973765|1|1":29973949,"xyz:SOXS|29973766|-1|1":29973940,"STRK|29973863|-1|1":29974150,"xyz:USAR|29973970|-1|2":29974045,"ENA|29974116|-1|1":29974614,"xyz:KORU|29974119|-1|1":29974363,"GOAT|29974124|-1|1":29974424};
export async function borne({dos,hl,dit=console.log,limite=4*6e4,now=Date.now,B=BORNES}){const f=path.join(dos,'histo.json');let H;try{H=JSON.parse(fs.readFileSync(f,'utf8'))}catch(e){return}if(!H||H.rp!==1||H.rq===1||!Array.isArray(H.L)||!Array.isArray(H.lat))return;const t0=now(),vif=(H.lat.find(x=>x[0]%P)||[0])[0],Q={},fini=new Set(H.rq||[]);if(!vif){H.rq=1;fs.writeFileSync(f,JSON.stringify(H));return}
  for(const a of H.L){const b=B[cle(a)];if(b&&!fini.has(cle(a))&&a[2]>b+1)(Q[a[0]]||(Q[a[0]]=[])).push([a,b])}
  const D=new Map(),som=(a,f_,M,k)=>{const ri=Math.abs(a[8]-a[9]);if(!(ri>0))return;const o={s:a[3],p:a[8],ri,tm:a[10]||0,pris:a[10]?a[6]==='c'?a[7]/3:a[7]:0};for(let t=Math.ceil(a[1]/P)*P;t<Math.min(f_,vif);t+=P){let c=null;for(let u=t-1;u>t-20&&!c;u--)c=M.get(u);if(!c)continue;const d=D.get(t)||[0,0];d[0]+=k*vaut({...o,t},c.c);d[1]+=k;D.set(t,d)}};let n=0,rate=0;
  for(const q in Q){if(now()-t0>limite)break;let K;try{K=await lit(hl,q,'1m',Math.max((Math.min(...Q[q].map(x=>x[0][1]))-3)*MIN,now()-4990*MIN),vif*MIN)}catch(e){if(e.message==='429')break;K=null}
    for(const [a,b] of Q[q]){fini.add(cle(a));n++;if(!K||!K.length){a[2]=b;if(a[10]>b)a[10]=b;if(a[14]>b)a[14]=b;rate++;continue}const M=new Map(K.map(k=>[k.t/MIN,k]));som(a,a[2],M,-1);
      if(a[6]==='t')a[2]=b;else{const v=retrouve(M,a,b);if(v&&v.f<=b){a[2]=v.f;a[8]=sig(v.p);a[9]=sig(v.sl);a[10]=v.tm||0;a[13]=Math.round(100*v.mx);a[14]=v.mt}else{a[2]=b;if(a[10]>b)a[10]=b}}
      if(a[6]==='t'||a[14]>a[2]){let mx=a[13]>0&&a[14]<=a[2]?a[13]:null,mt=a[14];if(mx==null){mx=Math.max(a[7],0);mt=a[2];const ri=Math.abs(a[8]-a[9]);for(let t=a[1]+1;t<=a[2];t++){const x=M.get(t);if(!x)continue;const u=(a[3]>0?x.h-a[8]:a[8]-x.l)/ri,w=Math.round(100*(a[10]&&t>=a[10]?(a[6]==='c'?a[7]/300:a[7]/100)+.5*u:u));if(w>mx){mx=w;mt=t}}}a[13]=Math.max(a[7],mx);a[14]=mt}
      som(a,a[2],M,1)}}
  for(const x of H.lat){const d=x[0]<vif&&D.get(x[0]);if(d){x[1]=Math.round(x[1]+d[0]);x[2]=Math.max(0,x[2]+d[1])}}
  const reste=Object.keys(Q).reduce((s,q)=>s+Q[q].filter(x=>!fini.has(cle(x[0]))).length,0);H.L.sort((a,b)=>a[2]-b[2]);H.J={};for(const a of H.L){if(!a[12])continue;const j=paris(a[2]*MIN).j,c=H.J[j]||(H.J[j]=[0,0,0,0]);c[0]++;if(a[7]>0){c[1]++;c[2]+=a[7]}else c[3]+=a[7]}
  H.rq=reste?[...fini]:1;dit(`historique : ${n} heures de sortie bornées, ${rate} sans bougie, ${reste} au prochain passage`);fs.writeFileSync(f+'.tmp',JSON.stringify(H));fs.renameSync(f+'.tmp',f)}
