from geometry import *


def build():
    shell=Part("Painted aluminium monocoque")
    glass=Part("Canopy and glazing")
    trim=Part("Coachlines and openings")
    cabin=Part("Cockpit")
    base=Part("Floor pan and suspension")
    lamps=Part("Lamps and optical blades")
    paint="Atlantic enamel"; black="Milled graphite"; silver="Brushed alloy"
    ys=[-2.27,-2.16,-1.84,-1.38,-.72,.05,.83,1.29,1.8,2.12,2.26]
    widths=[.58,.85,.956,.987,.926,.912,.946,.968,.874,.734,.55]
    heights=[.67,.79,.86,.93,.875,.83,.79,.80,.68,.555,.495]
    def width(y): return interpolate(list(zip(ys,widths)),y)
    def high(y): return interpolate(list(zip(ys,heights)),y)
    def arch(y):
        d=min(abs(y+1.38),abs(y-1.29))
        # Tire envelope, rocker and continuously rounded wheel-arch ends.
        if d>=.386:return .209
        return max(.209,.34+.391*math.sqrt(max(0,1-(d/.386)**2)))
    rows=[]
    for y in sorted(set(gridnum(ys[0],ys[-1],181)+ys)):
        w=width(y); h=high(y); a=arch(y)
        haunch=.067*(math.exp(-((y+1.38)/.55)**2)+math.exp(-((y-1.29)/.55)**2))
        flank=[(.0,.171),(.45,.169),(.72,.192),(.79,.205+.49*(a-.209)),(.936,a),(.983,a+.018),(1,a+(h+haunch-a)*.48),(.997,h+haunch-.052),(.956,h+haunch+.008),(.89,h+haunch+.029),(.78,h+.021),(.58,h+.003),(.32,h+.008),(0,h+.023)]
        ring=[(x*w,y,z) for x,z in flank]+[(-x*w,y,z) for x,z in flank[-2:0:-1]]
        rows.append(ring)
    shell.grid(rows,paint,True,True,True)
    for sign in (-1,1):
        for axle in (-1.38,1.29):
            archline=[(sign*(width(y)*.977),y,arch(y)+.019) for y in gridnum(axle-.385,axle+.385,66)]
            tube(trim,archline,.012,black)
        path=[(sign*width(y)*.969,y,.216) for y in gridnum(-.97,.88,28)]
        tube(trim,path,.037,black,12)
        tube(trim,[(x,y,z+.033) for x,y,z in path],.008,silver)
        # Grille blades and independent, curved light signatures.
        for i in range(7):
            y=2.23-i*.001; z=.268+i*.025
            tube(trim,[(sign*x,y-.092*x*x,z) for x in gridnum(.045,.635,19)],.009,black)
        for dz in (0,.033):
            path=[(sign*(.48+.34*t),2.22-.38*t,.502+.135*t+dz) for t in gridnum(0,1,26)]
            tube(lamps,path,.022,black,14)
            tube(lamps,[(x,y+.009,z+.011) for x,y,z in path],.010,"Lamp white")
        for j in range(5):
            y=1.18+j*.065
            tube(trim,[(sign*x,y+.1*(x-.45),high(y)+.033) for x in gridnum(.42,.66,9)],.009,black)
        tube(lamps,[(sign*x,-2.255+.151*x*x,.662+.021*x) for x in gridnum(.028,.835,23)],.019,"Red optics")
        # Recessed door and flush pull on side.
        door=[(-.94,.79),(-.84,.51),(-.66,.34),(.58,.34),(.79,.49),(.86,.769),(.48,.805),(-.2,.835),(-.94,.79)]
        tube(trim,[(sign*(width(y)*.999),y,z) for y,z in door],.0047,black,7)
        box(trim,(sign*(width(-.63)+.007),-.63,.735),(.023,.162,.024),silver,.009)
        tube(trim,[(sign*.78,.46,.916),(sign*.95,.42,.954),(sign*1.022,.42,.971)],.022,black)
        box(shell,(sign*1.017,.419,.988),(.187,.154,.086),paint,.036)
        box(trim,(sign*1.015,.345,.991),(.149,.01,.053),"Cabin glazing",.004)
    # Shaped nose valance laid over the curved leading face. Every secondary
    # slat and projector is ahead of its backing plane and follows the same profile.
    def leading(x):
        return interpolate([(0,2.272),(.49,2.272),(.59,2.253),(.70,2.167),(.81,2.001),(.88,1.79)],abs(x))
    def nose_inlet(outline):
        midx=sum(x for x,z in outline)/len(outline)
        midz=sum(z for x,z in outline)/len(outline)
        rim=[(x,leading(x)+.009,z) for x,z in outline]
        inner=[(midx+.92*(x-midx),leading(midx+.92*(x-midx))+.017,midz+.81*(z-midz)) for x,z in outline]
        trim.grid([rim,inner],black,False,True)
        trim.patch(inner,[tuple(range(len(inner)))],"Elastomer")
        tube(trim,[*rim,rim[0]],.008,black)
    nose_inlet([(-.54,.393),(-.48,.421),(.48,.421),(.54,.393),(.454,.244),(-.454,.244)])
    for z in (.272,.300,.328,.356,.384):
        width_in=.446+(z-.272)*.41
        tube(trim,[(x,leading(x)+.029,z) for x in gridnum(-width_in,width_in,37)],.008,"Milled graphite",7)
    for x in gridnum(-.37,.37,12):
        tube(trim,[(x,leading(x)+.024,.25),(x+.011,leading(x+.011)+.024,.411)],.004,"Brake steel",6)
    for sign in (-1,1):
        nose_inlet([(sign*x,z) for x,z in [(.588,.407),(.757,.436),(.81,.428),(.759,.271),(.557,.272)]])
        for i in range(4):
            z=.293+i*.031
            tube(trim,[(sign*x,leading(x)+.028,z+.028*(x-.59)/.18) for x in gridnum(.598,.75,14)],.007,"Brake steel",8)
        outline=[(.527,.473),(.552,.521),(.755,.596),(.80,.586),(.76,.536),(.60,.469)]
        pts=[(sign*x,leading(x)+.019,z) for x,z in outline]
        lamps.patch(pts,[tuple(range(len(pts)))],"Cabin glazing")
        tube(lamps,[*pts,pts[0]],.008,black,9)
        for i in range(4):
            x=.582+i*.043; z=.498+i*.017
            tube(lamps,[(sign*(x-.008),leading(x-.008)+.028,z-.006),(sign*(x+.013),leading(x+.013)+.028,z+.008)],.009,"Lamp white")
        tube(lamps,[(sign*x,leading(x)+.029,.499+(x-.531)*.343) for x in gridnum(.531,.781,23)],.007,"Lamp white",8)
        # Body-colour shutline along hood reaching the windscreen.
        tube(trim,[(sign*width(y)*(.52+.15*(2.09-y)),y,high(y)+.023) for y in gridnum(.96,2.09,41)],.0032,black,6)
    tube(trim,[(x,leading(x)+.028,.22+.012*(abs(x)/.8)**2) for x in gridnum(-.797,.797,61)],.013,black)
    box(base,(0,-.04,.178),(1.41,3.93,.092),black,.043)
    for sign in (-1,1):
        for x in (.20,.42,.63):
            box(base,(sign*x,-1.99,.23),(.022,.45,.14),black,.009)
    # Independent glazing loft. Material changes at actual side glass, pillars and front/rear glass.
    cy=[-1.74,-1.38,-1.04,-.74,-.38,.03,.36,.66,.96,1.11]
    rz=[.867,.987,1.177,1.306,1.37,1.358,1.276,1.115,.909,.807]
    cw=[.685,.759,.787,.783,.785,.79,.792,.793,.786,.72]
    def cp(y,u,sgn,off=0):
        top=interpolate(list(zip(cy,rz)),y); w=interpolate(list(zip(cy,cw)),y)
        belt=high(y)+.018
        return (sgn*(w*math.sin(math.pi*.5*u)+off),y,belt+(top-belt)*(math.cos(math.pi*.5*u)**.69))
    for sign in (-1,1):
        for y0,y1,face in [(-1.74,-1.55,paint),(-1.55,-.78,"Cabin glazing"),(-.78,.10,paint),(.10,1.08,"Cabin glazing"),(1.08,1.11,paint)]:
            for u0,u1,material in [(0,.54,face),(.54,.585,paint),(.585,.995,"Cabin glazing")]:
                glass.grid([[cp(y,u,sign) for u in gridnum(u0,u1,13)] for y in gridnum(y0,y1,22)],material)
        for u in (.57,.988):
            tube(trim,[cp(y,u,sign,.003) for y in gridnum(-1.65,1.066,49)],.012,silver)
        for ya,yb,widthP in [(-1.48,-.82,.022),(-.31,-.34,.018),(.99,.20,.020)]:
            tube(trim,[cp(ya+(yb-ya)*t,.99-.42*t,sign,.006) for t in gridnum(0,1,18)],widthP,black)
        for y in (-1.36,1.02):
            tube(trim,[cp(y+.04*u,u,sign,.003) for u in gridnum(0,.57,18)],.012,black)
        # Deep bolstered two-piece seat, headrest and stitching.
        sx=sign*.38
        box(cabin,(sx,-.24,.47),(.46,.52,.14),"Seat hide",.065)
        box(cabin,(sx,-.50,.702),(.423,.11,.49),"Seat hide",.052)
        box(cabin,(sx,-.51,.985),(.24,.105,.198),"Seat hide",.05)
        for d in (-1,1):
            tube(cabin,[(sx+d*.19,y,.539) for y in gridnum(-.48,-.035,9)],.013,"Ceramic amber")
    # Rotating wheels with swept alloy split-spokes, disc perforation pattern, tire tread and wheel nuts.
    for label,sign,y0 in [('FL',-1,1.29),('FR',1,1.29),('RL',-1,-1.38),('RR',1,-1.38)]:
        center=(sign*.823,y0,.342); x,y,z=center
        wheel=Part("Wheel_"+label,center)
        revolve(wheel,center,[(-.12,.229),(-.127,.279),(-.111,.323),(-.086,.341),(-.052,.342),(.052,.342),(.086,.341),(.111,.323),(.127,.279),(.12,.229),(-.12,.229)],"Elastomer",112)
        revolve(wheel,center,[(sign*.106,.217),(sign*.127,.229),(sign*.128,.251),(sign*.116,.257),(sign*.106,.246),(sign*.106,.217)],"Polished alloy",112)
        revolve(wheel,center,[(sign*.06,.034),(sign*.073,.034),(sign*.073,.20),(sign*.06,.20),(sign*.06,.034)],"Brake steel",96)
        for i in range(9):
            a=i*TAU/9
            for split in (-1,1):
                def spoke(r,angle,depth):return (x+sign*depth,y+r*math.cos(angle),z+r*math.sin(angle))
                pts=[spoke(.055,a-.08,.118),spoke(.056,a+.08,.118),spoke(.23,a+.11+split*.09+.031,.122),spoke(.23,a+.11+split*.09-.031,.122)]
                wheel.grid([[(px-sign*.020,py,pz) for px,py,pz in pts],pts],silver,False,True,True)
        revolve(wheel,center,[(sign*.122,.002),(sign*.122,.064),(sign*.103,.067),(sign*.103,.002)],black,64)
        for i in range(5):
            a=i*TAU/5; c=(x,y+.043*math.cos(a),z+.043*math.sin(a))
            revolve(wheel,c,[(sign*.123,.007),(sign*.132,.007),(sign*.132,.001)],"Polished alloy",6)
        for i in range(76):
            a=i*TAU/76
            for side in (-1,1):
                path=[(x+side*d,y+r*math.cos(a+b),z+r*math.sin(a+b)) for d,r,b in [(.023,.342,0),(.072,.342,.053),(.099,.331,.065)]]
                tube(wheel,path,.0022,"Tread land",5)
        for i in range(36):
            for r,offset in [(.161,0),(.18,.066)]:
                a=i*TAU/36+offset
                revolve(wheel,(x,y+r*math.cos(a),z+r*math.sin(a)),[(sign*.074,.0049),(sign*.0741,.0001)],"Milled graphite",9)
        box(base,(x+sign*.042,y+.167,z+.045),(.074,.063,.166),"Ceramic amber",.024)
        tube(base,[(sign*.29,y-.18,.209),(x,y,z),(sign*.29,y+.18,.209)],.025,silver)
    box(cabin,(0,.56,.716),(1.47,.21,.134),black,.06)
    tube(cabin,[(-.39+.137*math.cos(a),.37,.772+.137*math.sin(a)) for a in gridnum(0,TAU,61)],.017,"Elastomer")
    # Rear deck spoiler and downturned bumper lip.
    trim.grid([[(x,y,.817+.047*(x/.82)**2) for x in gridnum(-.82,.82,41)] for y in (-2.068,-2.01,-1.97)],black)
    for s in (-1,1):
        box(trim,(s*.53,-2.024,.758),(.032,.08,.119),black,.012)
        tube(trim,[(s*.61,-2.17,.284),(s*.61,-2.266,.277)],.039,silver,32)
