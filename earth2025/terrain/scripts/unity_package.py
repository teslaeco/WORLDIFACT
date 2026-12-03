"""Build Unity's native import archive from the tested FBX and the Sentinel true-colour asset."""
import io, tarfile, uuid
from pathlib import Path
base=Path(__file__).resolve().parents[1]; out=base/'out'
assets={
 'Assets/WorldifactAletsch/Aletsch.fbx': out/'DCC/Aletsch.fbx',
 'Assets/WorldifactAletsch/Sentinel2B.jpg': out/'Aletsch-Sentinel2B.jpg',
 'Assets/WorldifactAletsch/Editor/BuildAletsch.cs':base/'scripts/BuildAletsch.cs',
 'Assets/WorldifactAletsch/FieldCredit.txt':out/'credits.txt'}
def add(tar,path,data):
 info=tarfile.TarInfo(path); info.size=len(data);info.mode=0o644
 tar.addfile(info,io.BytesIO(data))
with tarfile.open(out/'DCC/Aletsch.unitypackage','w:gz') as tar:
 for path,source in assets.items():
  guid=uuid.uuid5(uuid.NAMESPACE_URL,'https://worldifact.com/terrain/2025/'+path).hex
  add(tar,guid+'/pathname',path.encode());add(tar,guid+'/asset',source.read_bytes())
  # Let the active version of the Unity Editor generate version-appropriate importer settings.
  add(tar,guid+'/asset.meta',f'fileFormatVersion: 2\nguid: {guid}\n'.encode())
with tarfile.open(out/'DCC/Aletsch.unitypackage') as tar:
 for path in assets:
  guid=uuid.uuid5(uuid.NAMESPACE_URL,'https://worldifact.com/terrain/2025/'+path).hex
  assert tar.extractfile(guid+'/asset').read()==assets[path].read_bytes()
