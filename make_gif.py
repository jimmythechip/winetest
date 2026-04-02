"""
Stitch rendered frames into a GIF.
Usage: python3 make_gif.py
"""
import glob
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRAMES_DIR = os.path.join(BASE_DIR, 'frames')
OUTPUT_GIF = os.path.join(BASE_DIR, 'wine_overflow.gif')
FPS = 15

try:
    from PIL import Image
except ImportError:
    print("Installing Pillow...")
    os.system(f"{sys.executable} -m pip install Pillow")
    from PIL import Image

# Gather frames in order
frame_files = sorted(glob.glob(os.path.join(FRAMES_DIR, 'frame_*.png')))
if not frame_files:
    print(f"No frames found in {FRAMES_DIR}")
    sys.exit(1)

print(f"Found {len(frame_files)} frames")
print(f"Creating GIF at {FPS}fps...")

frames = [Image.open(f).convert('RGB') for f in frame_files]

# Save as GIF (loop forever)
frame_duration_ms = int(1000 / FPS)
frames[0].save(
    OUTPUT_GIF,
    save_all=True,
    append_images=frames[1:],
    duration=frame_duration_ms,
    loop=0,  # infinite loop
    optimize=True
)

file_size = os.path.getsize(OUTPUT_GIF)
print(f"GIF saved: {OUTPUT_GIF}")
print(f"Size: {file_size / 1024:.1f} KB")
print(f"Frames: {len(frames)}, Duration: {len(frames)/FPS:.1f}s")
