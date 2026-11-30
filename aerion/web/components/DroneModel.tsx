"use client";
import {useEffect,useMemo,useRef} from "react";
import {ThreeEvent,useFrame} from "@react-three/fiber";
import {useGLTF} from "@react-three/drei";
import * as THREE from "three";
import type {MissionState} from "./DroneViewer";
export default function Drone({state,moving,inspect,onInspect}:{state:MissionState;moving:boolean;inspect:string|null;onInspect:(v:string)=>void}) {
 const {scene}=useGLTF('/models/rescue-quadcopter.glb');const root=useRef<THREE.Group>(null);const elapsed=useRef(0);const speed=useRef(0);
 const model=useMemo(()=>{
  const clone=scene.clone(true);const motors:THREE.Object3D[]=[];const blades:THREE.Object3D[]=[];const cameras:THREE.Object3D[]=[];const sensors:THREE.Mesh[]=[];
  clone.traverse(o=>{if(o.name.startsWith('Rotor_hub'))motors.push(o);if(o.name.startsWith('Rotor_blade'))blades.push(o);if(o.name.startsWith('Camera_'))cameras.push(o);if(o instanceof THREE.Mesh){o.material=(o.material as THREE.MeshStandardMaterial).clone();const m=o.material as THREE.MeshStandardMaterial;m.roughness=.48;if(o.name.startsWith('Carbon')){m.color.set('#263344');m.metalness=.35}if(o.name.startsWith('Rotor_blade')||o.name.startsWith('ESC'))m.color.set('#263344');if(o.name.startsWith('Motor')){m.color.set('#58687C');m.metalness=.6}if(o.name.startsWith('GPS_receiver')){m.color.set('#F1F5FB');sensors.push(o)}if(o.name.startsWith('Battery'))o.visible=false;}});
  clone.updateMatrixWorld(true);const rotors=motors.map((m,i)=>{const pivot=new THREE.Group();pivot.name=`RotorPivot_${i}`;pivot.position.copy(m.position);clone.add(pivot);return pivot});
  for(const blade of blades){const center=new THREE.Box3().setFromObject(blade).getCenter(new THREE.Vector3());const pivot=rotors.reduce((best,p)=>center.distanceToSquared(p.position)<center.distanceToSquared(best.position)?p:best,rotors[0]);pivot.attach(blade)}
  const gimbal=new THREE.Group();gimbal.name="CameraGimbal";gimbal.position.set(0,.105,.128);clone.add(gimbal);clone.updateMatrixWorld(true);cameras.forEach(c=>gimbal.attach(c));
  const cameraMaterials=cameras.filter((o):o is THREE.Mesh=>o instanceof THREE.Mesh).map(o=>o.material as THREE.MeshStandardMaterial);
  return {scene:clone,rotors,gimbal,cameraMaterials,sensors};
 },[scene]);
 useEffect(()=>{for(const m of model.cameraMaterials){m.emissive.set(inspect==='camera'?'#2855B8':'#000000');m.emissiveIntensity=.2}for(const s of model.sensors){const m=s.material as THREE.MeshStandardMaterial;m.emissive.set(inspect==='sensor'?'#2855B8':'#000000');m.emissiveIntensity=.5}},[inspect,model]);
 useEffect(()=>()=>{model.scene.traverse(o=>{if(o instanceof THREE.Mesh)(o.material as THREE.Material).dispose()})},[model]);
 useFrame((_,delta)=>{if(!root.current)return;const dt=Math.min(delta,.05);if(moving)elapsed.current+=dt;const t=elapsed.current;const airborne=state==='running'||state==='idle';const target=airborne?(state==='running'?.27:.15):0;
  root.current.position.y=moving?THREE.MathUtils.damp(root.current.position.y,target+(airborne?Math.sin(t*1.6)*.008:0),2.5,dt):target;
  root.current.rotation.x=moving&&airborne?Math.sin(t*.8)*.012:0;root.current.rotation.z=moving&&airborne?Math.cos(t*.65)*.014:0;
  speed.current=moving?THREE.MathUtils.damp(speed.current,state==='running'?35:0,2.2,dt):0;model.rotors.forEach((p,i)=>{p.rotation.y+=speed.current*dt*(i%2?1:-1)});
  model.gimbal.rotation.x=moving&&airborne?-.12+Math.sin(t*.45)*.1:0;model.gimbal.rotation.y=moving&&airborne?Math.sin(t*.35)*.12:0;
 });
 const click=(event:ThreeEvent<MouseEvent>)=>{if(event.object.name.startsWith('Camera')){event.stopPropagation();onInspect('camera')}else if(event.object.name.startsWith('GPS')){event.stopPropagation();onInspect('sensor')}};
 return <group name="AERION-airframe" ref={root} onClick={click}><primitive object={model.scene} dispose={null}/>
  <mesh position={[0,.222,-.015]} scale={[.105,.036,.145]}><sphereGeometry args={[1,32,16]}/><meshStandardMaterial color="#F5F7FB" roughness={.3} metalness={.12}/></mesh>
  <mesh position={[0,.252,-.035]} scale={[.055,.005,.068]}><sphereGeometry args={[1,24,12]}/><meshStandardMaterial color="#183B85" roughness={.38} metalness={.25}/></mesh>
  {[-1,1].map(s=><group key={s}><mesh position={[s*.092,.227,.025]} scale={[.005,.004,.035]}><boxGeometry/><meshStandardMaterial color="#6495FF" emissive="#6495FF" emissiveIntensity={.6}/></mesh>{[-.035,0,.035].map(z=><mesh key={z} position={[s*.078,.233,z-.025]} scale={[.012,.002,.009]}><boxGeometry/><meshStandardMaterial color="#33435B"/></mesh>)}</group>)}
  <mesh position={[0,.14,.123]} rotation={[Math.PI/2,0,0]}><torusGeometry args={[.038,.004,8,24,Math.PI]}/><meshStandardMaterial color="#DCE4EF" metalness={.5} roughness={.4}/></mesh>
 </group>
}
