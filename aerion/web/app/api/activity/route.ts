import {readdir,readFile,stat} from 'node:fs/promises';
import path from 'node:path';
import {MissionRecord,summarizeActivity} from '../../../lib/mission-activity';
export const dynamic='force-dynamic';
export async function GET(){
 if(process.env.VERCEL){try{const records=JSON.parse(await readFile(path.join(process.cwd(),"data/activity-records.json"),"utf8"));return Response.json({...summarizeActivity(records),excludedRecords:0},{headers:{"Cache-Control":"no-store"}})}catch{return Response.json({error:"Published mission history unavailable"},{status:503})}}
 const directory=path.resolve(process.cwd(),'../artifacts');let names:string[];
 try{names=await readdir(directory)}catch(error){if((error as NodeJS.ErrnoException).code==='ENOENT')return Response.json({...summarizeActivity([]),excludedRecords:0},{headers:{'Cache-Control':'no-store'}});return Response.json({error:'Stored mission records could not be read'},{status:503})}
 const records:MissionRecord[]=[];let excludedRecords=0;
 // Read sequentially to keep memory bounded even as local mission history grows.
 for(const name of names.filter(n=>/^run-[a-zA-Z0-9_-]+\.json$/.test(n))){try{const file=path.join(directory,name);const meta=await stat(file);if(meta.size>32*1024*1024)throw Error('Oversized record');const run=JSON.parse(await readFile(file,'utf8'));if(typeof run.run_id!=='string'||name!==`run-${run.run_id}.json`||!['standard','enhanced'].includes(run.mode)||!Array.isArray(run.frames)||!Array.isArray(run.detections))throw Error('Invalid mission record');const explicit=run.completed_at||run.created_at||run.generated_at;const date=new Date(explicit||(meta.birthtimeMs>0?meta.birthtimeMs:meta.mtimeMs));if(!Number.isFinite(date.getTime()))throw Error('Invalid date');const tracks=new Set(run.detections.filter((d:{track_id?:unknown})=>typeof d.track_id==='number').map((d:{track_id:number})=>d.track_id));records.push({id:run.run_id,date:date.toISOString().slice(0,10),mode:run.mode,video:typeof run.video==='string'?run.video:'Recorded footage',candidates:tracks.size,dateSource:explicit?'mission timestamp':'file creation time'})}catch{excludedRecords++}}
 for(const name of names.filter(n=>/^image-[a-f0-9]{32}\.json$/.test(n))){try{const row=JSON.parse(await readFile(path.join(directory,name),'utf8'));if(!row.saved_to_mission)continue;if(!Array.isArray(row.detections)||!Number.isFinite(new Date(row.created_at).getTime()))throw Error('Invalid image record');records.push({id:row.image_id,date:row.created_at.slice(0,10),mode:row.mode,video:row.filename,candidates:row.detections.length,dateSource:'mission timestamp',kind:'image'})}catch{excludedRecords++}}
 return Response.json({...summarizeActivity(records),excludedRecords},{headers:{'Cache-Control':'no-store'}});
}
