# U54.6: street photos of the façade kit's trial box from Mapillary (CC BY-SA 4.0; the token in ~/.config/electro/keys.env,
# MAPILLARY_TOKEN), one or two per building, for reading each building's storeys and façade type by eye into
# data/kit_fixes.json (the city builder's corrections, KIT_FIXES). For every OSM building in the box with a photo
# within 30 m looking at it (a flat photo whose view, about 70 degrees wide, holds the building's centre; a panorama's
# slice towards it, 90 degrees wide), the best one: the nearest, most square-on, newest. The photos (1,024 px; the
# panoramas' 2,048 px) and contact sheets of twelve, each labelled with the building's OSM id and a marker at its
# bearing, go to Import/mapillary/ (git-ignored).
# Run inside electro-v2:
#   set -a; . ~/.config/electro/keys.env; set +a
#   uv run --with osmium --with shapely --with pillow python ../electro-unreal/Tools/mapillary_refs.py data/istanbul/raw/Istanbul.osm.pbf
import io
import json
import math
import os
import sys
import urllib.parse
import urllib.request

import osmium
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import Point, Polygon

BOX = (28.998, 41.040, 29.012, 41.048)  # the kit's trial box (build_offline_city.py KIT_BOX): W, S, E, N
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "mapillary")
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(41.044))
TOKEN = os.environ["MAPILLARY_TOKEN"]


def m_xy(lon, lat):
    return (lon - BOX[0]) * KX, (lat - BOX[1]) * KY


class Buildings(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.b = []

    def way(self, w):
        if "building" not in w.tags or not w.is_closed() or len(w.nodes) < 4:
            return
        try:
            pts = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        if BOX[0] < cx < BOX[2] and BOX[1] < cy < BOX[3]:
            poly = Polygon([m_xy(*p) for p in pts])
            if poly.is_valid and poly.area > 40:
                self.b.append({"id": w.id, "lon": cx, "lat": cy, "poly": poly, "levels": w.tags.get("building:levels"), "type": w.tags.get("building")})


def api(params):
    q = urllib.parse.urlencode({"access_token": TOKEN, **params})
    return json.load(urllib.request.urlopen("https://graph.mapillary.com/images?" + q, timeout=90))


def main():
    h = Buildings()
    h.apply_file(sys.argv[1], locations=True)
    print("buildings in the box:", len(h.b))
    imgs = api({"fields": "id,captured_at,compass_angle,computed_compass_angle,computed_geometry,is_pano,exif_orientation,thumb_1024_url,thumb_2048_url",
                "bbox": ",".join(map(str, BOX)), "limit": 2000})["data"]
    for im in imgs:
        g = im.get("computed_geometry") or {}
        im["xy"] = m_xy(*g["coordinates"]) if g.get("coordinates") else None
        im["yaw"] = im.get("computed_compass_angle", im.get("compass_angle"))
        hour = (im.get("captured_at", 0) / 3.6e6 + 3) % 24  # local time (UTC+3)
        im["day"] = 8 <= hour <= 18
    imgs = [im for im in imgs if im["xy"] and im["yaw"] is not None and im["day"]]  # daylight only: the night ones show no storeys
    print("photos:", len(imgs))
    picks = []
    for b in h.b:
        c = b["poly"].representative_point()
        best = None
        for im in imgs:
            dx, dy = c.x - im["xy"][0], c.y - im["xy"][1]
            d = math.hypot(dx, dy)
            near = b["poly"].exterior.distance(Point(im["xy"]))
            if d > 60 or near > 30 or b["poly"].contains(Point(im["xy"])):
                continue
            bearing = math.degrees(math.atan2(dx, dy)) % 360  # from north, clockwise
            off = (bearing - im["yaw"] + 540) % 360 - 180
            if not im.get("is_pano") and abs(off) > 30:
                continue
            # square-on panoramas first (their slice faces the building); flat photos only when the building is well
            # inside the view; nearer and newer better
            score = near + (abs(off) / 2 + 15 if not im.get("is_pano") else 0) - (im.get("captured_at", 0) / 3.15e10 - 50) * .5
            if best is None or score < best[0]:
                best = (score, im, bearing, off)
        if best:
            picks.append((b, best[1], best[2], best[3]))
    print("buildings with a photo:", len(picks))
    os.makedirs(os.path.join(OUT, "photos"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "sheets"), exist_ok=True)
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 26)
    cells, index = [], []
    for b, im, bearing, off in picks:
        path = os.path.join(OUT, "photos", f"{im['id']}.jpg")
        if not os.path.exists(path):
            url = im.get("thumb_2048_url") or im.get("thumb_1024_url")
            if not url:
                continue
            open(path, "wb").write(urllib.request.urlopen(url, timeout=90).read())
        ph = Image.open(path).convert("RGB")
        if im.get("exif_orientation") == 3:  # taken upside down
            ph = ph.rotate(180)
        if im.get("is_pano"):  # the slice towards the building: 90 degrees, the upper two thirds (wrapping round)
            W, H = ph.size
            twice = Image.new("RGB", (2 * W, H))
            twice.paste(ph, (0, 0))
            twice.paste(ph, (W, 0))
            x0 = int(((off / 360.0) + .5) * W - W / 8) % W
            ph = twice.crop((x0, 0, x0 + W // 4, int(H * .66)))
            fx = .5
        else:
            fx = .5 + off / 70.0  # the building's centre across a view about 70 degrees wide
        ph.thumbnail((640, 480))
        cell = Image.new("RGB", (640, 520), (20, 20, 20))
        left = (640 - ph.width) // 2
        cell.paste(ph, (left, 40))
        dr = ImageDraw.Draw(cell)
        mx = left + fx * ph.width
        dr.polygon([(mx - 12, 40), (mx + 12, 40), (mx, 62)], fill=(255, 40, 40))
        dr.text((8, 6), f"#{len(index)}  osm {b['id']}  ({b['type']}, levels {b['levels'] or '-'})", fill=(255, 255, 255), font=font)
        cells.append(cell)
        index.append({"cell": len(index), "osm": b["id"], "photo": im["id"], "pano": bool(im.get("is_pano")), "captured_at": im.get("captured_at"),
                      "lon": b["lon"], "lat": b["lat"], "osm_levels": b["levels"], "type": b["type"]})
    for s in range(0, len(cells), 12):
        sheet = Image.new("RGB", (640 * 4, 520 * 3), (0, 0, 0))
        for k, c in enumerate(cells[s:s + 12]):
            sheet.paste(c, ((k % 4) * 640, (k // 4) * 520))
        sheet.save(os.path.join(OUT, "sheets", f"sheet_{s // 12:03d}.jpg"), quality=85)
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1)
    print("sheets:", (len(cells) + 11) // 12, "->", OUT)


main()
