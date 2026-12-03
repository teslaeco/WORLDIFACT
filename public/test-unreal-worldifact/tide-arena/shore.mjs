import * as T from 'three';
import {waterSurface} from '../coast-game/scenery.mjs';

// The ring sits above the wash. The far headland supports the coastal lighthouse.
function ground(x,z) {
  const rim=T.MathUtils.smoothstep(Math.abs(z),4,20);
  const dune=.31*Math.sin(x*.33+z*.20)+.43*Math.cos(z*.21-x*.17)+.17*Math.sin(z*.78);
  const inlet=-Math.max(0,-z-24)*.16;
  const headland=13*Math.exp(-Math.pow((x+58)*.016,2)-Math.pow((z+91)*.058,2));
  return -.075+rim*dune+Math.max(-6,inlet)+headland;
}

export async function shoreline(scene,loader,sky,sand,normal,rough) {
  for(const map of [sand,normal,rough]){map.wrapS=map.wrapT=T.RepeatWrapping;}
  sand.colorSpace=T.SRGBColorSpace;
  const geom=new T.PlaneGeometry(360,210,270,175);geom.rotateX(-Math.PI/2);
  const pos=geom.attributes.position,uv=geom.attributes.uv;
  for(let i=0;i<pos.count;i++){
    const x=pos.getX(i),z=pos.getZ(i)-26;
    pos.setXYZ(i,x,ground(x,z),z);uv.setXY(i,x/26,-z/26);
  }
  geom.computeVertexNormals();
  scene.add(new T.Mesh(geom,new T.MeshStandardMaterial({map:sand,normalMap:normal,
    normalScale:new T.Vector2(.68,.68),roughnessMap:rough})));
  // Share the animated reflection and foam shader used by Estuary Run.
  const clock=waterSurface(scene,sky);
  const island=await loader.loadAsync('../models/lighthouse/lighthouse.glb');
  const bounds=new T.Box3().setFromObject(island.scene),mid=bounds.getCenter(new T.Vector3());
  const scale=22/(bounds.max.y-bounds.min.y);
  island.scene.scale.setScalar(scale);
  const x=-35,z=-91;
  island.scene.position.set(x-mid.x*scale,ground(x,z)-bounds.min.y*scale-.15,z-mid.z*scale);
  scene.add(island.scene);
  const ring=new T.Mesh(new T.TorusGeometry(12.1,.025,8,180),new T.MeshStandardMaterial({color:0xeee0ae,roughness:.68,metalness:.18}));
  ring.rotation.x=-Math.PI/2;ring.position.y=.015;scene.add(ring);
  return time=>{clock.value=time;};
}
