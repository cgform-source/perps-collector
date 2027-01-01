// Le contrôle, lancé après chaque passage d'EYE, une fois ses résultats publiés : node controle.mjs <dossier>. Il ne change rien à EYE, il relit derrière lui. Une panne ici n'arrête rien.
// 1. La ronde : les figures de tous les tokens, relues par un autre programme (ctl_fig.mjs), et leurs bougies.
// 2. Le deuxième calcul : chaque trade fini refait à partir des bougies d'une minute (ctl_trades.mjs), et les règles recomptées (places, côté, heure de l'ouverture US).
// 4. Le bilan des trois versions, à trente trades finis chacune (ctl_bilan.mjs).
// 3. L'examen : cent graphiques fabriqués, une note par version de la détection (ctl_examen.mjs). Repassé seulement quand la détection change.
import fs from 'node:fs'; import path from 'node:path';
import {lisB,guichet,VUE,UNITE} from './eye.mjs'; import {rotForme} from './eye_calc.mjs'; import {verifie,DEUX} from './ctl_fig.mjs'; import {juge,regles} from './ctl_trades.mjs'; import {examen,empreinte} from './ctl_examen.mjs'; import {bilan} from './ctl_bilan.mjs';
const MIN=6e4,MS=UNITE*MIN,JO=1440;
/* ---------- la ronde ---------- */
export function ronde(B,T,V=null){const L=[],K=[];let n=0,f=0;const t0=Date.now(),frais=Math.max(...Object.values(B).map(b=>b.length?b[b.length-1].t:0));
  const ech={};for(const q in B)ech[q]=B[q].slice(-288).reduce((s,k)=>s+(k.v||0)*k.c,0);const tri=Object.values(ech).sort((a,b)=>a-b),milieu=tri[Math.floor(tri.length*.5)]||0;
  for(const q in B){const b=B[q];if(b.length<120)continue;n++;
    /* les bougies d'abord : dans l'ordre, sans trou ni doublon sur la partie affichée, et pas arrêtées */const A=b.slice(-VUE);let tr=0,db=0,fx=0;for(let i=0;i<A.length;i++){const k=A[i];if(!(k.h>=Math.max(k.o,k.c)*(1-1e-9)&&k.l<=Math.min(k.o,k.c)*(1+1e-9)&&k.l>0))fx++;if(i){const d=(k.t-A[i-1].t)/MS;if(d<=0)db++;else if(d>1)tr+=d-1}}
    /* un marché où personne ne trade n'a pas de bougie à chaque fois (jour férié, petit marché) : des trous et du retard ne comptent que pour la moitié la plus échangée, et seulement s'il avait presque toutes ses bougies sur la journée */const ar=(frais-A[A.length-1].t)/MIN,J=A.filter(k=>k.t>A[A.length-1].t-288*MS).length,vif=J>280&&ech[q]>=milieu;if(fx||db)K.push([q,'f',fx+db]);else if(vif&&tr>A.length*.1)K.push([q,'t',tr]);else if(vif&&ar>45)K.push([q,'a',Math.round(ar)]);
    let r=null;try{r=rotForme(A)}catch(e){L.push([q,'','x',0]);continue}for(const p of r.form){if(!DEUX[p.fam])continue;f++;const v=verifie(p,r.b);for(const e of v.R)L.push([q,p.key,e,v.n])}}
  return {t:T,n,f,L:L.slice(0,40),k:L.length,K:K.slice(0,40),kb:K.length,ms:Date.now()-t0}}
