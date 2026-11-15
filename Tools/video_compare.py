# U83.2: the yürütücü's walk from Taksim to Tünel (a phone video, no GPS) beside the game, point by point.
# The places come from the landmarks the video passes (its time -> metres along the avenue, OSM's way 485070951 from
#   Taksim, data/istiklal_avenue.json): the French consulate (62 m) at 2:40, McDonald's (190 m) 4:36, Saray Muhallebicisi (387 m) 6:40, Ors (590 m) 8:52, Mavi (604 m) 9:05, the gate of Galatasaray Lisesi (654 m) 9:30,
#   St. Antoine's courtyard (827 m) 11:45 (inside the church to 15:15), the Swedish consulate (1,241 m) 20:10, Tünel
#   (1,258 m) 20:35, in the 1280 x 720 cut
#   (Import/istiklal/video/walk_720.mp4, 24 min 14 s; an earlier 854 x 480 cut ran 20-35 s earlier): walking 1.13-1.45 m/s. data/istiklal_video.json holds the points
#   (city_shots.py shoots them as vid_<seconds>); this script cuts the video's frames there and puts each beside the
#   game's shot: Saved/Shots/compare_video_<shots>.jpg. The frames stay in Import/istiklal/video/ (git-ignored).
# Run: python Tools/video_compare.py <shots> [video]     (Pillow; ffmpeg on the path)
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shots = sys.argv[1]
video = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "Import", "istiklal", "video", "walk_720.mp4")
FR = os.path.join(HERE, "Import", "istiklal", "video", "cmp_" + shots)
os.makedirs(FR, exist_ok=True)
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 18)
rows = []
for v in json.load(open(os.path.join(HERE, "data", "istiklal_video.json"))):
    f = os.path.join(FR, v["name"] + ".jpg")
    if not os.path.exists(f):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(v["t720"]), "-i", video, "-frames:v", "1", f], check=True)
    g = os.path.join(HERE, "Saved", "Shots", shots, v["name"] + ".png")
    if not os.path.exists(g):
        continue
    r = Image.new("RGB", (1600, 450))
    for i, (p, lab) in enumerate(((f, "video %d:%02d" % (v["t720"] // 60, v["t720"] % 60)), (g, "oyun · Taksim'den %d m" % v["s"]))):
        im = Image.open(p).convert("RGB").resize((800, 450))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 800, 30), fill=(0, 0, 0))
        d.text((8, 5), lab, fill=(255, 255, 255), font=font)
        r.paste(im, (800 * i, 0))
    rows.append(r)
s = Image.new("RGB", (1600, 450 * max(1, len(rows))))
for i, r in enumerate(rows):
    s.paste(r, (0, 450 * i))
out = os.path.join(HERE, "Saved", "Shots", "compare_video_%s.jpg" % shots)
s.save(out, quality=85)
print(out, len(rows), "points")
