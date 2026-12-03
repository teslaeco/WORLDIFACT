"""Export dimensional condensate and a display transfer into an OpenVDB volume."""
from pathlib import Path
import numpy as np
import pyopenvdb as vdb

ROOT=Path(__file__).resolve().parent
q=np.load(ROOT/'tmp/q-xyz.npy')
density=np.asarray(1-np.exp(-q/.00012),dtype='f4')
grids=[]
for name,array,unit in [('density',density,'visual proxy 1-exp(-q/0.00012), dimensionless'),
                        ('condensate',q,'modelled water+ice mass fraction, kg/kg')]:
    grid=vdb.FloatGrid()
    grid.name=name
    grid.gridClass=vdb.GridClass.FOG_VOLUME
    grid.transform=vdb.createLinearTransform([[2500,0,0,0],[0,2500,0,0],[0,0,250,0],[-225000,-220000,0,1]])
    grid.copyFromArray(array);grid.prune()
    grid.creator='WORLDIFACT'
    grid.updateMetadata({'sources':'NOAA GOES-16/18 ABI; Copernicus ERA5 19Z 2025-03-14',
        'quantity':unit,'crs':'AEQD WGS84 centred at 33.25N, 111W. East, north, up metres.',
        'coverage':'Only stereo and ERA5 overlap; obscured, unmatched or below threshold voxels have zero display density. See arizona-cloud-volume.npz for masks.'})
    grids.append(grid)
dest=ROOT/'out'/'arizona-abi-era5.vdb'
vdb.write(str(dest),grids=grids)
for name,array in [('density',density),('condensate',q)]:
    grid=vdb.read(str(dest),name)
    rec=np.zeros_like(array)
    grid.copyToArray(rec)
    assert np.array_equal(rec,array)
    assert grid.activeVoxelCount()==np.count_nonzero(array)
    print(name,grid.activeVoxelCount(),grid.transform.voxelSize(),dest.stat().st_size)
