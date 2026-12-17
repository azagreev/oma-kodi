"""Oma Kodi miniature. Run from repository root with Python 3."""
from math import sin,cos,pi,dist
import json,struct,random,sys
from pathlib import Path

ROOT = Path(__file__).resolve(strict=True).parents[3]
cream='fff1d3'
red='ac3629'
wood='bd6940'
dark='542f29'
silver='75828b'
snow='eff8ff'

def face(c,*points):
    a,b,d=points[:3]
    u=[x-y for x,y in zip(b,a)]
    v=[x-y for x,y in zip(d,a)]
    n=[u[i-2]*v[i-1]-v[i-2]*u[i-1] for i in range(3)]
    length=dist(n,[0]*3)
    color=bytes([round((i/255)**2.2*255) for i in bytes.fromhex(c)]+[255])
    base=len(vertices)//28
    for p in points:
        vertices.extend(struct.pack('<6f',*p,*(x/length for x in n))+color)
    for i in range(2,len(points)):
        indices.extend(struct.pack('<3H',base,base+i-1,base+i))

def box(c,x,y,z,w,h,d,slope=0,tilt=0):
    pts=[]
    for i in range(8):
        a,b,e=[size*(.5 if i & (1<<j) else -.5) for j,size in enumerate((w,h,d))]
        pts.append((x+a,y+b+e*slope+a*tilt,z+e))
    for ids in ((0,2,3,1),(4,5,7,6),(0,4,6,2),(1,3,7,5),(2,6,7,3),(0,1,5,4)):
        face(c,*(pts[i] for i in ids))

def log(x,y,r):
    ring=[(x+r*cos(a*pi/4),y+r*sin(a*pi/4),3.49) for a in range(8)]
    face(random.choice(['d6bb94','fbdfb2','fff1cd']),*ring)
    for a,b in zip(ring,ring[1:]+ring[:1]):
        face('906248',a,(*a[:2],3.16),(*b[:2],3.16),b)
    face('ad7755',*((x+.38*(a-x),y+.38*(b-y),3.492) for a,b,_ in ring))

def model(winter):
    random.seed(9)
    box('72615b',0,.33,-1,9.85,.66,4.9)
    box('72615b',3.3,.33,2.5,3.25,.66,1.9)
    box(red,0,2.04,-1,10,2.76,5)
    box(red,3.25,2.04,2.48,3.5,2.76,2.04)
    reds=['bf4131','a72e26','b53729','ca4936']
    for i in range(50):
        x=i*.2-4.9
        box(random.choice(reds),x,2.04,-3.51,.188,2.76,.05)
        if x>1.5:box(random.choice(reds),x,2.04,3.51,.188,2.76,.05)
    for s in (-1,1):
        for i in range(35 if s==1 else 25):
            z=i*.2-3.4
            box(random.choice(reds),5*s,2.04,z,.09,2.76,.183)
        for z in (-3.5,3.5 if s==1 else 1.5):
            box(cream,5*s,2.04,z,.18,2.78,.18)
        g=[(5*s,3.4,-3.5),(5*s,5.5,0),(5*s,3.4,3.5)]
        face(red,*(g if s==1 else g[::-1]))
        for i in range(-16,17):
            h=2.1-.12*abs(i)
            box(random.choice(reds),5*s,3.4+h/2,.2*i,.07,h,.18)
        box(dark,0,4.34,1.96*s,10.84,.21,3.92,-.6*s)
        box(silver,0,4.47,1.96*s,10.88,.105,3.92,-.6*s)
        for i in range(-8,9):
            box('98a6ad',.62*i,4.54,1.96*s,.042,.07,3.91,-.6*s)
        for x in (-5.35,5.35):
            box(cream,x,4.24,1.96*s,.16,.17,3.92,-.6*s)
        box('403939',0,3.25,3.93*s,10.91,.145,.12)
        if winter:
            box(snow,0,4.64,1.96*s,10.94,.235,3.92,-.6*s)
            for i in range(38):
                h=random.uniform(.04,.16)
                box('d6edff',random.uniform(-5.3,5.3),3.33-h/2,3.925*s,.06,h,.055)
    box(snow if winter else 'abb5b7',0,5.71 if winter else 5.65,0,10.96,.14,.22)
    box('625752',-2,5.63,-.52,.34,1.15,.36)
    box('392e30',-2,6.17,-.52,.48,.12,.48)
    if winter:box(snow,-2,6.28,-.52,.5,.13,.5)
    # Recessed timber porch
    box('d19763',-1.75,2.04,1.54,6.5,2.76,.1)
    box('cf9159',1.46,2.04,2.55,.12,2.76,2)
    for i in range(12):
        box('ebb780',-1.75,.8+i*.23,1.596,6.5,.215,.03)
        box('e2a56f',1.39,.8+i*.23,2.55,.04,.215,2)
    box(dark,-1.75,.615,2.51,6.53,.14,2.08)
    for i in range(32):
        box(random.choice([wood,'cf8250']),-4.9+i*.203,.7,2.53,.196,.075,2.06)
    for i in range(3):
        for j in range(18):
            log(-4.88+j*.206+.07*(i%2),.111+i*.181,random.uniform(.091,.11))
    for x,z in [(-5,3.5),(-3.1,3.5),(-1.22,3.5),(-5,2.48),(1.5,3.5)]:
        box(cream,x,1.98,z,.14,2.82,.14)
    for i in range(5):
        box(reds[i%4],-3.11,.86+i*.17,3.487,3.77,.144,.087)
        box(reds[i%4],-5,.86+i*.17,2.5,.087,.144,2)
    box(cream,-3.11,1.66,3.49,3.87,.11,.17)
    box(cream,-5,1.66,2.5,.17,.11,2.16)
    box(cream,-1.75,3.24,3.49,6.6,.18,.18)
    for x,z,sign in [(-3.2,1.63,1),(-2.8,-3.55,-1),(2.8,-3.55,-1)]:
        box(cream,x,2,z,1.64,1.69,.13)
        box('ffb647' if winter else '334852',x,2,z+.076*sign,1.39,1.45,.05)
        box(cream,x,2,z+.12*sign,.085,1.53,.07)
        box(cream,x,2.31,z+.12*sign,1.42,.075,.07)
        box(cream,x,1.16,z+.082*sign,1.85,.12,.24)
    box(dark,0,1.8,1.64,1.28,2.17,.1)
    for i in range(8):box('955333',-.51+i*.146,1.8,1.71,.14,2.03,.06)
    box('ffc34a',-.44,1.7,1.78,.12,.09,.13)
    for x,z in [(-1.35,1.8),(4.42,3.71)]:
        box(dark,x,2.54,z,.23,.47,.23)
        box('ffcf65',x,2.54,z,.25,.29,.25)
        box(dark,x,2.8,z,.36,.09,.36)
    for i in range(4):
        h=.18*(4-i)
        box(wood,0,h/2,3.73+i*.34,2.45,h,.34)
        box('e19458',0,h-.03,3.76+i*.34,2.49,.065,.37)
    for s in (-1,1):
        box(cream,s*1.16,1.47,4.76,.13,2.94,.13)
        box(cream,s*1.16,1.34,4.14,.12,.14,1.35,-.52)
        box(cream,s*1.16,1.1,4.14,.09,.88,.09)
        box(cream,s*1.16,2.68,4.51,.1,.11,.53,1)
    box(cream,0,2.98,4.42,2.97,.16,1.52,-.32)
    for i in range(12):
        box(snow if winter else '9ba6a9',-1.43+i*.26,3.1,4.42,.26 if winter else .249,.14,1.55,-.32)

