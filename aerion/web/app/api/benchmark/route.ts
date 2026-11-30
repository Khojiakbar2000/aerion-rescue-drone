import { readFile } from 'node:fs/promises';
import path from 'node:path';
export async function GET() {
  try {
    const data = JSON.parse(await readFile((process.env.VERCEL?path.join(process.cwd(),'data','evaluation','visdrone_mot_val_160.json'):path.resolve(/* turbopackIgnore: true */ process.cwd(),'../evaluation/visdrone_mot_val_160.json')), 'utf8'));
    return Response.json(data);
  } catch { return Response.json({error:'Evaluation report unavailable'}, {status:503}); }
}
