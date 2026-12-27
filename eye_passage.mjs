// EYE : un passage (lancé par la tâche GitHub « eye.yml »). node eye_passage.mjs <dossier>
import {passage,guichet,MIN} from './eye.mjs'; import {nuit} from './eye_nuit.mjs';
await passage({hl:guichet(),T:Math.floor((Date.now()-8e3)/MIN)*MIN,dos:process.argv[2]||'eye',nuit});
