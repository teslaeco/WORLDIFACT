"""Generate glTF globe and field meshes, preserving metres, sensor geometry and acquisition dates."""
from pathlib import Path
import json, struct
import numpy as np
from scipy.ndimage import map_coordinates
import rasterio
from rasterio.transform import from_origin
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'out'
RAW=ROOT/'raw'
EARTH_RADIUS=6378137.
FLATTENING=1/298.257223563
def sphere(height_scaled, segments=512, bands=256):
    # Equirectangular source pixels are top-left located; the atlas covers all meridians.
    uv_u, uv_v = np.meshgrid(np.linspace(0, 1, segments + 1), np.linspace(0, 1, bands + 1))
    lam = uv_u * (2 * np.pi) - np.pi
    phi = np.pi / 2 - uv_v * np.pi
    # Extend the raster horizontally by wrapping before bilinear sampling at the dateline.
    h, w = height_scaled.shape
    padded = np.pad(height_scaled, ((0, 0), (1, 1)), mode='wrap')
    height = map_coordinates(padded, [uv_v * h - 0.5, uv_u * w + 0.5], order=1, mode='nearest')
    height[0] = height[0].mean()
    height[-1] = height[-1].mean()
    ecc = FLATTENING * (2 - FLATTENING)
    n = 1 / np.sqrt(1 - ecc * np.sin(phi) ** 2)
    pos = np.stack(((n + height) * np.cos(phi) * np.cos(lam),
                    (n * (1 - ecc) + height) * np.sin(phi),
                    -(n + height) * np.cos(phi) * np.sin(lam)), axis=-1)
    # Wrapped eastward derivative and southward derivative ensure matching seam normals.
    interior = pos[:, :-1]
    east = np.roll(interior, -1, axis=1) - np.roll(interior, 1, axis=1)
    south = np.gradient(interior, axis=0)
    normals = np.cross(south, east)
    normals[0] = [0,1,0]; normals[-1] = [0,-1,0]
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    normals = np.concatenate((normals, normals[:, :1]), axis=1)
    tex = np.stack((uv_u,uv_v), axis=-1)
    # One vertex per wedge at each pole prevents a texture stretch over the seam.
    middle = (bands - 1) * (segments + 1)
    positions = np.concatenate((pos[1:-1].reshape(-1,3), pos[0,:-1], pos[-1,:-1]))
    normal = np.concatenate((normals[1:-1].reshape(-1,3), normals[0,:-1], normals[-1,:-1]))
    pole_u = (np.arange(segments) + 0.5) / segments
    uvs = np.concatenate((tex[1:-1].reshape(-1,2),np.column_stack((pole_u,np.zeros(segments))),np.column_stack((pole_u,np.ones(segments)))))
    idx = np.arange(middle).reshape((bands - 1,segments + 1))
    nw=idx[:-1,:-1].ravel(); ne=idx[:-1,1:].ravel()
    sw=idx[1:,:-1].ravel(); se=idx[1:,1:].ravel()
    k = np.arange(segments)
    triangles=np.vstack((np.column_stack((nw,sw,se)), np.column_stack((nw,se,ne)),
        np.column_stack((middle+k,idx[0,:-1],idx[0,1:])), np.column_stack((idx[-1,:-1],middle+segments+k,idx[-1,1:]))))
    # Both pole fans use only nondegenerate triangles. Verify orientation on actual mesh.
    for chunk in np.array_split(triangles,16):
        a,b,c=positions[chunk].transpose((1,0,2))
        assert np.all(np.einsum('ij,ij->i',np.cross(b-a,c-a),a)>0)
    return positions,normal,uvs,triangles

def glb(path, name, mesh, image, extra, attribution):
    pos,norm,uv,fac=mesh
    blob=bytearray()
    views=[]
    access=[]
    def view(raw,target=None):
        blob.extend(b'\0'*(-len(blob)%4))
        entry={'buffer':0,'byteOffset':len(blob),'byteLength':len(raw)}
        if target:entry['target']=target
        views.append(entry)
        blob.extend(raw)
        return len(views)-1
    def accessor(data,dtype,component,size,kind,target,extent=False):
        data=np.ascontiguousarray(data,dtype=dtype)
        a={'bufferView':view(data.tobytes(),target),'componentType':component,'count':len(data),'type':kind}
        if extent:a.update(min=data.min(axis=0).tolist(),max=data.max(axis=0).tolist())
        access.append(a)
        return len(access)-1
    attrs={'POSITION':accessor(pos,'<f4',5126,3,'VEC3',34962,True),'NORMAL':accessor(norm,'<f4',5126,3,'VEC3',34962),'TEXCOORD_0':accessor(uv,'<f4',5126,2,'VEC2',34962)}
    i=accessor(fac.ravel(),'<u4',5125,1,'SCALAR',34963)
    im=view(image.read_bytes())
    blob.extend(b'\0'*(-len(blob)%4))
    j={'asset':{'version':'2.0','generator':'WORLDIFACT 2025 terrain','copyright':attribution},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0,'name':name,'extras':extra}],'meshes':[{'name':name,'primitives':[{'attributes':attrs,'indices':i,'material':0}]}],'materials':[{'name':image.stem,'pbrMetallicRoughness':{'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':1}}],'textures':[{'source':0,'sampler':0}],'samplers':[{'magFilter':9729,'minFilter':9987,'wrapS':10497,'wrapT':33071}],'images':[{'mimeType':'image/jpeg' if image.suffix=='.jpg' else 'image/png','bufferView':im,'name':image.stem}],'accessors':access,'bufferViews':views,'buffers':[{'byteLength':len(blob)}]}
    header=json.dumps(j,separators=(',',':')).encode()
    header+=b' '*(-len(header)%4)
    path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(header)+len(blob))+struct.pack('<I4s',len(header),b'JSON')+header+struct.pack('<I4s',len(blob),b'BIN\0')+blob)
    print(path.name,len(pos),len(fac),path.stat().st_size,flush=True)
