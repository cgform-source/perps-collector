// EYE : les réglages des figures choisis dans la page (Règles, Les figures). Lus au début de chaque passage ; en cas de panne, les derniers connus restent. Sans aucun réglage, rien ne change.
// c : le contact où chaque moteur entre, figure par figure · to : 1, il entre aussi quand le prix s'arrête juste avant la ligne (deuxième et troisième moteurs) · o : les figures décochées. Tout est réglé moteur par moteur
const D23={can_a:5,can_d:5,ran:5,tri_a:5,tri_d:5,sym:6,bis_a:6,bis_d:6,drp_h:3,drp_b:3};
/* ce que chacun fait sans réglage */export const DEF={1:{can_a:4,can_d:4,ran:4,tri_a:6,tri_d:6,sym:6,bis_a:6,bis_d:6,drp_h:2,drp_b:2},2:D23,3:D23},
/* ce qui peut se choisir. Le premier est la référence : il peut seulement attendre plus longtemps qu'aujourd'hui */CHOIX={can_a:[3,6],can_d:[3,6],ran:[3,6],tri_a:[3,6],tri_d:[3,6],sym:[6,7],bis_a:[5,7],bis_d:[5,7],drp_h:[2,4],drp_b:[2,4]},TOL=.05,MO=[1,2,3];
export const cle=(k,s)=>k==='canal'?s>0?'can_a':s<0?'can_d':'ran':D23[k]?k:String(k).startsWith('ran')?'ran':String(k).startsWith('sym')?'sym':k;
export function propre(r){const o={v:1,c:{1:{},2:{},3:{}},to:{2:0,3:0},o:{1:[],2:[],3:[]}};for(const m of MO){const C=r&&r.c&&r.c[m];if(C&&typeof C==='object')for(const k in D23){const v=Math.round(+C[k]);if(v>=Math.max(CHOIX[k][0],m===1?DEF[1][k]:0)&&v<=CHOIX[k][1]&&v!==DEF[m][k])o.c[m][k]=v}if(m>1&&r&&r.to&&r.to[m]===1)o.to[m]=1;const L=r&&r.o&&r.o[m];if(Array.isArray(L))o.o[m]=Object.keys(D23).filter(k=>L.includes(k))}return o}
const VIDE=propre(null);
/* les réglages en vigueur à cet instant : un changement compte à partir de la minute où il a été fait, jamais avant */
export const en=(E,t)=>{const g=E.rgl;return !g?VIDE:t>=g.u?g.r:g.av||VIDE},
  off=(E,m,k,s,t)=>en(E,t).o[m].includes(cle(k,s)),ct=(E,m,F,t)=>{const k=cle(F.key,F.s);return en(E,t).c[m][k]||DEF[m][k]||5},change=(E,m,F,t)=>!!en(E,t).c[m][cle(F.key,F.s)],tol=(E,m,t)=>en(E,t).to[m]?TOL:0,
  /* la minute du dernier changement en vigueur ; 0 : les réglages du départ */quand=(E,t)=>E.rgl&&t>=E.rgl.u?Math.round(E.rgl.u/6e4):0;
const drp=k=>/^drp/.test(k);
/* combien de contacts cette figure a déjà ; le trade se fera au suivant */export const nb=F=>F.nq?F.nq-1:(F.C||[]).length,
  /* choisi dans la page : pas avant ce contact. Pour un drapeau, on compte seulement ceux de la ligne où il entre */tot=(E,m,F,t)=>change(E,m,F,t)&&!drp(F.key)&&nb(F)+1<ct(E,m,F,t),
  /* combien de fois la ligne doit avoir tenu */n0=(E,m,F,t,d)=>!change(E,m,F,t)?d:drp(F.key)?ct(E,m,F,t)-1:ct(E,m,F,t)<5?1:d,
  /* la figure encore seulement possible : à partir de combien de contacts */pos=(E,m,F4,FB,t)=>F4&&F4.nq>=(change(E,m,F4,t)?Math.min(5,ct(E,m,F4,t)):5)?F4:FB&&ct(E,m,FB,t)===5?FB:null;
/* le rebond du troisième contact : la figure vient d'apparaître avec trois contacts ; de quel côté est le dernier, et le prix en est-il encore proche ? H : haut et bas de la figure à un instant */
export function rebond(E,m,z,F,t,c,[haut,bas],joue){if(!F||!change(E,m,F,t)||ct(E,m,F,t)!==3||drp(F.key)||nb(F)!==3||!(F.C||[]).length)return null;const d=F.C.reduce((a,b)=>b[0]>=a[0]?b:a),k=F.key+'|'+d[0];if(z.rk===k)return null;const U=haut(F,d[0]),B=bas(F,d[0]),s=Math.abs(d[1]-B)<Math.abs(d[1]-U)?1:-1,U1=haut(F,t),B1=bas(F,t),x=(c-B1)/(U1-B1);if(!(U1>B1)||!joue(F,s))return null;z.rk=k;const e=s>0?x:1-x;return e>0&&e<=.35?{F,s,t}:null}
/* un nouveau réglage : gardé avec son heure ; l'ancien sert encore pour les minutes d'avant, et tous restent notés */
export function recoit(E,x,T){if(!x||!x.r||!(x.u>0))return false;const r=propre(x.r),j=JSON.stringify(r),g=E.rgl,u=Math.min(x.u,T);if(g&&JSON.stringify(g.r)===j){g.lu=T;return false}if(!g&&j===JSON.stringify(VIDE)){return false}E.rgl={u:g&&u<=g.u?T:u,r,av:g?g.r:VIDE,lu:T};E.rglJ=(E.rglJ||[]).concat([[E.rgl.u,r]]).slice(-30);return true}
/* lecture : la petite table publique où la page écrit */
export async function lit(url,cle_,ms=8e3){const c=new AbortController(),z=setTimeout(()=>c.abort(),ms);try{const r=await fetch(url,{headers:{apikey:cle_},signal:c.signal});if(!r.ok)throw new Error(r.status);const j=await r.json();return j&&j[0]?{r:j[0].r,u:Date.parse(j[0].updated_at)}:null}finally{clearTimeout(z)}}