def save(path):
    pos=list(struct.iter_unpack('<3f16x',vertices))
    data=vertices+indices
    obj=dict(asset=dict(version='2.0'),scene=0,scenes=[dict(nodes=[0])],nodes=[dict(mesh=0,name="Oma Kodi")],
        meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,NORMAL=1,COLOR_0=2),indices=3,material=0)])],
        materials=[dict(pbrMetallicRoughness=dict(metallicFactor=0,roughnessFactor=.87))],
        buffers=[dict(byteLength=len(data))],bufferViews=[dict(buffer=0,byteStride=28,byteLength=len(vertices),target=34962),dict(buffer=0,byteOffset=len(vertices),byteLength=len(indices),target=34963)],
        accessors=[dict(bufferView=0,componentType=5126,count=len(pos),type='VEC3',min=list(map(min,zip(*pos))),max=list(map(max,zip(*pos)))),
        dict(bufferView=0,componentType=5126,count=len(pos),type='VEC3',byteOffset=12),
        dict(bufferView=0,componentType=5121,count=len(pos),type='VEC4',normalized=True,byteOffset=24),
        dict(bufferView=1,componentType=5123,count=len(indices)//2,type='SCALAR')])
    meta=json.dumps(obj).encode()
    meta+=b' '*(-len(meta)%4)
    data+=bytes(-len(data)%4)
    path.write_bytes(struct.pack('<4sIII4s',b'glTF',2,28+len(meta)+len(data),len(meta),b'JSON')+meta+struct.pack('<I4s',len(data),b'BIN\0')+data)
    print(path,len(indices)//6,obj['accessors'][0])

if __name__ == "__main__":
    if Path.cwd().resolve(strict=True) != ROOT:
        raise SystemExit("Run generate.py from the repository root")
    sys.path.insert(0, str(ROOT / "scripts"))
    from output_paths import checked_file

    out = ROOT / "design/island/house"
    targets = [checked_file(out / name) for name in ("house.glb", "winter.glb")]
    for winter, target in zip((False, True), targets, strict=True):
        vertices,indices=bytearray(),bytearray()
        model(winter)
        save(checked_file(target))

