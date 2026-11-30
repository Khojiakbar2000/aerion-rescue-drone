import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import path from 'node:path';
export async function GET() {
  try {
    const media=process.env.VERCEL?path.join(process.cwd(),'data','media'):path.resolve(/* turbopackIgnore: true */ process.cwd(),'../media');
    const result=JSON.parse(await readFile(path.join(media,'preview-runs.json'),'utf8'));
    const source=JSON.parse(await readFile(path.join(media,'footage-source.json'),'utf8'));
    const hash=process.env.VERCEL?source.sha256:createHash('sha256').update(await readFile(path.join(media,'search.mp4'))).digest('hex');
    if(hash!==result.sha256)return Response.json({error:'Source changed; run a new analysis'},{status:409});
    return Response.json({...result,source_fps:source.fps||15},{headers:{'Cache-Control':'no-store'}});
  } catch {return Response.json({error:'No saved analysis for this footage'},{status:404});}
}
