"""Exact millimeter geometry exports; these formats do not certify printability."""
from __future__ import annotations
import hashlib
import struct
import zipfile
from pathlib import Path
import numpy as np


def checked_arrays(vertices, faces):
    v=np.asarray(vertices,dtype=np.float64)
    f=np.asarray(faces)
    if (v.ndim!=2 or v.shape[1]!=3 or len(v)<3 or f.ndim!=2 or f.shape[1]!=3
            or f.dtype.kind not in 'iu' or not 1<=len(f)<=2_000_000
            or not np.isfinite(v).all() or f.min()<0 or f.max()>=len(v)):
        raise ValueError('INVALID_PRINT_EXPORT_GEOMETRY')
    return v,f.astype(np.int64,copy=False)


def write_stl(path,vertices_mm,faces):
    """Binary STL uses millimeter coordinates; importer must select mm."""
    v,f=checked_arrays(vertices_mm,faces)
    if np.any(np.abs(v)>np.finfo(np.float32).max):
        raise ValueError('STL_COORDINATE_RANGE')
    path=Path(path)
    with path.open('xb') as stream:
        stream.write(b'WORLDIFACT EXPERIMENT; UNITS=MM; SUPPLIER REVIEW REQUIRED'.ljust(80,b' '))
        stream.write(struct.pack('<I',len(f)))
        dtype=np.dtype([('normal','<f4',(3,)),('vertices','<f4',(3,3)),('attribute','<u2')])
        for start in range(0,len(f),32768):
            triangles=v[f[start:start+32768]]
            normal=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
            lengths=np.linalg.norm(normal,axis=1)
            if np.any(lengths<=1e-12):raise ValueError('DEGENERATE_PRINT_TRIANGLE')
            normal/=lengths[:,None]
            records=np.zeros(len(triangles),dtype=dtype)
            records['normal']=normal;records['vertices']=triangles
            stream.write(records.tobytes())


def write_3mf(path,vertices_mm,faces):
    """Stream the complete indexed mesh into a standards-shaped 3MF container."""
    v,f=checked_arrays(vertices_mm,faces)
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        archive.writestr('[Content_Types].xml',
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
            '</Types>')
        archive.writestr('_rels/.rels',
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            '</Relationships>')
        with archive.open('3D/3dmodel.model','w',force_zip64=True) as stream:
            stream.write(b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                b'<metadata name="Title">WORLDIFACT MAKE experiment - supplier review required</metadata>'
                b'<resources><object id="1" type="model"><mesh><vertices>')
            for start in range(0,len(v),4096):
                stream.write(''.join('<vertex x="%.17g" y="%.17g" z="%.17g"/>'%tuple(p)
                    for p in v[start:start+4096]).encode())
            stream.write(b'</vertices><triangles>')
            for start in range(0,len(f),4096):
                stream.write(''.join('<triangle v1="%d" v2="%d" v3="%d"/>'%tuple(p)
                    for p in f[start:start+4096]).encode())
            stream.write(b'</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')


def file_evidence(path):
    path=Path(path)
    with path.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
    return {'filename':path.name,'bytes':path.stat().st_size,'sha256':sha}


def print_export_set(report, names):
    """All four MAKE outputs, or an explicit refusal; no partial success."""
    expected={'make.glb','make.stl','make.3mf','make.blend'}
    if (type(report) is not dict or report.get('status') not in ('REFUSED','REVIEW_REQUIRED')
            or type(report.get('makeArtifactsExported')) is not bool
            or any(report.get(k) is not False for k in ('printReady','supplierAccepted','visualAccepted'))):
        raise ValueError('INVALID_PRINT_REPORT')
    actual=expected & set(names)
    if report['makeArtifactsExported']:
        if report['status']!='REVIEW_REQUIRED' or actual!=expected:
            raise ValueError('INCOMPLETE_MAKE_EXPORT_SET')
    elif actual:
        raise ValueError('UNREPORTED_MAKE_EXPORT')
    return expected if report['makeArtifactsExported'] else set()
