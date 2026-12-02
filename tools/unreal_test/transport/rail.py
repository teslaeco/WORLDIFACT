from geometry import *


def build():
    body=Part("Streamlined railcar shell")
    glazing=Part("Laminated glazing and door seals")
    details=Part("Lamp modules and exterior fittings")
    cells=Part("Curved rooftop photovoltaic laminates")
    under=Part("Rail bogies disc brakes and couplers")
    metal="Brushed alloy"; dark="Milled graphite"
    ys=[-8.8,-8.5,-7.8,-6.6,-5.7,0,5.7,6.6,7.8,8.5,8.8]
    hw=[.50,.93,1.25,1.385,1.395,1.395,1.395,1.385,1.25,.93,.50]
    top=[1.85,2.17,2.98,3.46,3.54,3.55,3.54,3.46,2.98,2.17,1.85]
    def nose(y):return interpolate(list(zip(ys,hw)),y)
    def roof(y):return interpolate(list(zip(ys,top)),y)
    def side(y,z,s=1):
        h=roof(y); floor=.75
        q=max(0,min(1,(z-floor)/(h-floor)))
        return s*nose(y)*interpolate([(0,.82),(.08,.95),(.21,.995),(.43,1),(.65,.982),(.80,.935),(.90,.87),(1,.71)],q)
    def roofpoint(x,y,h=0):
        return (x,y,roof(y)+.071*(1-(x/(.71*nose(y)))**2)+h)
    for s in (-1,1):
        bands=[(.0,.16,"Milled graphite"),(.16,.395,"Ceramic pearl"),(.395,.436,"Marine enamel"),(.436,.454,"Ceramic amber"),(.454,.50,"Marine enamel"),(.50,.85,"Marine enamel"),(.85,1.,"Ceramic pearl")]
        for lo,hi,material in bands:
            rows=[]
            for y in gridnum(-8.8,8.8,129):
                rows.append([(side(y,z,s),y,z) for z in gridnum(.75+lo*(roof(y)-.75),.75+hi*(roof(y)-.75),12)])
            body.grid(rows,material)
    body.grid([[roofpoint(nose(y)*.71*q,y) for q in gridnum(-1,1,31)] for y in gridnum(-8.8,8.8,129)],"Marine enamel")
    for end in (-1,1):
        y=end*8.8
        body.grid([[ (side(y,z)*q,y,z) for q in gridnum(-1,1,19)] for z in gridnum(.75,roof(y),14)],"Marine enamel")
        # Swept pilot windscreen follows changing roof and shoulder on the tapered cab.
        rows=[]
        for yabs in gridnum(6.67,8.38,31):
            y=end*yabs
            rows.append([roofpoint(q*.782*nose(y),y,.022) for q in gridnum(-1,1,35)])
        glazing.grid(rows,"Cabin glazing")
        for s in (-1,1):
            tube(glazing,[row[0 if s<0 else -1] for row in rows],.031,dark)
        for row in (rows[0],rows[-1]):tube(glazing,row,.029,dark)
        x,y,z=rows[-1][9]
        tube(details,[(x-.10,y-.06*end,z+.038),(x+.24,y-.30*end,z+.127)],.013,dark)
        for s in (-1,1):
            for j in range(2):
                path=[]
                for t in gridnum(0,1,18):
                    y=end*(8.75-.47*t)
                    z=1.44+.21*t+.064*j
                    path.append((side(y,z,s)*1.011,y,z))
                tube(details,path,.046,dark)
                tube(details,[(x*1.009,y,z) for x,y,z in path],.024,"Lamp white" if end>0 else "Red optics")
        # Removable centre nose panel, destination display and articulated
        # coupler head at the end of the draft gear.
        def badge(outline,material,offset=.0):
            ring=[(x,end*(8.807+offset),z) for x,z in outline]
            details.patch(ring,[tuple(range(len(ring)))],material)
            tube(details,[*ring,ring[0]],.012,dark,10)
        badge([(-.367,1.49),(-.32,1.64),(.32,1.64),(.367,1.49)],"Cabin glazing")
        for i in range(12):
            x=-.263+i*.047
            for j in range(2 if i%3 else 1):
                box(details,(x,end*8.822,1.536+j*.035),(.028,.018,.013),"Indicator",.003)
        badge([(-.32,.92),(-.405,1.29),(-.36,1.38),(.36,1.38),(.405,1.29),(.32,.92)],"Marine enamel",.005)
        for z in (1.06,1.1,1.14):
            tube(details,[(x,end*8.831,z) for x in gridnum(-.24,.24,11)],.006,metal,7)
        for s in (-1,1):
            tube(details,[(s*.395,end*8.828,.987),(s*.395,end*8.828,1.135)],.017,metal)
        box(under,(0,end*8.47,.84),(.26,.39,.22),dark,.046)
        box(under,(0,end*8.80,.85),(.39,.32,.28),"Brake steel",.046)
        for s in (-1,1):
            tube(under,[(s*.19,end*8.13,.91),(s*.32,end*8.59,.66),(s*.22,end*8.70,.70)],.038,"Elastomer")
    # Rounded inset passenger windows projected per vertex onto shaped aluminium flanks.
    def window(yc,zc,length,height,s):
        w=length/2; h=height/2; r=min(.13,h*.34,w*.4)
        outline=[]
        for sy,sz,start in [(1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)]:
            for a in gridnum(start,start+90,8):
                a=math.radians(a);y=yc+sy*(w-r)+r*math.cos(a);z=zc+sz*(h-r)+r*math.sin(a)
                outline.append((side(y,z,s)+s*.022,y,z))
        n=len(outline)
        rings=[]
        for t in gridnum(.009,1,8):
            ring=[]
            for _,y,z in outline:
                y=yc+t*(y-yc);z=zc+t*(z-zc)
                ring.append((side(y,z,s)+s*.023,y,z))
            rings.append(ring)
        glazing.grid(rings,"Cabin glazing",True,True)
        glazing.patch(rings[0],[tuple(range(n))],"Cabin glazing")
        tube(glazing,[*outline,outline[0]],.026,dark)
    for s in (-1,1):
        for y in (-6.68,-4.62,-3.15,-1.68,-.21,1.26,2.73,4.20,6.68):
            window(y,2.57,1.10 if abs(y)>6 else 1.27,.72,s)
        for door in (-5.72,5.52):
            for shift in (-.215,.215):
                y=door+shift
                outline=[(side(yy,z,s)+s*.024,yy,z) for yy,z in [(y-.211,1.19),(y+.211,1.19),(y+.211,2.98),(y-.211,2.98),(y-.211,1.19)]]
                tube(glazing,outline,.015,dark)
                window(y,2.54,.298,.59,s)
            for h in (.99,1.08):
                box(details,(s*1.329,door,h),(.22,1.05,.051),metal,.022)
            for k in range(7):
                box(details,(s*1.415,door-.31+k*.097,1.45),(.038,.046,.27),"Ceramic amber",.013)
        for y in gridnum(-4.9,4.9,70):
            z=1.333
            tube(details,[(side(y,z,s)+s*.012,y,z),(side(y,z+.013,s)+s*.013,y,z+.013)],.014,metal,8)
    # Each cell is its own chamfered surface flush with the curved roof; physical busbars sit above glass.
    for cy in gridnum(-6.28,6.28,38):
        for cx in (-.713,-.427,-.142,.142,.427,.713):
            w=.132; l=.152; bevel=.023
            XY=[(-w,-l+bevel),(-w+bevel,-l),(w-bevel,-l),(w,-l+bevel),(w,l-bevel),(w-bevel,l),(-w+bevel,l),(-w,l-bevel)]
            rim=[roofpoint(cx+x,cy+y,.016) for x,y in XY]
            cells.patch(rim,[tuple(range(8))],"Cell glass")
            for off in (-.060,.060):
                cells.grid([[roofpoint(cx+off+u,cy+v,.018) for u in (-.0018,.0018)] for v in (-l+.007,l-.007)],"Cell silver",False)
        if abs(cy)<6.20:
            tube(cells,[roofpoint(x,cy+.168,.017) for x in gridnum(-.88,.88,25)],.006,metal)
    for cx in (-.882,.882):
        tube(cells,[roofpoint(cx,y,.031) for y in gridnum(-6.5,6.5,80)],.018,metal)
    box(under,(0,0,.74),(2.21,15.7,.18),dark,.08)
    for y in (-3.57,-1.96,.22,2.54):
        box(under,(0,y,.616),(1.89,1.29,.33),dark,.061)
        for s in (-1,1):
            for j in range(9):
                box(under,(s*.953,y-.49+j*.12,.60),(.036,.045,.222),metal,.01)
    for yb in (-5.48,5.48):
        for s in (-1,1):
            box(under,(s*.83,yb,.65),(.26,2.66,.316),dark,.109)
            for p in (-.45,.45):
                xx=s*.96; yy=yb+p
                tube(under,[(xx+.100*math.cos(a),yy+.100*math.sin(a),.71+.23*(a/(TAU*4))) for a in gridnum(0,TAU*4,56)],.021,"Brake steel")
            tube(under,[(s*.99,yb-1.17,.49),(s*1.02,yb+.93,.79)],.039,metal)
        for y in (yb-.95,yb+.95):
            tube(under,[(-.806,y,.416),(.806,y,.416)],.077,dark,36)
            for s in (-1,1):
                w=Part(("Wheelset_%s_%s"%(str(y).replace(".","_"),"L" if s<0 else "R")),(s*.74,y,.416))
                revolve(w,(s*.74,y,.416),[(s*-.076,.091),(s*-.076,.438),(s*-.058,.444),(s*-.041,.415),(s*.066,.408),(s*.074,.381),(s*.051,.365),(s*.011,.33),(s*.003,.155),(s*.064,.115),(s*.064,.091),(s*-.076,.091)],"Brake steel",96)
                revolve(w,(s*.59,y,.416),[(-.032,.08),(-.032,.265),(.032,.265),(.032,.08),(-.032,.08)],metal,72)
                box(under,(s*.93,y,.415),(.20,.32,.25),"Milled graphite",.06)
