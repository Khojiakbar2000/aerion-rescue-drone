import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
const file=new URL('../public/replay/search.mp4',import.meta.url);
const preview=JSON.parse(await readFile(new URL('../data/media/preview-runs.json',import.meta.url),'utf8'));
const hash=createHash('sha256').update(await readFile(file)).digest('hex');
if(hash!==preview.sha256)throw new Error('Published footage does not match the saved detection results');
console.log('Verified published source hash and saved detection results.');
