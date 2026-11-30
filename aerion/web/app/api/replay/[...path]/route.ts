import {readFile} from 'node:fs/promises';
import path from 'node:path';
export const dynamic='force-dynamic';
const data=path.join(process.cwd(),'data');
async function handle(request:Request,context:{params:Promise<{path:string[]}>}){
 const {path:parts}=await context.params;const route=parts[0]==='api'?parts.slice(1):parts;const read=request.method==='GET'||request.method==='HEAD';
 try{
  if(read&&route.join('/')==='health')return Response.json({status:'ready',model:false,video:true,video_name:'search.mp4',device:'saved replay',read_only:true,backend:'Published YOLO26n + ByteTrack replay'});
  if(read&&route.join('/')==='video')return Response.redirect(new URL('/replay/search.mp4',request.url));
  const manifest=JSON.parse(await readFile(path.join(data,'evidence.json'),'utf8')) as Record<string,{timestamp_s:number;filename:string}[]>;
  if(route[0]==='artifacts'&&route.length===2&&read){
   const exists=Object.values(manifest).flat().some(s=>s.filename===route[1]);
   return exists?Response.redirect(new URL(`/replay/evidence/${route[1]}`,request.url)):Response.json({detail:'Evidence not found'},{status:404});
  }
  if(route[0]==='runs'&&route.length===3&&Object.hasOwn(manifest,route[1])){
   if(route[2]==='report'&&read)return Response.json(JSON.parse(await readFile(path.join(data,'reports',`${route[1]}.json`),'utf8')));
   if(route[2]==='screenshot'&&request.method==='POST'){
    const timestamp=Number(new URL(request.url).searchParams.get('timestamp_s')||0);
    if(!Number.isFinite(timestamp))return Response.json({detail:'Invalid timestamp'},{status:400});
    const shot=manifest[route[1]].reduce((a,b)=>Math.abs(a.timestamp_s-timestamp)<Math.abs(b.timestamp_s-timestamp)?a:b);
    return Response.json({filename:shot.filename,url:`/api/artifacts/${shot.filename}`,timestamp_s:shot.timestamp_s,source:'Saved evidence from actual analysis'});
   }
  }
  if(request.method==='POST')return Response.json({detail:'This deployment replays saved results. Start the native FastAPI backend for uploads and new inference.'},{status:503});
  return Response.json({detail:'Replay resource not found'},{status:404});
 }catch{return Response.json({detail:'Published replay data unavailable'},{status:503})}
}
export {handle as GET,handle as POST};