/* ---------- les trades ---------- */
const lis=(d,f)=>{try{return JSON.parse(fs.readFileSync(path.join(d,f),'utf8'))}catch(e){return null}},listes=dos=>{const W=lis(dos,'v2_histo.json'),H=lis(dos,'v3_histo.json');return {V1:W&&W.L1||[],V2:(W&&W.L||[]).filter(a=>a[12]),V3:(H&&H.L||[]).filter(a=>a[12])}};
/* la façon de juger : changée, on rejuge ce qui était « à revoir » */export const JUGE=2;
export async function trades({dos,hl,T,av={},jv=JUGE,max=30,now=Date.now,limite=6e4}){const O2=lis(dos,'v2.json'),O3=lis(dos,'v3.json'),S=listes(dos),vu=Object.fromEntries(Object.entries(av).filter(([,r])=>jv===JUGE||r===''||r==='-')),t0=now(),id=(v,a)=>`${v}|${a[0]}|${a[1]}|${a[3]}`,bon=new Set(),F=[];
  for(const v in S)for(const a of S[v]){const i=id(v,a);bon.add(i);/* déjà jugé ; bougies manquantes : on réessaie, tant qu'elles existent encore */if(vu[i]===undefined||vu[i]==='b'&&T-a[2]<3*JO)F.push([v,a,i])}
  for(const i in vu)if(!bon.has(i))delete vu[i];
  F.sort((x,y)=>y[1][2]-x[1][2]);let n=0;for(const [v,a,i] of F){/* les bougies d'une minute ne remontent qu'à trois jours et demi */if(T-a[1]>3.4*JO){if(vu[i]===undefined)vu[i]='-';continue}if(n>=max||now()-t0>limite)break;n++;
    try{const r=await hl({type:'candleSnapshot',req:{coin:a[0],interval:'1m',startTime:a[1]*MIN,endTime:a[2]*MIN}},20+Math.ceil((a[2]-a[1]+1)/60)),K=(r||[]).map(k=>({t:k.t,o:+k.o,h:+k.h,l:+k.l,c:+k.c}));vu[i]=juge(a,K,{perte:v==='V3'?2:null})}catch(e){if(e.message==='429')break;vu[i]='b'}}
  const R={};for(const v in S){const c={n:S[v].length,ok:0,at:0,vx:0,L:[]};for(const a of S[v]){const r=vu[id(v,a)];if(r==='')c.ok++;/* trop vieux : ses bougies d'une minute n'existaient déjà plus */else if(r==='-'||r==='b'&&T-a[2]>=3*JO)c.vx++;else if(r===undefined||r==='b')c.at++;else c.L.push([a[0],a[1],a[2],a[6],a[7],r])}c.L=c.L.slice(-20);const o=v==='V3'?O3:v==='V2'?O2:null;c.rg=regles(S[v],((o&&o.O)||[]).filter(x=>x.pr).map(x=>[x.q,Math.round(x.t/MIN),0,x.s]));R[v]=c}
  return {t:T,lus:n,R,vu,jv:JUGE}}
/* ---------- le tout ---------- */
export async function controle({dos,hl=guichet(),T=Math.floor(Date.now()/MIN),calc='eye_calc.mjs',dit=console.log,max=30}){const f=path.join(dos,'controle.json'),av=lis(dos,'controle.json')||{},N={v:1,t:T,r:av.r||null,h:av.h||[],c:av.c||null,x:av.x||[],b:av.b||null,cp:(c=>c&&typeof c.j==='string'&&+c.n>0?[c.j,+c.n]:av.cp||null)(lis(dos,'copies.json')),er:{}};
  try{const r=ronde(lisB(path.join(dos,'bougies.bin')),T);if(r.n<20)throw new Error('trop peu de bougies : '+r.n);N.r=r;N.h=N.h.concat([[T,r.n,r.f,r.k,r.kb]]).filter(a=>T-a[0]<7*JO).slice(-340);dit(`ronde : ${r.n} tokens, ${r.f} figures, ${r.k} à revoir, bougies ${r.kb} à revoir, ${r.ms} ms`)}catch(e){N.er.r=String(e.message).slice(0,80);dit('ronde : '+e.message)}
  try{const c=await trades({dos,hl,T,av:(av.c&&av.c.vu)||{},jv:(av.c&&av.c.jv)||0,max});N.c=c;dit('trades refaits : '+Object.entries(c.R).map(([v,z])=>`${v} ${z.ok} justes sur ${z.n}, ${z.L.length} à revoir, ${z.at} à faire, ${z.vx} trop vieux`).join(' · '))}catch(e){N.er.c=String(e.message).slice(0,80);dit('trades : '+e.message)}
  try{const h=empreinte(calc);if(!N.x.length||N.x[N.x.length-1].h!==h||N.x[N.x.length-1].g!==GEN){const e=examen(rotForme);N.x=N.x.filter(x=>x.g===GEN&&x.h!==h).concat([{h,g:GEN,t:T,...e}]).slice(-12);dit(`examen : ${e.ok} sur ${e.n}`)}}catch(e){N.er.x=String(e.message).slice(0,80);dit('examen : '+e.message)}
  try{N.b=bilan(listes(dos),T);dit('bilan : '+Object.entries(N.b.V).map(([v,z])=>`${v} ${z.t} finis`).join(', '))}catch(e){N.er.b=String(e.message).slice(0,80);dit('bilan : '+e.message)}
  fs.writeFileSync(f+'.tmp',JSON.stringify(N));fs.renameSync(f+'.tmp',f);return N}
/* le numéro des graphiques de l'examen : à changer si on change le fabricant, les notes d'avant ne se compareraient plus */const GEN=1;
if(process.argv[1]&&/controle\.mjs$/.test(process.argv[1]))await controle({dos:process.argv[2]||'eye'});
