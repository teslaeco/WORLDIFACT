"""Create an editable Unreal Landscape and a self-contained Roblox Studio terrain place."""
from pathlib import Path
from xml.etree import ElementTree as ET
import json
import numpy as np
import rasterio
from scipy.ndimage import map_coordinates
from PIL import Image

out=Path(__file__).resolve().parents[1]/'out'
for target in ('Unreal','Roblox'):
    (out/'DCC'/target).mkdir(parents=True,exist_ok=True)
with rasterio.open(out/'Copernicus-DSM.tif') as d:
    height = d.read(1)
with rasterio.open(out/'SnowIce-openEO.tif') as d:
    snow = d.read(1)
# The Landscape edge vertices match the outermost centres of the 320x320 DSM mesh.
u = np.linspace(0,319,253)
rows,cols = np.meshgrid(u,u,indexing='ij')
true = map_coordinates(height.astype('float64'), [rows,cols], order=1)
encoded = np.rint((true-3000)*10+32768).astype('<u2')
decoded = 3000+(encoded.astype('float64')-32768)/10
err = np.abs(true-decoded).max()
assert err <= 0.05001
Image.fromarray(encoded).save(out/'DCC/Unreal/Aletsch-Landscape.png')
assert np.array_equal(encoded,np.asarray(Image.open(out/'DCC/Unreal/Aletsch-Landscape.png')))
xy_cm=7975/252*100
(out/'DCC/Unreal/Landscape.json').write_text(json.dumps({
    'width':253,'height':253,'components_per_side':4,'sections_per_component':1,'quads_per_section':63,
    'xy_scale_cm':xy_cm,'z_scale_cm':1280,'height_at_uint16_32768_m_EGM2008':3000,
    'decoded_orthometric_height_m':'3000 + (uint16-32768)*0.1',
    'actor_z_cm_for_local_datum_2250m':75000,'origin_at_center':{'EPSG':32632,'east_m':427800,'north_m':5148200},
    'raster_rows':'north to south','columns':'west to east','vertex_span_m':7975,
    'max_height_quantization_error_m':round(float(err),6)},indent=2))
# Roblox smooth terrain runs on 4-stud voxels; display gross topography at a true vertical-to-horizontal scale.
edge=128
grid=(np.arange(edge)+.5)/edge
yy,xx=np.meshgrid(grid,grid,indexing='ij')
h=map_coordinates(height,[yy*320-.5,xx*320-.5],order=1,mode='nearest')
s=map_coordinates(snow,[yy*400-.5,xx*400-.5],order=0,mode='nearest')
heights=np.rint(h-2250).astype('uint16')
assert np.max(np.abs(heights.astype('float64')+2250-h))<=.51
payload=''.join(f'{v:04x}{m:02x}' for v,m in zip(heights.ravel(),s.ravel()))
# The sign and order of rows/columns keep east right and north towards Roblox -Z.
lua='''-- Copernicus GLO-30 relief and original Sentinel-2B class 11. Units: 15.625 metres/stud.
local encoded = "''' + payload + '''"
local terrain = workspace.Terrain
local edge = 128
local block = 16
local top = 28
local function unpackCell(x,z)
    local offset = (z*edge+x)*6+1
    return tonumber(encoded:sub(offset,offset+3),16), tonumber(encoded:sub(offset+4,offset+5),16)
end
for z0=0,edge-1,block do
    for x0=0,edge-1,block do
        local materials,occupancies={},{}
        for x=1,block do
            materials[x],occupancies[x]={},{}
            for y=1,top do
                materials[x][y],occupancies[x][y]={},{}
                for z=1,block do
                    local h,snow=unpackCell(x0+x-1,z0+z-1)
                    local layers=h/62.5
                    local volume=math.clamp(layers-y+1,0,1)
                    local surface=volume>0 and y>=math.floor(layers)
                    local material=Enum.Material.Rock
                    if volume==0 then material=Enum.Material.Air
                    elseif surface and snow==1 then material=Enum.Material.Snow end
                    materials[x][y][z]=material
                    occupancies[x][y][z]=volume
                end
            end
        end
        local low=Vector3.new((x0-64)*4,0,(z0-64)*4)
        local high=low+Vector3.new(block*4,top*4,block*4)
        terrain:WriteVoxels(Region3.new(low,high),4,materials,occupancies)
    end
    task.wait()
end
'''
# Roblox XML natural formats. Studio runs Terrain creation on Play.
def item(parent,clas,ref,name):
    el=ET.SubElement(parent,'Item',{'class':clas,'referent':ref})
    props=ET.SubElement(el,'Properties')
    ET.SubElement(props,'string',name='Name').text=name
    return el,props
rb=ET.Element('roblox',{'version':'4'})
ws,wsp=item(rb,'Workspace','RBX0','Workspace')
spawn,ss=item(ws,'SpawnLocation','RBX1','Field start')
ET.SubElement(ss,'bool',name='Anchored').text='true'
ET.SubElement(ss,'bool',name='Neutral').text='true'
ET.SubElement(ss,'float',name='Transparency').text='1'
size=ET.SubElement(ss,'Vector3',name='size')
for k,v in zip('XYZ',[4,1,4]):ET.SubElement(size,k).text=str(v)
frame=ET.SubElement(ss,'CoordinateFrame',name='CFrame')
for k,v in zip(['X','Y','Z','R00','R01','R02','R10','R11','R12','R20','R21','R22'],[0,float(heights[64,64]/15.625)+3,0,1,0,0,0,1,0,0,0,1]):
    ET.SubElement(frame,k).text=str(v)
server,_=item(rb,'ServerScriptService','RBX2','ServerScriptService')
script,props=item(server,'Script','RBX3','BuildAletsch')
ET.SubElement(props,'ProtectedString',name='Source').text=lua
place=out/'DCC/Roblox/Aletsch.rbxlx'
ET.ElementTree(rb).write(place,encoding='utf-8',xml_declaration=True)
code=ET.parse(place).find(".//ProtectedString[@name='Source']").text
loaded=code.split('local encoded = "')[1].split('"')[0]
assert len(loaded)==edge*edge*6 and max(heights.ravel())/62.5<28
assert all(int(loaded[i*6:i*6+4],16)==v for i,v in enumerate(heights.ravel()))
print('Landscape 253² max height quantization error',err,'m; Roblox decoded',edge**2,'geolocated cells.')
