import * as T from 'three';
const vertical=new T.Vector3(0,1,0), direction=new T.Vector3(), current=new T.Vector3();
const parentQ=new T.Quaternion(), localQ=new T.Quaternion(), turn=new T.Quaternion();
export function character(root,index) {
  const body=new T.Group();body.add(root);
  const bounds=new T.Box3().setFromObject(root);
  const height=bounds.max.y-bounds.min.y;
  root.scale.setScalar(1.86/height);root.position.y=-bounds.min.y*root.scale.y;
  const bones=new Map();root.traverse(o=>{if(o.isBone)bones.set(o.name,{node:o,rest:o.quaternion.clone()});});
  if(!bones.has('upperarm_l')||!bones.has('thigh_l'))throw new Error('Unexpected character skeleton');
  const sample=new T.Vector3();
  function lowestAnkle() {
    return Math.min(...['foot_l','foot_r'].map(key=>bones.get(key).node.getWorldPosition(sample).y));
  }
  body.updateWorldMatrix(true,true);
  const restingAnkle=lowestAnkle();
  // Aim a limb along its reference axis without dropping its original twist.
  function aim(name,x,y,z) {
    const {node,rest}=bones.get(name);node.quaternion.copy(rest);
    node.parent.getWorldQuaternion(parentQ);
    localQ.multiplyQuaternions(parentQ,rest);
    current.copy(vertical).applyQuaternion(localQ);
    direction.set(x,y,z).applyAxisAngle(vertical,body.rotation.y).normalize();
    turn.setFromUnitVectors(current,direction);
    node.quaternion.copy(parentQ.invert().multiply(turn).multiply(localQ));
    node.updateWorldMatrix(false,false);
  }
  function pose(actor) {
    const phase=actor.phase, active=actor.pose;
    const bob=Math.sin(phase)*((actor.y>.16)?0.048:0.012);
    body.position.set(actor.x,actor.y+bob,index?-.06:.06);
    body.rotation.y=actor.facing*(Math.PI*.5-.21);
    body.rotation.z=(active==='recoil'?0.13:active==='dash'?-.1:0)*actor.facing;
    body.updateWorldMatrix(true,true);
    const strike=Math.min(1,Math.sin(Math.PI*Math.max(0,Math.min(1,1-actor.time/.36)))*1.2);
    for(const [side,s] of [['l',1],['r',-1]]){
      const extended=(active==='reach'&&s===1)||(active==='cross'&&s===-1)||(active==='lift'&&s===1);
      const t=extended?strike:active==='pulse'?Math.sin(Math.PI*(1-actor.time/.42))*.86:0;
      const guard=active==='guard'?1:0;
      aim('upperarm_'+side,s*(.4-.24*t),-.84+.96*t+guard*.22,.48+.46*t);
      aim('lowerarm_'+side,s*(-.2+.15*t),.72+.25*guard-(active==='lift'?.18:.66)*t,.65+.52*t);
      const stride=active==='step'?Math.sin(phase)*s*.45:0;
      const hover=actor.y>.17?.3:0,lead=s*.19;
      aim('thigh_'+side,s*.15,-1,lead+stride+hover);
      aim('calf_'+side,s*.06,-1,-.10-stride-hover);
      for(const finger of ['index','middle','ring','pinky']) {
        for(const n of ['01','02','03']){
          const entry=bones.get(finger+'_'+n+'_'+side);if(!entry)continue;
          entry.node.quaternion.copy(entry.rest);entry.node.rotateX(active==='pulse'?0.14:0.65);
        }
      }
    }
    // Keep contact with the soles as the leg pose changes; avoid hovering at rest.
    if(actor.y<.11) body.position.y+=actor.y+restingAnkle-lowestAnkle();
  }
  return {body,pose,bones:bones.size};
}
