"""Fail-closed offline STL geometry preflight. Watertight != print-ready.
Real Blender wall thickness/intersection + slicer print-bed/toolpath checks remain
separate gates. No network, R2, GPU, material or user-account side effects.
"""
import argparse, json, math, struct
from pathlib import Path
from collections import Counter
MAX_TRIANGLES=3_000_000
MAX_LENGTH=84+50*MAX_TRIANGLES

def vertex(value):
    if any(not math.isfinite(x) or abs(x)>5000 for x in value):
        raise ValueError('STL_NONFINITE_VERTEX')
    return tuple(round(float(x),6) for x in value)

def analyze_stl(path,units='mm'):
    path=Path(path)
    if units!='mm': raise ValueError('STL_EXPLICIT_MM_REQUIRED')
    if path.is_symlink() or not path.is_file(): raise ValueError('STL_SOURCE_INVALID')
    size=path.stat().st_size
    if size<134 or size>MAX_LENGTH or (size-84)%50:
        raise ValueError('STL_BINARY_LENGTH_INVALID')
    directed=Counter(); edges=Counter(); lo=[math.inf]*3;hi=[-math.inf]*3; volume6=0.0
    with path.open('rb') as f:
        head=f.read(84)
        n=struct.unpack_from('<I',head,80)[0]
        if not 1<=n<=MAX_TRIANGLES or size!=84+50*n:raise ValueError('STL_TRIANGLE_COUNT_INVALID')
        for _ in range(n):
            raw=f.read(50)
            if len(raw)!=50:raise ValueError('STL_TRUNCATED')
            data=struct.unpack('<12fH',raw)
            a,b,c=(vertex(data[i:i+3]) for i in (3,6,9))
            if a==b or b==c or c==a:raise ValueError('STL_DEGENERATE_FACE')
            ab=[b[i]-a[i] for i in range(3)];ac=[c[i]-a[i] for i in range(3)]
            cross=(ab[1]*ac[2]-ab[2]*ac[1], ab[2]*ac[0]-ab[0]*ac[2], ab[0]*ac[1]-ab[1]*ac[0])
            if sum(x*x for x in cross)<1e-14:raise ValueError('STL_ZERO_AREA_FACE')
            volume6+=a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0])
            for v in (a,b,c):
                for i in range(3):lo[i]=min(lo[i],v[i]);hi[i]=max(hi[i],v[i])
            for u,v in ((a,b),(b,c),(c,a)):
                edges[(u,v) if u<v else (v,u)]+=1;directed[(u,v)]+=1
    holes=sum(count!=2 for count in edges.values())
    winding=sum(count==2 and (directed[(a,b)]!=1 or directed[(b,a)]!=1) for (a,b),count in edges.items())
    dims=[round(hi[i]-lo[i],3) for i in range(3)]
    volume=volume6/6
    reasons=[]
    if holes:reasons.append('OPEN_OR_NONMANIFOLD')
    if winding:reasons.append('INCONSISTENT_WINDING')
    if not math.isfinite(volume) or volume<=0.001:reasons.append('NONPOSITIVE_VOLUME')
    if any(x<0.01 for x in dims):reasons.append('DEGENERATE_BOUNDS')
    return {'revision':'worldifact-print-geometry-v1','stlBytes':size,'triangles':n,
      'boundsMm':dims,'volumeMm3':round(volume,3),'nonmanifoldEdges':holes,'windingDefects':winding,
      'geometryPassed':not bool(reasons),'printReady':False,'defects':reasons,
      'status':'REQUIRES_REPAIR' if reasons else 'AWAITING_SLICER_AND_THICKNESS_VALIDATION',
      'notChecked':['self_intersections','minimum_wall_thickness','overhang_support',
        'slicer_toolpath','printer_fit','physical_print_test']}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('binary_stl',type=Path);parser.add_argument('--units',default='mm')
    args=parser.parse_args()
    try:report=analyze_stl(args.binary_stl,args.units);exit_code=0 if report['geometryPassed'] else 2
    except (ValueError,OSError,struct.error):
        report={'revision':'worldifact-print-geometry-v1','printReady':False,'status':'REFUSED_UNVERIFIED_STL'};exit_code=2
    print(json.dumps(report,sort_keys=True))
    raise SystemExit(exit_code)
