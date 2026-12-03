import * as THREE from 'three';

const {clamp, smoothstep} = THREE.MathUtils;

export function prepareCanopy(root) {
  const surfaces = [];
  root.traverse(mesh => {
    if (!mesh.isMesh) return;
    const geometry = mesh.geometry;
    const position = geometry.attributes.position;
    const deltas = [new Float32Array(position.count * 3), new Float32Array(position.count * 3)];
    for (let i = 0; i < position.count; i++) {
      const x = position.getX(i), y = position.getY(i), z = position.getZ(i);
      // The risers, hand loops and harness mounts stay on their measured anchors.
      if (y <= 1.65) continue;
      const span = Math.min(1, Math.abs(x) / 5.62);
      const chord = 2.68 - 1.13 * span ** 2 - .53 * span ** 6;
      const chordFraction = (.93 - 1.03 * span ** 2 + z) / chord;
      const weight = smoothstep(span, .025, .48) * smoothstep(y, 1.65, 5.15)
                   * smoothstep(chordFraction, .28, .96);
      const side = x < 0 ? 0 : 1;
      deltas[side][i * 3 + 1] = -.25 * weight;
      deltas[side][i * 3 + 2] = -.085 * weight;
    }
    geometry.morphTargetsRelative = true;
    geometry.morphAttributes.position = deltas.map(values => new THREE.BufferAttribute(values, 3));
    mesh.updateMorphTargets();
    surfaces.push(mesh);
  });
  return bank => {
    const turn = clamp(-bank / .48, -1, 1);
    for (const mesh of surfaces) {
      mesh.morphTargetInfluences[0] = Math.max(0, -turn);
      mesh.morphTargetInfluences[1] = Math.max(0, turn);
    }
  };
}
export async function addPhotographicSky(scene, mobile) {
  const size = mobile ? 2048 : 4096;
  const url = new URL('../sky/dawn-sky-' + size + '.jpg', import.meta.url);
  const texture = await new THREE.TextureLoader().loadAsync(url.href);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.mapping = THREE.EquirectangularReflectionMapping;
  scene.background = texture;
  scene.environment = texture;
  scene.environmentIntensity = .22;
}
export const sunDirection = new THREE.Vector3(.80451904, .06573903, .59027747);
