"use client";
import {Suspense,useEffect,useMemo,useRef} from 'react';
import {Canvas,useFrame,useThree} from '@react-three/fiber';
import * as THREE from 'three';
import Drone from './DroneModel';
type Props={progress:React.RefObject<number>;active:boolean;moving:boolean;inspect:string|null;onFailure:()=>void};
// Holds at the chapter landmarks make room for inspection; all travel is reversible.
export const FLIGHT_STOPS=[0,.09,.17,.27,.35,.44,.52,.61,.69,.78,.86,1];
function Flight({progress,moving,inspect}:Props){
 const rig=useRef<THREE.Group>(null);const smooth=useRef(progress.current);const elapsed=useRef(0);const {viewport,size,camera,gl,scene}=useThree();const mobile=size.width<650;
 const data=useMemo(()=>{const w=viewport.width;const h=viewport.height;const x=mobile?0:w*.22;const y=mobile?h*.36:0;const points=[new THREE.Vector3(w*.85,y+.4,-.5),new THREE.Vector3(x,y,0),new THREE.Vector3(x,y,0),new THREE.Vector3(mobile?0:-x,y-.04,.15),new THREE.Vector3(mobile?0:-x,y-.04,.15),new THREE.Vector3(x*.8,y+.32,-.3),new THREE.Vector3(x*.8,y+.32,-.3),new THREE.Vector3(x,y+.02,.1),new THREE.Vector3(x,y+.02,.1),new THREE.Vector3(x,y,.2),new THREE.Vector3(x,y,.2),new THREE.Vector3(w*3,y+1,-8)];return {points,vector:new THREE.Vector3(),tangent:new THREE.Vector3(),quaternion:new THREE.Quaternion(),euler:new THREE.Euler(),trail:new Float32Array(24*3)}},[viewport.width,viewport.height,mobile]);
 const curve=useMemo(()=>new THREE.CatmullRomCurve3(data.points,false,'catmullrom',.3),[data]);const line=useMemo(()=>{const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.BufferAttribute(data.trail,3));const l=new THREE.Line(geo,new THREE.LineBasicMaterial({color:'#8399BC',transparent:true,opacity:.3}));l.frustumCulled=false;return l},[data]);
 useEffect(()=>()=>{line.geometry.dispose();(line.material as THREE.Material).dispose()},[line]);
 useFrame((_,delta)=>{if(!rig.current)return;const dt=Math.min(delta,.05);smooth.current=THREE.MathUtils.damp(smooth.current,progress.current,7,dt);if(moving)elapsed.current+=dt;const p=smooth.current;
  // Piecewise interpolation keeps dwell intervals at the same model coordinates.
  let index=0;while(index<FLIGHT_STOPS.length-2&&p>FLIGHT_STOPS[index+1])index++;const a=FLIGHT_STOPS[index],b=FLIGHT_STOPS[index+1];const u=THREE.MathUtils.smoothstep(p,a,b);const cp=(index+u)/(data.points.length-1);curve.getPoint(cp,data.vector);rig.current.position.copy(data.vector);
  const yaw=[-.6,.45,.45,.85,.85,.1,.1,-.45,-.45,.35,.35,1.4];const pitch=[-.08,-.06,-.06,-.45,-.45,-.12,-.12,.02,.02,-.08,-.08,-.15];const bank=[-.1,0,0,.12,.12,-.13,-.13,-.1,-.1,0,0,.15];const blend=(v:number[])=>THREE.MathUtils.lerp(v[index],v[index+1],u);
  data.euler.set(inspect==='camera'?-.4:inspect==='sensor'?-.18:blend(pitch),inspect==='camera'?.3:inspect==='sensor'?.7:blend(yaw)+(p>.75&&p<.87&&moving?Math.sin(elapsed.current*.24)*.22:0),blend(bank));data.quaternion.setFromEuler(data.euler);rig.current.quaternion.slerp(data.quaternion,1-Math.exp(-dt*6));const scale=mobile?1.5:2.2;rig.current.scale.setScalar(scale);
  line.visible=p>.54&&p<.76;for(let i=0;i<24;i++){curve.getPoint(Math.max(0,cp-.045+i/23*.045),data.tangent);data.tangent.toArray(data.trail,i*3)}line.geometry.attributes.position.needsUpdate=true;
  camera.position.x=THREE.MathUtils.damp(camera.position.x,(p-.5)*.06,4,dt);camera.lookAt(0,0,0);
  if(process.env.NODE_ENV==='development')Object.assign(gl.domElement,{__aerionProgress:p,__aerionRenderer:gl,__aerionScene:scene,__aerionFlight:rig.current});
 });
 return <><primitive object={line}/><group ref={rig} name="ScrollFlight"><group position={[0,-.43,0]}><Drone state="running" moving={moving} inspect={inspect} onInspect={()=>{}}/></group></group></>;
}
function ContextGuard({onFailure}:{onFailure:()=>void}){const {gl}=useThree();useEffect(()=>{const lost=(e:Event)=>{e.preventDefault();onFailure()};gl.domElement.addEventListener('webglcontextlost',lost);return()=>gl.domElement.removeEventListener('webglcontextlost',lost)},[gl,onFailure]);return null}
export default function FlightScene(props:Props){return <Canvas camera={{position:[0,.15,6],fov:38,near:.05,far:30}} dpr={[1,1.35]} frameloop={props.active?'always':'never'} gl={{alpha:true,antialias:true,powerPreference:'low-power'}}><ambientLight intensity={1.6}/><hemisphereLight args={['#F4F8FF','#A8B7D0',1.8]}/><directionalLight position={[3,5,5]} intensity={3}/><directionalLight position={[-4,2,-1]} color="#9BB9F2" intensity={1.7}/><ContextGuard onFailure={props.onFailure}/><Suspense fallback={null}><Flight {...props}/></Suspense></Canvas>}
