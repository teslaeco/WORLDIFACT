"""Draw the original RGB observations and the approved wave estimates."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import rasterio

ROOT=Path(__file__).resolve().parent
meta=json.loads((ROOT/'result.json').read_text())
rows=list(csv.DictReader((ROOT/'windows.csv').open()))
fig,axes=plt.subplots(1,2,figsize=(14,6.5),dpi=144,facecolor='#f3f2ea')
fig.subplots_adjust(left=.04,right=.97,top=.78,bottom=.22,wspace=.09)
for ax,scene in zip(axes,sorted(meta['scenes'],key=lambda s:s['granule_time'])):
    sid=scene['item']
    rgb=[]
    for color in ['red','green','blue']:
        with rasterio.open(ROOT/f'{sid}-{color}.tif') as ds:
            rgb.append(ds.read(1).astype(float))
    rgb=np.stack(rgb,axis=2)
    # Identical soft-knee stretch across scenes and bands, preserving relative brightness.
    img=np.arcsinh(np.maximum(rgb,0)/300.)/np.arcsinh(2800./300.)
    ax.imshow(np.clip(img,0,1))
    for r in rows:
        if r['item']!=sid or r['kind']!='water' or r['pass']!='True':
            continue
        x,y=int(r['x'])+48,int(r['y'])+48
        bearing=np.deg2rad(float(r['red_direction_degrees_grid_north']))
        dx,dy=np.sin(bearing)*28,-np.cos(bearing)*28
        ax.annotate('',xy=(x+dx,y+dy),xytext=(x-dx/3,y-dy/3),arrowprops={'arrowstyle':'-|>','facecolor':'#ffda64','edgecolor':'#0d2931','linewidth':1.05,'mutation_scale':12})
    ax.plot([33,133],[467,467],color='white',lw=2.8)
    ax.text(34,457,'1 km',color='white',fontsize=9,weight='bold')
    ax.set_axis_off()
    sp=scene['apparent_crest_speed_m_s']
    ax.set_title(f"Sentinel-{sid[1:3]}   ·   {scene['granule_time'][11:16]} UTC",loc='left',fontsize=14,color='#1b3e4b',fontweight='bold')
    ax.text(0,-.11,f"{sp['median']:.2f} m/s   ·   {scene['accepted_water_windows']} / {scene['water_windows']} water windows passed",transform=ax.transAxes,fontsize=12,color='#153f48')
fig.text(.04,.92,'Tracking wave crests at Nazaré',fontsize=25,fontweight='bold',color='#102f3d')
fig.text(.04,.857,'Portugal   /   29 March 2025   /   Surface wave pattern motion from the visible Sentinel-2 bands',fontsize=12,color='#385660')
fig.text(.04,.115,'Arrows show the direction of apparent crest propagation. Both medians use the same 10 m pixel grid and 1.005 s blue–red band delay.',fontsize=10,color='#254651')
fig.text(.04,.061,'Contains modified Copernicus Sentinel data (2025), distributed by Element 84 Earth Search. Analysis and figure: WORLDIFACT.',fontsize=9,color='#4d6870')
fig.savefig(ROOT/'nazare-wave-crests.jpg',dpi=144)
