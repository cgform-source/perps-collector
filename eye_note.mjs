// EYE : une note de 0 à 100 pour chaque trade, fixée à son entrée et jamais changée ensuite.
// La question posée : dans ce décor-là, les trades déjà finis gagnaient-ils ? 50 = un trade ordinaire, 90 = mieux que neuf trades sur dix.
// Elle est refaite à chaque passage avec les trades finis entre-temps ; un trade n'est donc jamais noté avec sa propre fin. Sa preuve : les résultats par tranche de note, dans les notes d'EYE.
import {CAL} from './eye.mjs'; import {res} from './eye_nuit.mjs';
const FIG=['tri_a','tri_d','bis_a','bis_d','drp_h','drp_b','canal'],DEMI=14*864e5,MINI=120,MAXN=6000,b=(x,a,z)=>Math.max(a,Math.min(z,x)),k=x=>x==null||!isFinite(x)?null:x;
const F=[...FIG.map(f=>[o=>o.k===f?1:0,1500]),...FIG.map(f=>[o=>o.k===f?o.s:0,1500]),
  /* le marché : combien de tokens montent, dans le sens du trade, et est-ce en train de tourner ? */
  [o=>o.am==null?null:(o.am-50)*o.s,500],[o=>o.ac==null?null:(o.ac-50)*o.s,500],[o=>o.da==null?null:o.da*o.s,500],[o=>o.j1?1:0,500],[o=>o.n>1?1:0,500],[o=>o.n>2?1:0,500],
  /* l'arrivée sur la ligne, la solidité et l'âge de la figure */
  [o=>k(o.m1)==null?null:b(o.m1,-5,5),500],[o=>k(o.m4)==null?null:b(o.m4,-8,8),500],[o=>Math.min(6,o.nt||0),500],[o=>Math.min(6,o.nu||0),500],[o=>Math.log1p(o.ag||60),500],[o=>k(o.pe)==null?null:b(o.pe,-6,6),500],[o=>o.vr>0?b(Math.log(o.vr),-2,2):null,500],[o=>k(o.av),500],[o=>o.h>0?Math.log(b(o.h,.3,30)):null,500],
  /* le stop, la distance du TP comparée au stop, l'argent échangé, le RSI, le sens annoncé */
  [o=>o.r&&o.r[1]>0?Math.log(b(o.r[1],.2,20)):null,500],[o=>{const x=o.c0!=null&&o.r?o.c0/o.r[1]:o.rp&&o.h?o.h/o.rp[1]:null;return x>0?Math.log(b(x,.1,40)):null},500],[o=>k(o.lv),500],[o=>o.rs==null?null:(50-o.rs)*o.s,500],[o=>Math.sign((o.fs||0)*o.s),500],[o=>o.yx==null?null:o.yx?1:0,1000],
  /* ce que disent les calques */
  ...CAL.map((c,i)=>[o=>{const v=o.V&&o.V[i];return v==='+'?o.s:v==='-'?-o.s:0},2000]),[o=>o.q.includes(':')?1:0,500]];
export const NF=F.length;
const lis=o=>F.map(f=>f[0](o)),r5=x=>+(+x).toPrecision(5);
/* moindres carrés avec un frein sur chaque mesure : peu de trades, peu de confiance. A : matrice symétrique, B : second membre */
function resout(A,B){const n=B.length,L=A.map(l=>l.slice()),y=B.slice();for(let i=0;i<n;i++){for(let j=i;j<n;j++){let v=L[j][i];for(let q=0;q<i;q++)v-=L[i][q]*L[j][q];if(j===i){if(!(v>1e-12))return null;L[i][i]=Math.sqrt(v)}else L[j][i]=v/L[i][i]}}for(let i=0;i<n;i++){let v=y[i];for(let q=0;q<i;q++)v-=L[i][q]*y[q];y[i]=v/L[i][i]}for(let i=n-1;i>=0;i--){let v=y[i];for(let q=i+1;q<n;q++)v-=L[q][i]*y[q];y[i]=v/L[i][i]}return y}
/* L : les trades finis. Ce qu'ils ont donné est ramené entre −1 et +3 : un seul énorme gagnant ne doit pas décider de tout */
export function apprendNote(E,T,L){const X=[],Y=[],W=[];for(const o of L.slice(-MAXN)){const r=res(E.champ,o);if(r==null)continue;X.push(lis(o));Y.push(b(r,-1,3));W.push(Math.pow(2,-(T-o.t)/DEMI))}const N=X.length;if(N<MINI)return E.no||null;
  const m=Array(NF).fill(0),s=Array(NF).fill(0),w=Array(NF).fill(0);let sw=0,yb=0;for(let i=0;i<N;i++){sw+=W[i];yb+=W[i]*Y[i];for(let j=0;j<NF;j++)if(X[i][j]!=null){w[j]+=W[i];m[j]+=W[i]*X[i][j]}}yb/=sw;for(let j=0;j<NF;j++)m[j]=w[j]>0?m[j]/w[j]:0;for(let i=0;i<N;i++)for(let j=0;j<NF;j++)if(X[i][j]!=null)s[j]+=W[i]*(X[i][j]-m[j])**2;for(let j=0;j<NF;j++)s[j]=w[j]>0?Math.sqrt(s[j]/w[j]):0;
  const Z=X.map(x=>x.map((v,j)=>v==null||!(s[j]>1e-6)?0:(v-m[j])/s[j])),A=Array.from({length:NF},()=>Array(NF).fill(0)),B=Array(NF).fill(0);for(let i=0;i<N;i++){const z=Z[i],p=W[i];for(let j=0;j<NF;j++){const u=p*z[j];if(!u)continue;B[j]+=u*(Y[i]-yb);const l=A[j];for(let q=0;q<=j;q++)l[q]+=u*z[q]}}for(let j=0;j<NF;j++){A[j][j]+=F[j][1];for(let q=0;q<j;q++)A[q][j]=A[j][q]}
  const c=resout(A,B);if(!c)return E.no||null;const P=Z.map(z=>z.reduce((a,v,j)=>a+v*c[j],0)).sort((a,z)=>a-z),q=[];for(let i=0;i<=100;i++)q.push(r5(P[Math.min(N-1,Math.round(i/100*(N-1)))]));return E.no={t:T,n:N,m:m.map(r5),s:s.map(r5),c:c.map(r5),q}}
/* la note d'un trade : sa place parmi les trades déjà finis */
export function noteur(E){const M=E.no;if(!M||!M.q||M.c.length!==NF)return null;return o=>{const x=lis(o);let p=0;for(let j=0;j<NF;j++)if(x[j]!=null&&M.s[j]>1e-6)p+=M.c[j]*(x[j]-M.m[j])/M.s[j];let a=0,z=100;while(a<z){const g=(a+z)>>1;if(M.q[g]<p)a=g+1;else z=g}return a}}
/* la preuve : ce que donnent les trades de chaque tranche de note. Seulement ceux notés à leur entrée */
export const TRN=[[0,20],[20,40],[40,60],[60,80],[80,101]];
