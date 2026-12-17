"""Make a silent, motion-compensated web copy of the owner's winter walk."""
from pathlib import Path
import subprocess
import sys
from hashlib import sha256

root = Path(__file__).resolve().parents[4]

def local(name):
    path = root / name
    if path != path.resolve() or not path.is_relative_to(root):
        raise ValueError(name)
    return path

source = local('assets/video/VID20260104153229.mp4')
if sha256(source.read_bytes()).hexdigest() != 'c7d5dc6bb36f5cf4f6e2eabee8364ce575b7932ef026be6c122b214dc9228a2f':
    raise ValueError('Timing is specific to the original camera pan')

# Integrating each 0.8 s linear speed transition keeps timestamps continuous.
def ramp(start):
    t = f'(T-{start})'
    return f'if(lt({t},0),0,if(lt({t},0.8),{t}*{t}/1.6,{t}-0.4))'

time = '1.52*T+0.36*'+ramp(2.6)+'-0.44*'+ramp(9.0)+'-0.26*'+ramp(12.0)+'+0.42*'+ramp(15.1)
filters = "scale=1280:720:flags=lanczos:out_range=tv,format=yuv420p,setpts='("+time+")/TB',minterpolate=fps=24:mi_mode=mci:mb_size=16:search_param=24"
ff = sys.argv[1] if len(sys.argv)>1 else 'ffmpeg'
base = [ff, '-nostdin', '-loglevel', 'error', '-y']
clean = ['-map', '0:v:0', '-map_metadata', '-1', '-map_chapters', '-1', '-an', '-sn', '-dn']
local('build/landing-v2/web').mkdir(parents=True,exist_ok=True)
subprocess.run(base+['-ss','5.12','-i',source]+clean+['-frames:v','1','-q:v','2',local('build/landing-v2/web/winter.jpg')],check=True)
out = local('design/exports/Oma-Kodi-Winter.mp4')
subprocess.run(base+['-i',source]+clean+['-vf',filters,'-c:v','libx264','-preset','medium','-crf','21',
               '-r','24','-pix_fmt','yuv420p','-movflags','+faststart',out],check=True)
print(out.name,out.stat().st_size,sha256(out.read_bytes()).hexdigest())
subprocess.run(base+['-i',out]+clean+['-c:v','libx264','-preset','medium','-crf','25','-maxrate','2100k',
               '-bufsize','3600k','-movflags','+faststart',local('build/landing-v2/winter.mp4')],check=True)
