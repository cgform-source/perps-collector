// EYE : deux fichiers pour le portefeuille et les choix du dashboard. Ils ne changent rien aux trades, au total ni à l'apprentissage.
// suivis.json : où en était le prix de chaque trade à chaque passage (en % depuis l'entrée, dans le sens du trade). Sert à la courbe du wallet, latent compris.
// choix.json : le même trade avec d'autres stops et d'autres sorties, minute par minute. Sert au choix « Stop » et « Sortie ».
import fs from 'node:fs'; import path from 'node:path'; import {MIN,MS,CHX} from './eye.mjs';
const JO=864e5,GARDE=7*JO,C1='!#$%&()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[]^_`abcdefghijklmnopqrstuvwxyz{|}~',N1=C1.length,NM=N1*N1-1,m=u=>Math.round(u/MIN);
const c2=n=>{n=Math.max(0,Math.min(NM,Math.round(n)));return C1[Math.floor(n/N1)]+C1[n%N1]},pc=x=>c2(x*100+2000)/* de −20 % à +62 %, au centième */,lisF=f=>{try{return JSON.parse(fs.readFileSync(f,'utf8'))}catch(e){return null}},ecrit=(f,o)=>{fs.writeFileSync(f+'.tmp',JSON.stringify(o));fs.renameSync(f+'.tmp',f)};
const id=a=>`${a[0]}|${a[1]}|${a[3]}|${a[5]}`;
export function suivis(E,T,dos,pre=''){const f=path.join(dos,pre+'suivis.json'),H=lisF(path.join(dos,pre+'histo.json')),t=m(T);let S=lisF(f);
  /* la première fois : les trades finis depuis le lancement, refaits avec les bougies de 15 min gardées, toutes les demi-heures */
  if(!S||S.v!==1){S={v:1,T:0,P:[],L:{}};const d0=Math.max(m(E.depart),t-GARDE/MIN);for(let x=Math.ceil(d0/30)*30;x<t;x+=30)S.P.push(x);const px=(b,x)=>{let a=0,z=b.length-1,r=0;while(a<=z){const k=(a+z)>>1;if(m(b[k].t+MS)<=x){r=b[k].c;a=k+1}else z=k-1}return r},pose=(q,d,fin,s,p,k)=>{const b=(E.A[q]||{}).b||[];if(!b.length||!(p>0))return;const i=S.P.findIndex(x=>x>=d);if(i<0||S.P[i]>fin)return;let o='';for(let j=i;j<S.P.length&&S.P[j]<=fin;j++){const y=px(b,S.P[j]);o+=pc(y>0?s*(y/p-1)*100:0)}if(o)S.L[k]=[S.P[i],o]};
    if(H&&H.L)for(const a of H.L)if(a[12]&&a[8]>1e-12&&a[9])pose(a[0],a[1],a[2],a[3],a[8],id(a));for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es&&!S.L[ev.id])pose(q,m(ev.t),1e12,ev.s,ev.p,ev.id)}
  if(S.P[S.P.length-1]>=t)S.P=S.P.filter(x=>x<t);const av=S.P[S.P.length-1];S.P.push(t);
  for(const q in E.A){const X=E.A[q],y=X.cur?X.cur.c:X.b&&X.b.length?X.b[X.b.length-1].c:0;if(!(y>0))continue;for(const ev of X.ev||[]){if(ev.es||T-ev.t>JO+36e5)continue;const v=pc(ev.s*(y/ev.p-1)*100),o=S.L[ev.id];if(!o){if(m(ev.t)<=t)S.L[ev.id]=[t,v];continue}/* un trou (un passage sans ce trade) : la dernière valeur est répétée */const i=S.P.indexOf(o[0]),n=S.P.length-1-i;if(i<0)continue;while(o[1].length<2*n)o[1]+=o[1].slice(-2);o[1]=o[1].slice(0,2*n)+v}}
  const li=t-GARDE/MIN;S.P=S.P.filter(x=>x>=li);for(const k in S.L)if(S.L[k][0]<li)delete S.L[k];S.T=T;ecrit(f,S);return S}
export function choix(E,T,dos,pre=''){const f=path.join(dos,pre+'choix.json');let S=lisF(f);const cx=CHX.map(c=>c.join(''));/* des choix ajoutés à la suite : ce qui est déjà mesuré reste */const suite=S&&S.v===1&&Array.isArray(S.X)&&S.X.length<cx.length&&S.X.every((x,i)=>x===cx[i]);if(suite)S.X=cx;if(!S||S.v!==1||String(S.X)!==String(cx))S={v:1,T:0,X:cx,de:S?T:E.tpf||T,L:{}};
  /* par choix : résultat pour 100 $ risqués (+300), minutes jusqu'à la sortie, fin, minutes jusqu'au TP partiel */
  const met=(k,at,r,w,tm,tf)=>{let o='';for(let i=0;i<CHX.length&&r[i]!=null&&w[i];i++)o+=c2(100*r[i]+300)+c2(tf[i])+w[i]+c2(tm[i]);S.L[k]=[at,o]};
  for(const q in E.A)for(const ev of E.A[q].ev||[])if(!ev.es&&ev.Z){const d=x=>x?Math.max(1,m(x)-m(ev.t)):0;met(ev.id,+(ev.at/ev.p*100).toPrecision(4),ev.Z.r,ev.Z.w,ev.Z.tm.map(d),ev.Z.tf.map(d))}
  for(const o of E.frais||[])if(o.Z)met(`${o.q}|${m(o.t)}|${o.s}|${o.n}`,o.at,o.Z,o.ZW,o.Zm,o.Zf);
  const li=m(T)-GARDE/MIN;for(const k in S.L)if(+k.split('|').slice(-3)[0]<li)delete S.L[k];S.T=T;ecrit(f,S);return S}
