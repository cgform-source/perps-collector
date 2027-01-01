// Le deuxième calcul, côté trades : chaque trade fini est refait par un autre programme, à partir des seules bougies d'une minute, puis comparé à ce qui a été écrit. Rien n'est repris du moteur, à part la ligne du trade.
// Une ligne : [token, minute d'entrée, minute de sortie, sens, figure, version, lettre de sortie, résultat en % du risque, entrée, stop, minute du TP partiel, sens de la figure, pris, au mieux, …, 25 part de la mise, …, 28 lignes et TP (4 : TP partiel, 5 : TP final)]
// Lettres : s stop · b revenu à l'entrée avant tout TP · e moitié puis entrée · c TP final · r stop remonté, le marché tournait · t temps écoulé
export const RAISON={e:'le prix d’entrée n’a pas été touché',a:'la sortie aurait dû arriver plus tôt',m:'la sortie n’a pas été touchée à cette minute',l:'pas la même sortie',g:'pas le même résultat',b:'bougies manquantes',x:'trade illisible',d:'perte au stop plus grande que prévu'};
const MIN=6e4,{max,min,abs}=Math;
/* le trade refait, minute par minute. e : petite marge sur les seuils, pour l'arrondi des prix écrits */
export function refais(a,K,e=0){const s=a[3],P=s*a[8],st=s*a[9],ri=P-st,Z=a[28]||[],t1=Z[4]?s*Z[4]:null,t2=Z[5]?s*Z[5]:null,m=abs(a[8])*e;if(!(ri>0)||t2==null)return null;let gain=0,reste=1,demi=0,mieux=P,tm=0,top=0;
  for(const k of K){const t=k.t/MIN,bas=s>0?k.l:-k.h,haut=s>0?k.h:-k.l,o=s*k.o,premiere=t===a[1];const sl=demi?P:mieux-P>=ri*(1-1e-9)?P:st,w=demi?'e':sl===P?'b':'s';
    if(bas<=sl+m){const px=premiere?sl:min(sl,o);gain+=reste*(px-P)/ri;return {w,t,r:100*gain,tm,mieux:100*max(top,gain)}}
    if(premiere){top=max(top,(haut-P)/ri);continue}
    if(!demi&&t1!=null&&haut>=t1-m){gain+=.5*(t1-P)/ri;reste=.5;demi=1;tm=t}
    if(haut>=t2-m){gain+=reste*(t2-P)/ri;return {w:'c',t,r:100*gain,tm,mieux:100*max(top,gain)}}
    top=max(top,gain+reste*(haut-P)/ri);mieux=max(mieux,haut);if(a[6]==='t'&&t===a[2]){gain+=reste*(s*k.c-P)/ri;return {w:'t',t,r:100*gain,tm,mieux:100*top}}}
  return {w:'',t:0,r:100*(gain+(K.length?reste*(s*K[K.length-1].c-P)/ri:0)),tm,mieux:100*top}}
/* le verdict : '' tout est juste, sinon une lettre de RAISON. K : bougies d'une minute, de l'entrée à la sortie comprises */
export function juge(a,K,{perte=null,mise=400}={}){const s=a[3];if(!(a[8]>0)||!(a[9]>0)||!(a[2]>=a[1])||!(s*(a[8]-a[9])>0)||!a[28]||!a[28][5])return 'x';
  const J=K.filter(k=>k.t/MIN>=a[1]&&k.t/MIN<=a[2]).sort((x,y)=>x.t-y.t);if(!J.length||J[0].t/MIN!==a[1]||J[J.length-1].t/MIN<a[2]-1||J.length<(a[2]-a[1]+1)*.97)return 'b';
  if(perte!=null&&mise*(a[25]??1)*abs(a[8]-a[9])/a[8]>perte*1.01)return 'd';
  /* le prix d'entrée est dans la bougie d'entrée */if(a[8]>J[0].h*1.000002||a[8]<J[0].l*.999998)return 'e';
  const P=s*a[8],ri=P-s*a[9];let pire='l';for(const e of [0,3e-7,-3e-7]){if(a[6]==='r'){/* le marché tournait : le stop est remonté à mi-chemin entre l'entrée et la dernière clôture en gain. D'abord, rien d'autre ne devait fermer le trade avant cette minute-là */const r0=refais({...a,6:'-'},J.filter(k=>k.t/MIN<a[2]),e),F=J[J.length-1];if(!r0)return 'x';if(r0.w)return 'a';if(F.t/MIN!==a[2])return 'b';
      /* puis : une clôture de bougie de 5 minutes, en gain, dont la moitié du gain donne un stop touché à cette minute et le résultat écrit. La minute ouvre déjà plus bas que le stop ? Il part au prix d'ouverture */const dj=r0.tm?.5*(s*a[28][4]-P)/ri:0,re=r0.tm?.5:1,bas=s>0?F.l:-F.h,o=s*F.o;let ok=0;for(const k of J){if((k.t/MIN+1)%5||k.t/MIN>=a[2])continue;const c=s*k.c;if(!(c>P))continue;const y=P+.5*(c-P);if(bas<=y+1e-9*Math.abs(P)&&abs(100*(dj+re*(min(y,o)-P)/ri)-a[7])<=1){ok=1;break}}return ok?'':'g'}
    const r=refais(a,J,e);if(!r)return 'x';if(!r.w){pire='m';continue}if(r.t<a[2]){pire='a';continue}if(r.w!==a[6]){pire='l';continue}if(abs(r.r-a[7])>1){pire='g';continue}if(a[10]&&r.tm&&abs(r.tm-a[10])>1){pire='l';continue}return ''}
  return pire}
/* les règles que tout trade doit suivre, recomptées sur la liste : places prises ensemble, du même côté, et heure de l'ouverture US */
const NY=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hour:'2-digit',minute:'2-digit',hourCycle:'h23',weekday:'short'});
export function ouvertureUS(m){const o={};NY.formatToParts(new Date(m*MIN)).forEach(p=>o[p.type]=p.value);if(o.weekday==='Sat'||o.weekday==='Sun')return false;const x=+o.hour*60+ +o.minute-570;return x>=-15&&x<30}
export function regles(L,O=[]){/* L : trades finis et pris ; O : ouverts [token, entrée, 0, sens] */const T=L.concat(O).map(a=>[a[0],a[1],a[2]||1/0,a[3]]),R={places:0,cote:0,heure:0,double:0};for(const a of T){const E=T.filter(b=>b[1]<=a[1]&&b[2]>a[1]);R.places=max(R.places,E.length);R.cote=max(R.cote,E.filter(b=>b[3]===a[3]).length);if(E.filter(b=>b[0]===a[0]).length>1)R.double++;if(ouvertureUS(a[1]))R.heure++}return R}
