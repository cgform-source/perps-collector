// Le bilan des trois versions, à égalité : les trente premiers trades finis de chacune. Des comptes, rien d'autre : il ne change rien à EYE.
// Une ligne : voir ctl_trades.mjs. Colonne 29 (V3) : le chemin du prix sur les quatre heures d'avant, en %, dans le sens du trade quand il est positif.
const MISE=400,CIBLE=30,{abs,round,max,min}=Math,r2=x=>round(x*100)/100;
/* le résultat d'un trade, en dollars */export const dollars=a=>a[9]>0&&a[8]>0?a[7]/100*abs(a[8]-a[9])/a[8]*MISE*(a[25]??1):0;
const milieu=L=>{const s=L.slice().sort((x,y)=>x-y);return s.length?s[s.length>>1]:0};
export function compte(L){const D=L.map(dollars),g=D.reduce((a,b)=>a+b,0),G=D.filter(x=>x>0),P=D.filter(x=>x<=0);let cu=0,hx=0,ba=0,su=0,pi=0;for(const x of D){cu+=x;hx=max(hx,cu);ba=min(ba,cu-hx);if(x<=0){su++;pi=max(pi,su)}else su=0}
  return {n:L.length,w:G.length,g:r2(g),m:L.length?r2(g/L.length):0,gm:G.length?r2(G.reduce((a,b)=>a+b,0)/G.length):0,pm:P.length?r2(P.reduce((a,b)=>a+b,0)/P.length):0,ba:r2(ba),su:pi,du:round(milieu(L.map(a=>a[2]-a[1])))}}
/* A reste-t-elle devant B quand on retire des trades au hasard ? Deux mille tirages, toujours les mêmes */
export function solide(A,B,n=2000){let s=12345,k=0;const al=()=>(s=s*16807%2147483647)/2147483647,x=A.map(dollars),y=B.map(dollars);if(x.length<5||y.length<5)return null;for(let i=0;i<n;i++){let a=0,b=0;for(let j=0;j<x.length;j++)a+=x[Math.floor(al()*x.length)];for(let j=0;j<y.length;j++)b+=y[Math.floor(al()*y.length)];if(a/x.length>b/y.length)k++}return round(100*k/n)}
export function bilan(S,T,av=null){const V={},U={};for(const v in S){const L=S[v].slice().sort((a,b)=>a[2]-b[2]),q=L.slice(0,CIBLE);U[v]=q;const d=L.length?Math.min(...L.map(a=>a[1])):0,j=d?(T-d)/1440:0;V[v]={...compte(q),t:L.length,/* le jour prévu pour le trentième, à ce rythme */p:L.length>=CIBLE?L[CIBLE-1][2]:L.length>2&&j>.3?round(T+(CIBLE-L.length)*(T-d)/L.length):0}}
  const N=Object.keys(S),pret=N.every(v=>V[v].n>=CIBLE),R={c:CIBLE,ok:pret?1:0,V};
  /* le classement, et sa solidité : le premier contre chacun des autres */const O=N.slice().sort((a,b)=>V[b].m-V[a].m);R.o=O;if(N.every(v=>V[v].n>=10))R.so=O.slice(1).map(v=>[v,solide(U[O[0]],U[v])]);
  /* le sens du prix sur quatre heures, noté par la V3 sans effet : avec lui, contre lui */const H=(S.V3||[]).filter(a=>a[29]!=null),ave=H.filter(a=>a[29]>0),con=H.filter(a=>a[29]<=0);R.h4={a:compte(ave),c:compte(con),so:ave.length>4&&con.length>4?solide(ave,con):null};
  return R}
