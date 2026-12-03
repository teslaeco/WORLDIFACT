"""Build and re-open a portable OpenUSD package for tools including NVIDIA Omniverse."""
from pathlib import Path
import struct,json,shutil,tempfile
import numpy as np
from pxr import Gf,Sdf,Usd,UsdGeom,UsdShade,UsdUtils,Vt
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'out'
src=(out/'Aletsch-2025.glb').read_bytes()
ln=struct.unpack_from('<I',src,12)[0];j=json.loads(src[20:20+ln]);blob=src[28+ln:]
def read(n,dtype,shape):
 a=j['accessors'][n];v=j['bufferViews'][a['bufferView']]
 return np.frombuffer(blob,dtype=dtype,offset=v['byteOffset'],count=a['count']*shape).reshape(-1,shape)
with tempfile.TemporaryDirectory(dir=ROOT/'raw') as tmp:
 tmp=Path(tmp);path=tmp/'Aletsch.usdc';matimage=tmp/'Aletsch-Sentinel2B.jpg'
 shutil.copyfile(out/matimage.name,matimage)
 stage=Usd.Stage.CreateNew(str(path));UsdGeom.SetStageUpAxis(stage,UsdGeom.Tokens.y);UsdGeom.SetStageMetersPerUnit(stage,1.)
 root=UsdGeom.Xform.Define(stage,'/Aletsch');stage.SetDefaultPrim(root.GetPrim())
 mesh=UsdGeom.Mesh.Define(stage,'/Aletsch/Surface')
 p=read(0,'<f4',3);n=read(1,'<f4',3);uv=read(2,'<f4',2).copy();uv[:,1]=1-uv[:,1]
 f=read(3,'<u4',1).astype('int32').ravel()
 mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(p));mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(f)//3,3,dtype='int32')))
 mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(f))
 mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(n));mesh.SetNormalsInterpolation('vertex');mesh.CreateSubdivisionSchemeAttr('none')
 mesh.CreateExtentAttr([Gf.Vec3f(*map(float,p.min(0))),Gf.Vec3f(*map(float,p.max(0)))])
 UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st',Sdf.ValueTypeNames.TexCoord2fArray,UsdGeom.Tokens.vertex).Set(Vt.Vec2fArray.FromNumpy(uv))
 material=UsdShade.Material.Define(stage,'/Aletsch/Material');surface=UsdShade.Shader.Define(stage,'/Aletsch/Material/Leaf')
 surface.CreateIdAttr('UsdPreviewSurface');surface.CreateInput('roughness',Sdf.ValueTypeNames.Float).Set(1.)
 surface.CreateOutput('surface',Sdf.ValueTypeNames.Token);material.CreateSurfaceOutput().ConnectToSource(surface.ConnectableAPI(),'surface')
 reader=UsdShade.Shader.Define(stage,'/Aletsch/Material/UV');reader.CreateIdAttr('UsdPrimvarReader_float2');reader.CreateInput('varname',Sdf.ValueTypeNames.String).Set('st');reader.CreateOutput('result',Sdf.ValueTypeNames.Float2)
 tex=UsdShade.Shader.Define(stage,'/Aletsch/Material/TrueColor');tex.CreateIdAttr('UsdUVTexture');tex.CreateInput('file',Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath('./'+matimage.name));tex.CreateInput('sourceColorSpace',Sdf.ValueTypeNames.Token).Set('sRGB')
 tex.CreateInput('st',Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(),'result');tex.CreateOutput('rgb',Sdf.ValueTypeNames.Float3)
 surface.CreateInput('diffuseColor',Sdf.ValueTypeNames.Color3f).ConnectToSource(tex.ConnectableAPI(),'rgb');UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)
 root.GetPrim().SetCustomDataByKey('observationUTC','2025-09-20T10:37:57.950Z');root.GetPrim().SetCustomDataByKey('worldCoordinates','EPSG:32632, E=427800+x, N=5148200-z, H_EGM2008=2250+y; metres')
 stage.GetRootLayer().Save()
 target=out/'DCC/Aletsch.usdz'
 assert UsdUtils.CreateNewUsdzPackage(Sdf.AssetPath(str(path)),str(target))
 s=Usd.Stage.Open(str(target));m=UsdGeom.Mesh.Get(s,'/Aletsch/Surface')
 assert len(m.GetFaceVertexCountsAttr().Get())==203522 and UsdGeom.GetStageMetersPerUnit(s)==1.
 for p in s.Traverse():
  for a in p.GetAttributes():
   if a.GetTypeName()==Sdf.ValueTypeNames.Asset: assert a.Get().resolvedPath
 print('OpenUSD',Usd.GetVersion(),'reopened',target.stat().st_size,len(m.GetPointsAttr().Get()),'vertices')
