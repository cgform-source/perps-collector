// Le deuxième calcul, côté figures : un autre programme relit chaque figure que le graphique montrerait, sans rien reprendre de la détection.
// Il ne connaît que les bougies et ce qui serait dessiné (un nom, deux lignes, des points de contact). Il dit ce qui ne va pas ensemble.
// pt un point n'est pas sur une mèche · lg des corps de bougies dépassent la ligne · db le même contact compté deux fois · cx les deux lignes se sont déjà croisées · nm le nom ne va pas avec la pente des lignes
export const RAISON={pt:'un point est à côté de sa bougie',lg:'des bougies traversent une ligne',db:'un contact est compté deux fois',cx:'les deux lignes se sont déjà croisées',nm:'le nom ne va pas avec les lignes'};
const {abs,max,min,round}=Math;
/* la hauteur d'une bougie ordinaire : celle du milieu, sur les soixante dernières */
export const ordinaire=B=>{const h=B.slice(-60).map(b=>b.h-b.l).sort((a,b)=>a-b);return h[h.length>>1]||0};
/* ce qui serait dessiné, en vrais prix. f vaut 1 ou -1 : la détection lit certaines figures à l'envers */
export function dessin(p){const f=p.f||1,S=(p.fam==='drp'?(p.seg||[]).slice(1,3):(p.seg||[]).slice(0,2)).filter(r=>r&&r.length>3&&r.every(Number.isFinite));return {nom:p.key,fam:p.fam,L:S.map(r=>[[r[0],f*r[1]],[r[2],f*r[3]]]),C:(p.dot||[]).map(d=>[d[0],f*d[1]])}}
const val=(l,i)=>l[0][1]+(l[1][1]-l[0][1])/((l[1][0]-l[0][0])||1)*(i-l[0][0]);
/* le nom attendu d'après les pentes : ce qu'une ligne monte ou descend du premier au dernier contact, en part de la hauteur du départ */
const PENTE={tri_a:(h,b)=>abs(h)<.3&&b>.12,tri_d:(h,b)=>abs(b)<.3&&h<-.12,sym:(h,b)=>h<0&&b>0,bis_a:(h,b)=>h>0&&b>0&&b>h,bis_d:(h,b)=>h<0&&b<0&&h<b,ran:(h,b)=>abs(h)<.35&&abs(b)<.35};
/* seulement les figures à deux lignes : triangles, biseaux, drapeaux, canaux, ranges (celles qu'EYE peut jouer) */export const DEUX={tri:1,bis:1,drp:1,can:1,ran:1,sym:1};
export function verifie(p,B){const d=dessin(p),n=B.length,R=new Set(),moy=ordinaire(B);if(!DEUX[p.fam]||!(moy>0)||d.L.length<2)return {R:[],d,n:0};
  const C=d.C.filter(c=>c[0]>=0&&c[0]<=n-1).sort((a,b)=>a[0]-b[0]);if(!C.length)return {R:[],d,n:0};const a0=C[0][0],z0=C[C.length-1][0],mi=(a0+z0)/2,haut=val(d.L[0],mi)>=val(d.L[1],mi)?0:1,U=d.L[haut],D=d.L[1-haut],H=max(abs(val(U,a0)-val(D,a0)),abs(val(U,z0)-val(D,z0)));if(!(H>0))return {R:[],d,n:C.length};
  for(const [x,y] of C){let e=1/0;for(let j=max(0,round(x)-1);j<=min(n-1,round(x)+1);j++)e=min(e,abs(y-B[j].h),abs(y-B[j].l));if(e>max(.35*moy,.02*H)){R.add('pt');break}}
  for(const [l,s] of [[U,1],[D,-1]]){const K=C.filter(c=>abs(c[1]-val(l,c[0]))<=abs(c[1]-val(l===U?D:U,c[0])));
    for(let i=1;i<K.length;i++)if(K[i][0]-K[i-1][0]<3)R.add('db');
    if(K.length>1){let k=0;for(let i=K[0][0]+1;i<K[K.length-1][0];i++){const b=B[round(i)];if(!b)continue;const v=val(l,i);if(s*((s>0?max(b.o,b.c):min(b.o,b.c))-v)>max(.3*moy,.03*H))k++}if(k)R.add('lg')}}
  if(val(U,n-1)<=val(D,n-1)&&p.fam!=='ran'&&p.fam!=='can')R.add('cx');
  const g=abs(val(U,a0)-val(D,a0))||H,hu=(val(U,z0)-val(U,a0))/g,hd=(val(D,z0)-val(D,a0))/g,T=PENTE[d.fam==='sym'?'sym':d.fam==='ran'?'ran':d.nom];if(T&&!T(hu,hd))R.add('nm');
  return {R:[...R],d,n:C.length,hu,hd}}
