// EYE : un passage (lancé par la tâche GitHub « eye.yml »). node eye_passage.mjs <dossier>
import {passage,guichet,MIN} from './eye.mjs'; import {nuit} from './eye_nuit.mjs'; import {noteur} from './eye_note.mjs'; import {suivis,choix} from './eye_suivi.mjs'; import {chance} from './eye_mesures.mjs';
/* les autres yeux sont un plus : s'ils ne se chargent pas, le passage se fait sans eux */let yeux=null,opt=null;try{yeux=(await import('./eye_yeux.mjs')).yeux}catch(e){console.log('autres yeux absents : '+e.message)}
/* OPT aussi */try{opt=await import('./eye_opt.mjs')}catch(e){console.log('OPT absent : '+e.message)}
await passage({hl:guichet(),T:Math.floor((Date.now()-8e3)/MIN)*MIN,dos:process.argv[2]||'eye',nuit,yeux,noteur,chance,opt,apres:(...a)=>{suivis(...a);choix(...a)}});
