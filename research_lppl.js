  /* ===== 26 déc. 2026, étape 3 « Voir venir » : la bulle a une date de fin (loi de puissance log-périodique, Sornette et Filimonov) =====
     ln p(t) = A + (tc−t)^m · [B + C1·cos(w·ln(tc−t)) + C2·sin(w·ln(tc−t))]. Pour chaque fenêtre, on cherche tc, m, w ; A, B, C1, C2 se calculent directement.
     Une fenêtre ne compte que si elle passe les filtres publiés (Sornette et al., 2015). La confiance est la part des fenêtres qui les passent. Calcul pur : ni page, ni réseau. */
  const LPPL=(()=>{
    /* moindres carrés pour (tc,m,w) fixés ; T et Y : temps (en barres) et logarithme du prix, de i0 à i1 inclus */
    function lin(Y,i0,i1,tc,m,w,L,F){let n=i1-i0+1,sf=0,sg=0,sh=0,sy=0,ff=0,fg=0,fh=0,gg=0,gh=0,hh=0,fy=0,gy=0,hy=0,yy=0;
      for(let i=i0;i<=i1;i++){const l=L?L[i-i0]:Math.log(tc-i),f=F?F[i-i0]:Math.exp(m*l),a=w*l,g=f*Math.cos(a),h=f*Math.sin(a),y=Y[i];sf+=f;sg+=g;sh+=h;sy+=y;ff+=f*f;fg+=f*g;fh+=f*h;gg+=g*g;gh+=g*h;hh+=h*h;fy+=f*y;gy+=g*y;hy+=h*y;yy+=y*y}
      /* centrage : A s'élimine, il reste un système 3×3 symétrique */
      const F2=ff-sf*sf/n,FG=fg-sf*sg/n,FH=fh-sf*sh/n,G2=gg-sg*sg/n,GH=gh-sg*sh/n,H2=hh-sh*sh/n,Fy=fy-sf*sy/n,Gy=gy-sg*sy/n,Hy=hy-sh*sy/n,Y2=yy-sy*sy/n;
      const c11=G2*H2-GH*GH,c12=FH*GH-FG*H2,c13=FG*GH-FH*G2,d=F2*c11+FG*c12+FH*c13;if(!(Math.abs(d)>1e-18*Math.abs(F2*G2*H2)+1e-300))return null;
      const c22=F2*H2-FH*FH,c23=FG*FH-F2*GH,c33=F2*G2-FG*FG,B=(c11*Fy+c12*Gy+c13*Hy)/d,C1=(c12*Fy+c22*Gy+c23*Hy)/d,C2=(c13*Fy+c23*Gy+c33*Hy)/d,A=(sy-B*sf-C1*sg-C2*sh)/n;
      return {e:Math.max(0,Y2-B*Fy-C1*Gy-C2*Hy),A,B,C1,C2,v:Y2,n}}
    const MS=[.1,.2,.3,.4,.5,.6,.7,.8,.9],WS=[5,5.8,6.6,7.4,8.2,9,9.8,10.6,11.4,12.2,13,14];
    function fenetre(Y,i0,i1){const N=i1-i0,L=new Float64Array(N+1),F=new Float64Array(N+1);let b=null;
      const TC=[.6,1.5,3,5,8,12,17,23,30].map(x=>x*N/100).map(x=>Math.max(.5,x));
      for(const dt of TC){const tc=i1+dt;for(let i=0;i<=N;i++)L[i]=Math.log(tc-i0-i);for(const m of MS){for(let i=0;i<=N;i++)F[i]=Math.exp(m*L[i]);for(const w of WS){const r=lin(Y,i0,i1,tc,m,w,L,F);if(r&&(!b||r.e<b.e))b=Object.assign(r,{tc,m,w})}}}
      if(!b)return null;let st=N*.05,sm=.06,sw=.5;/* affinage : pas qui rétrécissent */for(let k=0;k<26;k++){let mieux=false;for(const [a,c,d] of [[st,0,0],[-st,0,0],[0,sm,0],[0,-sm,0],[0,0,sw],[0,0,-sw]]){const tc=b.tc+a,m=b.m+c,w=b.w+d;if(tc<i1+.35||tc>i1+.4*N||m<.02||m>1.2||w<2||w>20)continue;const r=lin(Y,i0,i1,tc,m,w);if(r&&r.e<b.e){b=Object.assign(r,{tc,m,w});mieux=true}}if(!mieux){st/=2;sm/=2;sw/=2;if(sm<1e-3)break}}
      const C=Math.hypot(b.C1,b.C2);b.D=C>0?b.m*Math.abs(b.B)/(b.w*C):99;b.O=b.w/Math.PI*Math.log((b.tc-i0)/(b.tc-i1));b.r2=b.v>0?1-b.e/b.v:0;b.err=Math.sqrt(b.e/(b.n-1));b.N=N;b.i0=i0;b.i1=i1;b.C=C;return b}
    /* les filtres publiés : bulle qui monte (B<0), oscillation assez marquée et assez nombreuse, date proche */
    const passe=b=>b&&b.B<0&&b.m>=.1&&b.m<=.9&&b.w>=6&&b.w<=13&&b.tc-b.i1<=.2*b.N&&b.D>=.5&&b.O>=2.5&&b.r2>=.7;
    const q=(a,p)=>{const s=a.slice().sort((x,y)=>x-y),k=(s.length-1)*p,i=Math.floor(k);return s[i]+(s[Math.min(s.length-1,i+1)]-s[i])*(k-i)};
    /* lecture complète à la barre i1 : fenêtres de 126 à 30 barres */
    function lis(Y,i1,o={}){const nmax=Math.min(o.max||126,i1),nmin=o.min||30,pas=o.pas||6,R=[];let nb=0;for(let N=nmax;N>=nmin;N-=pas){nb++;const b=fenetre(Y,i1-N,i1);if(passe(b))R.push(b)}
      if(!nb)return null;const z={conf:R.length/nb,nb,n:R.length};if(R.length){const T=R.map(b=>b.tc-i1);z.tc=q(T,.5);z.t0=q(T,.2);z.t1=q(T,.8);z.w=q(R.map(b=>b.w),.5);R.sort((a,b)=>b.r2-a.r2);z.b=R[0]}return z}
    /* valeur de la courbe ajustée, et ses creux : minima locaux de l'ajustement, espacés de plus en plus serré */
    const val=(b,t)=>{const l=Math.log(Math.max(1e-6,b.tc-t)),f=Math.exp(b.m*l);return b.A+f*(b.B+b.C1*Math.cos(b.w*l)+b.C2*Math.sin(b.w*l))};
    function creux(b){const ph=Math.atan2(b.C2,b.C1),K=[];/* C·cos(w·l−ph) minimal quand w·l−ph = π (mod 2π) */const l0=Math.log(b.tc-b.i0),l1=Math.log(Math.max(.3,b.tc-b.i1));let k=Math.floor((b.w*l0-ph-Math.PI)/(2*Math.PI));for(;k>-200;k--){const l=(ph+Math.PI+2*Math.PI*k)/b.w;if(l>l0)continue;if(l<l1)break;K.push(b.tc-Math.exp(l))}return K}
    return {lin,fenetre,passe,lis,val,creux}
  })();