def field():
    with rasterio.open(OUT/'Copernicus-DSM.tif') as r:
        z=r.read(1);n,m=z.shape
        v,u=np.meshgrid((np.arange(n)+.5)/n,(np.arange(m)+.5)/m,indexing='ij')
        p=np.stack(((u-.5)*8000,z-2250,(v-.5)*8000),axis=-1)
        vv,uu=np.gradient(z,25.,25.)
        ng=np.stack((-uu,np.ones_like(z),-vv),axis=-1);ng/=np.linalg.norm(ng,axis=-1,keepdims=True)
        uv=np.stack((u,v),axis=-1)
        idx=np.arange(n*m).reshape(n,m);nw=idx[:-1,:-1].ravel();sw=idx[1:,:-1].ravel();se=idx[1:,1:].ravel();ne=idx[:-1,1:].ravel()
        f=np.vstack((np.column_stack([nw,sw,se]),np.column_stack([nw,se,ne])))
        return (p.reshape(-1,3),ng.reshape(-1,3),uv.reshape(-1,2),f)
def main():
    with rasterio.open(OUT/'Sentinel2B-RGB.tif') as r:rgb=r.read().transpose(1,2,0)
    Image.fromarray(rgb).save(OUT/'Aletsch-Sentinel2B.jpg',quality=95,subsampling=0)
    glb(OUT/'Aletsch-2025.glb','Aletsch_S2B_20250920',field(),OUT/'Aletsch-Sentinel2B.jpg',{'groundUnit':'m','x':'east','y':'up','z':'south','EPSG':32632,'centreEastM':427800,'centreNorthM':5148200,'baseHeightEGM2008M':2250,'heightExaggeration':1,'acquisitionUTC':'2025-09-20T10:37:57.950Z'},'Contains modified Copernicus Sentinel data 2025. Elevations: Copernicus DEM GLO-30.')
    with rasterio.open(RAW/'gebco10.grd') as r:elev=r.read(1);tx=r.transform
    with rasterio.open(OUT/'GEBCO-2025-global.tif','w',driver='GTiff',width=elev.shape[1],height=elev.shape[0],count=1,dtype='int16',transform=tx,crs='EPSG:4326',compress='deflate',tiled=True,nodata=-32768) as r:
        r.write(elev,1);r.set_band_description(1,'GEBCO 2025 signed relief metres, GMT 10 arcminute filtered product');r.update_tags(AREA_OR_POINT='Area',unit='m',source='https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29')
    h=np.array([-10000,-7000,-5000,-3500,-2000,-1000,-200,-1,0,300,1000,2200,3600,6500])
    palette=np.array([[9,18,49],[19,43,90],[26,64,117],[33,96,146],[47,129,158],[81,156,172],[136,190,186],[191,219,195],[67,104,71],[117,138,87],[161,148,108],[160,132,108],[190,181,167],[253,248,235]])
    terrain=np.stack([np.interp(elev,h,palette[:,k]) for k in range(3)],axis=2).astype('uint8')
    Image.fromarray(terrain).save(OUT/'GEBCO-depth-colour.jpg',quality=95)
    credit='GEBCO Bathymetric Compilation Group, 2025. GEBCO_2025 Grid, doi:10.5285/37c52e96-24ea-67ce-e063-7086abc05f29, resampled via GMT 10 arc minutes.'
    setup={'earthMetresPerGltfMetre':EARTH_RADIUS,'north':'+Y','longitudeZero':'+X','longitude90East':'-Z','heightExaggeration':1,'horizontalReference':'WGS84','heightReference':'GEBCO nominal mean sea level; local source datum differences possible; geoid undulation not added','filterFwhmKm':52.4}
    glb(OUT/'Ziemia-batymetria-2025.glb','GEBCO_signed_terrain',sphere(elev/EARTH_RADIUS),OUT/'GEBCO-depth-colour.jpg',dict(setup,textureMeaning='Hypsometric and bathymetric numeric scale, not an optical photograph'),credit)
    imgs=[Image.open(RAW/f'{s}.png').convert('RGBA') for s in ('west','east')]
    atlas=Image.new('RGBA',(8192,4096))
    for i,img in enumerate(imgs):
        assert img.size==(4096,4096)
        atlas.paste(img,(i*4096,0))
    al=np.asarray(atlas.getchannel('A'))
    atlas.getchannel('A').save(RAW/'VIIRS-20250920-alpha.png',optimize=True)
    rgb=Image.new('RGB',atlas.size,'black');rgb.paste(atlas,mask=atlas.getchannel('A'));rgb.save(OUT/'VIIRS-20250920-8K.jpg',quality=91,subsampling=0)
    glb(OUT/'Ziemia-VIIRS-20250920-8K.glb','Earth_VIIRS_NOAA20_20250920',sphere(np.maximum(elev,0)/EARTH_RADIUS),OUT/'VIIRS-20250920-8K.jpg',dict(setup,acquisitionDayUTC='2025-09-20',imagery='Original swath observations mosaicked by NASA GIBS; dark gaps have no synthesized fill; observed clouds in the texture are imaging data, not reconstructed volume.'),credit+' Imagery provided by NASA Worldview, part of NASA EOSDIS. NOAA-20 VIIRS Corrected Reflectance (True Color), 2025-09-20.')
    print('alphaCounts',np.unique(al,return_counts=True),'minMax',int(elev.min()),int(elev.max()),flush=True)
if __name__=='__main__':main()
