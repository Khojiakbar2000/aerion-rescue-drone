"use client";
import { Suspense, useEffect, useRef, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import type { OrbitControls as Controls } from 'three-stdlib';
import type { MissionState } from './DroneViewer';

import Drone from './DroneModel';

type Props={compact:boolean;state:MissionState;active:boolean;moving:boolean;inspect:string|null;onInspect:(value:string)=>void;command:{type:string;id:number};onFailure:()=>void};
function CameraRig({command,inspect,controls,instant}:{command:Props['command'];inspect:string|null;controls:React.RefObject<Controls|null>;instant:boolean}){
 const {camera,invalidate}=useThree();const goal=useRef<THREE.Vector3|null>(null);const target=useRef(new THREE.Vector3(0,.3,0));
 useEffect(()=>{const c=controls.current;if(!c)return;if(command.type==='reset'){goal.current=new THREE.Vector3(.95,.82,1.1);target.current.set(0,.3,0)}else{const factor=command.type==='in'?.8:1.25;const offset=camera.position.clone().sub(c.target).multiplyScalar(factor);offset.clampLength(.55,2.1);goal.current=c.target.clone().add(offset)}invalidate()},[command,camera,controls,invalidate]);
 useEffect(()=>{if(inspect){target.current.set(0,inspect==='camera'?.38:.54,inspect==='camera'?.12:-.08);goal.current=new THREE.Vector3(.5,.65,.75);invalidate()}},[inspect,invalidate]);
 useFrame((_,delta)=>{const c=controls.current;if(!c||!goal.current)return;if(instant){camera.position.copy(goal.current);c.target.copy(target.current);c.update();goal.current=null;invalidate();return;}camera.position.lerp(goal.current,1-Math.exp(-Math.min(delta,.05)*7));c.target.lerp(target.current,1-Math.exp(-Math.min(delta,.05)*7));c.update();if(camera.position.distanceTo(goal.current)<.001){camera.position.copy(goal.current);goal.current=null}invalidate()});
 return null;
}
function Stage({props}:{props:Props}){
 const controls=useRef<Controls>(null);const {gl}=useThree();
 useEffect(()=>{const el=gl.domElement;const lost=(event:Event)=>{event.preventDefault();props.onFailure()};el.addEventListener('webglcontextlost',lost);return()=>el.removeEventListener('webglcontextlost',lost)},[gl,props.onFailure]);
 return <><color attach="background" args={['#F8FAFD']}/><ambientLight intensity={1.6}/><hemisphereLight args={['#EEF4FF','#A7B4CA',1.8]}/><directionalLight position={[2,4,3]} intensity={3.4}/><directionalLight position={[-3,1,-2]} color="#9BBAFF" intensity={2}/>
 <Suspense fallback={null}><Drone state={props.state} moving={props.moving} inspect={props.inspect} onInspect={props.onInspect}/></Suspense>
 <mesh rotation={[-Math.PI/2,0,0]} position={[0,-.008,0]}><circleGeometry args={[.49,64]}/><meshStandardMaterial color="#EAF0F9" roughness={1}/></mesh>
 <mesh rotation={[-Math.PI/2,0,0]} position={[0,-.006,0]}><ringGeometry args={[.48,.483,64]}/><meshBasicMaterial color="#CBD9EE"/></mesh>
 <mesh rotation={[-Math.PI/2,0,0]} position={[0,-.005,0]}><ringGeometry args={[.35,.351,64]}/><meshBasicMaterial color="#D5E0F0"/></mesh>
 <OrbitControls ref={controls} enabled={!props.compact} makeDefault enablePan={false} enableZoom={!props.compact} enableRotate={!props.compact} minDistance={.55} maxDistance={2.1} minPolarAngle={.22} maxPolarAngle={Math.PI/2-.08} target={[0,props.compact?.26:.3,0]} autoRotate={props.active&&props.moving&&!props.compact&&!props.inspect} autoRotateSpeed={.5} enableDamping dampingFactor={.08}/>
 {!props.compact&&<CameraRig instant={!props.moving} controls={controls} command={props.command} inspect={props.inspect}/>}</>
}
export default function DroneScene(props:Props){const [settling,setSettling]=useState(false);const previous=useRef(props.state);useEffect(()=>{const changed=previous.current!==props.state;previous.current=props.state;if(changed&&props.state!=='running'){setSettling(true);const timer=setTimeout(()=>setSettling(false),3500);return()=>clearTimeout(timer)}},[props.state]);const continuous=props.moving&&(!props.compact||props.state==='running'||props.state==='idle'||settling);return <Canvas camera={{position:props.compact?[.9,.78,1.05]:[.95,.82,1.1],fov:props.compact?38:32,near:.01,far:20}} dpr={[1,1.5]} frameloop={!props.active?'never':continuous?'always':'demand'} gl={{antialias:true,alpha:false,powerPreference:'low-power'}} fallback={<p>WebGL unavailable. Conceptual drone.</p>} onCreated={({gl,scene,camera})=>{gl.setClearColor('#F8FAFD');if(process.env.NODE_ENV==='development')Object.assign(gl.domElement,{__aerionRenderer:gl,__aerionScene:scene,__aerionCamera:camera})}}><Stage props={{...props,moving:continuous}}/></Canvas>}
