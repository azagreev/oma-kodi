"""Make SDR web copies and posters. Only the fire clip keeps its original audio."""
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import sys


root = Path(__file__).absolute().parents[4]


def local(name):
    path = root / name
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError(name)
    if path.is_file() and path.stat().st_nlink > 1:
        raise ValueError(name)
    return path


clips = {
    'cat': ('VID_20260106_113851.mp4', '3.08', '5b36b68bdb4deaca2f788c65276c2ab43e7e40b2e322cae3044bcf8620291259'),
    'birds': ('VID_20260103_111915.mp4', '2.50', 'e6ffb91898586d47d374325f403d3740ab433ed42ce76a7bc23931c0aadb9452'),
    'fire': ('VID_20251029_164943.mp4', '10.30', 'ab1d8e9056d34241e92f7273a6a08049790b86a2fc06034c9a1c2faf268aff4e'),
    'crafts': ('VID_20251029_135235.mp4', '3.50', 'a3b2c6b3843d8cc863327eead21bfeacb6511e244b74b387cf0f77e3f684193c'),
    'autumn-cat': ('VID_20251027_113538.mp4', '2.40', '199ee8c170e13d7043046d8d962d9e33fa0fbeb5dd687d18feb9bf92d0a6aa09'),
}
work = local('build/landing-v2')
local('build/landing-v2/web').mkdir(parents=True, exist_ok=True)
env = dict(os.environ, TEMP=str(work), TMP=str(work), TMPDIR=str(work))
ff = sys.argv[1] if len(sys.argv) > 1 else 'ffmpeg'
base = [ff, '-nostdin', '-loglevel', 'error', '-y']
clean = ['-map', '0:v:0', '-map_metadata', '-1', '-map_metadata:s', '-1',
         '-map_chapters', '-1', '-sn', '-dn']

# Convert HLG to floating-point linear light before mapping highlights.
filters = (
    'zscale=w=720:h={height}:filter=lanczos:t=linear:npl={npl},format=gbrpf32le,'
    'zscale=p=bt709,tonemap=reinhard:peak=10:param={contrast}:desat={desat},'
    'zscale=t=bt709:m=bt709:r=limited:dither=error_diffusion,format=yuv420p'
)
for name in (sys.argv[2:] or clips):
    filename, time, expected = clips[name]
    source = local('assets/video/' + filename)
    if sha256(source.read_bytes()).hexdigest() != expected:
        raise ValueError('The HLG conversion and poster timing are specific to ' + filename)
    video = local(work / (name + '.mp4'))
    poster = local(work / 'web' / (name + '.jpg'))
    # Keep the firebox below the reflective strip, including during the zoom.
    fire = name == 'fire'
    crop, height = '', 1280
    bounds = []
    if fire:
        crop, height = 'crop=1080:1080:0:444,', 720
    elif name == 'crafts':
        # Only the hands and the back of the child's hat, without the queue.
        bounds = ['-ss', '37.6', '-t', '7.8']
        crop, height = 'crop=960:640:60:860,', 480
    npl, contrast, desat = (160, .68, 2.6) if name in ('fire', 'crafts') else (100, .47, .46)
    timing = 'fps=30:eof_action=pass,'
    if name == 'autumn-cat':
        # A profile is visible even before the child stands. Follow the cat
        # below the child's chin, then retime the first 192 source frames.
        timing = 'trim=end_frame=192,crop=840:630:170:690+86*t,setpts=N/(30*TB),fps=30:eof_action=pass,'
        height = 540
    vf = timing + crop + filters.format(
        height=height, npl=npl, contrast=contrast, desat=desat)
    audio = ['-map', '0:a:0', '-c:a', 'copy'] if fire else ['-an']
    subprocess.run(base + bounds + ['-i', source] + clean + audio + [
        '-vf', vf, '-c:v', 'libx264', '-preset', 'slow', '-crf', '24',
        '-maxrate', '1500k', '-bufsize', '2400k',
        '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709',
        '-colorspace', 'bt709', '-movflags', '+faststart', video,
    ], env=env, check=True)

    # JPEG uses full-range YCbCr with the BT.601 matrix.
    subprocess.run(base + ['-ss', time, '-i', video] + clean + ['-an',
        '-vf', 'scale=in_color_matrix=bt709:out_color_matrix=bt601:out_range=full,format=yuvj420p',
        '-frames:v', '1', '-q:v', '3', poster,
    ], env=env, check=True)
    for output in (video, poster):
        print(output.name, output.stat().st_size, sha256(output.read_bytes()).hexdigest())
    if name == 'autumn-cat':
        local('design/exports/Oma-Kodi-Cat.mp4').write_bytes(video.read_bytes())
