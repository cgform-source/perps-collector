// EYE : un passage (lancé par la tâche GitHub « eye.yml »). node eye_passage.mjs <dossier>
import {passage,guichet,MIN} from './eye.mjs'; import {nuit} from './eye_nuit.mjs'; import {noteur} from './eye_note.mjs'; import {suivis,choix} from './eye_suivi.mjs'; import {chance} from './eye_mesures.mjs'; import {lit as litR} from './eye_regl.mjs';
/* les autres yeux sont un plus : s'ils ne se chargent pas, le passage se fait sans eux */let yeux=null,opt=null,v2=null,v3=null;try{yeux=(await import('./eye_yeux.mjs')).yeux}catch(e){console.log('autres yeux absents : '+e.message)}
/* OPT aussi */try{opt=await import('./eye_opt.mjs')}catch(e){console.log('OPT absent : '+e.message)}
/* le deuxième moteur aussi */try{v2=(await import('./eye_v2.mjs')).v2}catch(e){console.log('EYE V2 absent : '+e.message)}
/* le troisième aussi */try{v3=(await import('./eye_v3.mjs')).v3}catch(e){console.log('EYE V3 absent : '+e.message)}
/* l'historique d'avant le 28 déc. au soir, réparé une seule fois (eye_repare.mjs) */const dos=process.argv[2]||'eye',hl=guichet();try{await (await import('./eye_repare.mjs')).repare({dos,hl});await (await import('./eye_repare.mjs')).borne({dos,hl})}catch(e){console.log('réparation : '+e.message)}
await passage({hl,T:Math.floor((Date.now()-8e3)/MIN)*MIN,dos,nuit,yeux,noteur,chance,opt,moteur2:v2,moteur3:v3,regl:()=>litR('https://lqefewiwrecdjommktgm.supabase.co/rest/v1/eye_prefs?id=eq.analyserxxx&select=r,updated_at','sb_publishable_IMMxd7lqThb0elf0Z2JwNQ_3Da4tdWq'),apres:(...a)=>{suivis(...a);choix(...a)}});
