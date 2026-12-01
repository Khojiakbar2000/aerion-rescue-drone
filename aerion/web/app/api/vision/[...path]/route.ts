// One same-origin contract for browser uploads, history, and image artifacts.
export const runtime='nodejs';
export const dynamic='force-dynamic';
export const maxDuration=300;
async function proxy(request:Request,context:{params:Promise<{path:string[]}>}){
 const {path}=await context.params;
 const route=path.join('/');
 if(!/^(analyze|[a-f0-9]{32}\/(save|original|annotated)|history)$/.test(route))return Response.json({detail:'Image endpoint not found'},{status:404});
 const base=process.env.AERION_API_URL||process.env.NEXT_PUBLIC_API_URL||(process.env.VERCEL?'':'http://127.0.0.1:8000');
 if(!/^https?:\/\//.test(base))return Response.json({detail:'Live image analysis requires FastAPI. Configure AERION_API_URL on the web server.'},{status:503});
 try{
  let body:Uint8Array|undefined;
  if(request.method==='POST'){
   const reader=request.body?.getReader();const chunks:Uint8Array[]=[];let size=0;
   if(reader){while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>21*1024*1024){await reader.cancel();return Response.json({detail:'Image must be 20 MB or smaller'},{status:413})}chunks.push(value)}}
   body=new Uint8Array(size);let offset=0;for(const chunk of chunks){body.set(chunk,offset);offset+=chunk.length}
  }
  const response=await fetch(`${base.replace(/\/$/,'')}/api/images${route==='history'?'':`/${route}`}`,{method:request.method,body:body as BodyInit|undefined,headers:request.headers.has('content-type')?{'Content-Type':request.headers.get('content-type')!}:{},cache:'no-store',signal:AbortSignal.timeout(290000)});
  return new Response(response.body,{status:response.status,headers:{'Content-Type':response.headers.get('content-type')||'application/json','Cache-Control':'no-store',...(response.headers.has('content-disposition')?{'Content-Disposition':response.headers.get('content-disposition')!}:{})}});
 }catch{return Response.json({detail:'Cannot reach the analysis backend. Start FastAPI or check AERION_API_URL, then try again.'},{status:503})}
}
export const GET=proxy;
export const POST=proxy;
