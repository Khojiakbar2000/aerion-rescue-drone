"use client";

import dynamic from 'next/dynamic';
import { Component, ReactNode, useEffect, useRef, useState } from 'react';
import styles from './drone.module.css';
export type MissionState = 'idle' | 'running' | 'completed' | 'error';
const Scene = dynamic(() => import('./DroneScene'), { ssr: false, loading: () => <Fallback label="Preparing 3D view…"/> });

function Fallback({label='3D unavailable. Conceptual quadcopter illustration.'}:{label?:string}) {
 return <div className={styles.fallback}><svg viewBox="0 0 320 180" role="img" aria-label="Conceptual four-rotor rescue drone"><g fill="none" stroke="#183B85" strokeWidth="4"><path d="M110 100L64 58m146 42 46-42M110 100l-46 35m146-35 46 35"/><ellipse cx="64" cy="58" rx="40" ry="9"/><ellipse cx="256" cy="58" rx="40" ry="9"/><ellipse cx="64" cy="135" rx="40" ry="9"/><ellipse cx="256" cy="135" rx="40" ry="9"/><rect x="108" y="70" width="104" height="56" rx="22" fill="#EAF2FF"/><path d="M144 126v18h32v-18"/><circle cx="160" cy="145" r="8" fill="#6495FF"/></g></svg><p>{label}</p></div>
}
class SceneBoundary extends Component<{children:ReactNode;onFailure:()=>void},{failed:boolean}> {
 state={failed:false};
 static getDerivedStateFromError(){return {failed:true};}
 componentDidCatch(){this.props.onFailure();}
 render(){return this.state.failed?<Fallback/>:this.props.children;}
}
export default function DroneViewer({compact=false,state='idle'}:{compact?:boolean;state?:MissionState}) {
 const host=useRef<HTMLDivElement>(null);const [visible,setVisible]=useState(false);const [seen,setSeen]=useState(false);const [supported,setSupported]=useState<boolean|null>(null);const [reduced,setReduced]=useState(false);const [animate,setAnimate]=useState(true);const [inspect,setInspect]=useState<string|null>(null);const [command,setCommand]=useState({type:'reset',id:0});const [documentVisible,setDocumentVisible]=useState(true);
 useEffect(()=>{const el=host.current;if(!el)return;const observer=new IntersectionObserver(([entry])=>{setVisible(entry.isIntersecting);if(entry.isIntersecting)setSeen(true)},{rootMargin:'60px'});observer.observe(el);return()=>observer.disconnect();},[]);
 useEffect(()=>{const media=matchMedia('(prefers-reduced-motion: reduce)');const update=()=>setReduced(media.matches);update();media.addEventListener('change',update);const visibility=()=>setDocumentVisible(!document.hidden);document.addEventListener('visibilitychange',visibility);try{const canvas=document.createElement('canvas');const context=canvas.getContext('webgl2');setSupported(!!context);context?.getExtension('WEBGL_lose_context')?.loseContext();}catch{setSupported(false)}return()=>{media.removeEventListener('change',update);document.removeEventListener('visibilitychange',visibility)};},[]);
 const active=visible&&documentVisible;const moving=animate&&!reduced;const issue=(type:string)=>setCommand(c=>({type,id:c.id+1}));
 const info:Record<string,{title:string;body:string}>={camera:{title:'Stabilized camera concept',body:'Illustrative RGB camera and two-axis gimbal. AERION analyzes recorded footage; this model does not supply imagery or calibrated camera parameters.'},sensor:{title:'Positioning sensor concept',body:'Illustrative positioning receiver. Mission positions come from simulated telemetry; no GPS receiver is connected.'}};
 const label=state==='running'?'Analysis running / simulated flight':state==='completed'?'Analysis complete / grounded':state==='error'?'Analysis stopped / grounded':'Standby / conceptual hover';
 return <section className={`${styles.viewer} ${compact?styles.compact:''}`} aria-label={compact?'Simulated mission drone':'Interactive conceptual rescue drone'}>
  <div className={styles.header}><span>{compact?'MISSION CONCEPT':'AERION / AIRFRAME STUDY'}</span><span>{compact?'SIMULATED':'INTERACTIVE 3D'}</span></div>
  <div ref={host} className={styles.stage}>
   {supported===false?<Fallback/>:seen&&supported?<SceneBoundary onFailure={()=>setSupported(false)}><Scene compact={compact} state={state} active={active} moving={moving} inspect={inspect} onInspect={setInspect} command={command} onFailure={()=>setSupported(false)}/></SceneBoundary>:<Fallback label="Preparing conceptual drone…"/>}
   <div className={styles.stageNote}>{compact?label:'CONCEPT VISUALIZATION / NOT MANUFACTURER HARDWARE'}</div>
  </div>
  {!compact&&<><div className={styles.toolbar} role="group" aria-label="Drone viewer controls"><button onClick={()=>issue('in')} disabled={!supported} aria-label="Zoom drone in">+</button><button onClick={()=>issue('out')} disabled={!supported} aria-label="Zoom drone out">−</button><button onClick={()=>{issue('reset');setInspect(null)}} disabled={!supported}>Reset view</button><button aria-pressed={animate} onClick={()=>setAnimate(v=>!v)} disabled={reduced||!supported}>{reduced?'Reduced motion':animate?'Pause animation':'Resume animation'}</button><span>Drag to rotate · Scroll or pinch to zoom</span></div><div className={styles.inspect}><div className={styles.tabs}><button aria-pressed={inspect==='camera'} onClick={()=>setInspect('camera')}>Inspect camera</button><button aria-pressed={inspect==='sensor'} onClick={()=>setInspect('sensor')}>Inspect sensor</button></div><div aria-live="polite"><h3>{inspect?info[inspect].title:'Designed around the search.'}</h3><p>{inspect?info[inspect].body:'Four rotors, a light shell, dark structural arms and an underslung camera. Select a component on the model or use the controls to inspect it.'}</p></div></div><dl className={styles.specs}><div><dt>CONFIGURATION</dt><dd>Conceptual quadcopter</dd></div><div><dt>VISION PAYLOAD</dt><dd>RGB gimbal concept</dd></div><div><dt>MISSION DATA</dt><dd>Simulated telemetry</dd></div><div><dt>FLIGHT RATINGS</dt><dd>Not specified</dd></div></dl></>}
  {compact&&<p className={styles.caption}>Analysis-state animation · No physical drone connected</p>}
 </section>
}
