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
import glob
import http.client
import io
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

import osmium
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import Point, Polygon

# the area (W, S, E, N): by default the kit's trial box in Beşiktaş (build_offline_city.py KIT_TRIAL); MLY_AREA=taksim
# (U54.7: Taksim, the upper İstiklal, Talimhane and Cihangir's top) into Import/mapillary/taksim
AREAS = {"besiktas": (28.998, 41.040, 29.012, 41.048), "taksim": (28.976, 41.031, 28.990, 41.040),
         "tarihi": (28.958, 41.000, 28.986, 41.023),  # U55.1: the historic peninsula's core (build_offline_city.py U55_BOXES)
         "laleli": (28.940, 41.000, 28.958, 41.020),  # U55.2: Laleli, Aksaray and Kumkapı's west (Kumkapı itself is in U55.1's box)
         "kadikoy": (29.016, 40.976, 29.037, 40.998),  # U55.3: Kadıköy's market and Moda (U55_BOXES 3)
         "galata": (28.964, 41.019, 28.988, 41.032),  # U55.4: Galata and Karaköy (U55_BOXES 4)
         "balat": (28.940, 41.012, 28.959, 41.036),  # U55.5: Fatih Camii, Çarşamba, Balat and Fener (U55_BOXES 5)
         "samatya": (28.9235, 40.9948, 28.9425, 41.0092),  # U55.6: Samatya (U55_BOXES 6)
         "zeytinburnu": (28.8965, 40.9828, 28.9155, 40.9972),  # U55.6: Zeytinburnu (U55_BOXES 7)
         "yesilkoy": (28.8155, 40.9548, 28.8345, 40.9692),  # U55.7: Yeşilköy (U55_BOXES 8)
         "bakirkoy": (28.8635, 40.9728, 28.8825, 40.9872),  # U55.7: Bakırköy (U55_BOXES 9)
         "caddebostan": (29.0534, 40.9598, 29.0724, 40.9742),  # U55.8: Caddebostan (U55_BOXES 10)
         "uskudar": (29.0056, 41.0193, 29.0246, 41.0337),  # U55.9: Üsküdar (U55_BOXES 11)
         "beylerbeyi": (29.0370, 41.0346, 29.0633, 41.0581),  # U55.9: Beylerbeyi and Çengelköy (U55_BOXES 12)
         "eyup": (28.9232, 41.0406, 28.9422, 41.0550),  # U55.10: Eyüp Sultan (U55_BOXES 13)
         "haskoy": (28.9444, 41.0359, 28.9634, 41.0503),  # U55.10: Hasköy (U55_BOXES 14)
         "kasimpasa": (28.9556, 41.0278, 28.9746, 41.0422),  # U55.10: Kasımpaşa (U55_BOXES 15)
         "rumelihisari": (29.0470, 41.0810, 29.0660, 41.1223),  # U55.11: Rumelihisarı, Emirgan and İstinye (U55_BOXES 16)
         "fenerbahce": (29.0300, 40.9600, 29.0534, 40.9800),  # U55.12: Fenerbahçe, Kalamış and Feneryolu (U55_BOXES 17)
         "suadiye": (29.0724, 40.9505, 29.0990, 40.9700),  # U55.12: Suadiye and Bostancı (U55_BOXES 18)
         "maslak": (29.0080, 41.0880, 29.0320, 41.1180),  # U55.13: Maslak and Büyükdere Caddesi north of Levent (U55_BOXES 19)
         "sariyer": (29.0400, 41.1500, 29.0800, 41.1840),  # U55.14: Sarıyer's market, its shore and Rumeli Kavağı's south (U55_BOXES 20)
         "heybeliada": (29.0800, 40.8680, 29.1050, 40.8860),  # U55.14: Heybeliada (U55_BOXES 21)
         "buyukada": (29.1000, 40.8520, 29.1380, 40.8800),  # U55.14: Büyükada's north half to the grid's 40.85 (U55_BOXES 22)
         "kumkapi": (28.955, 41.000, 28.974, 41.011)}  # U55.2: Kumkapı again, in 8 x 8 tiles (MLY_TILES=8): 5,909 daylight
# photos, yet only 75 buildings with a photo not read before; the rest are not seen from a street. MLY_SKIP_FIXED=1: the
# buildings an earlier area already corrected, or whose photo it already read, are left out
AREA_NAME = os.environ.get("MLY_AREA", "besiktas")
BOX = AREAS[AREA_NAME]
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "mapillary", *(() if AREA_NAME == "besiktas" else (AREA_NAME,)))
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
    if os.environ.get("MLY_SKIP_FIXED"):
        fixed = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "kit_fixes.json")))
        h.b = [b for b in h.b if str(b["id"]) not in fixed]
    print("buildings in the box:", len(h.b))
    # in tiles (the API fails on a busy area's whole box: Taksim)
    fields = "id,captured_at,compass_angle,computed_compass_angle,computed_geometry,is_pano,exif_orientation,thumb_1024_url,thumb_2048_url"
    nt = int(os.environ.get("MLY_TILES", "1"))
    seen = {}
    for i in range(nt):
        for j in range(nt):
            w, e = BOX[0] + (BOX[2] - BOX[0]) * i / nt, BOX[0] + (BOX[2] - BOX[0]) * (i + 1) / nt
            so, no = BOX[1] + (BOX[3] - BOX[1]) * j / nt, BOX[1] + (BOX[3] - BOX[1]) * (j + 1) / nt
            for attempt in range(3):
                try:
                    for im in api({"fields": fields, "bbox": f"{w},{so},{e},{no}", "limit": 2000})["data"]:
                        seen[im["id"]] = im
                    break
                except urllib.error.HTTPError as err:
                    print("tile", i, j, "attempt", attempt, err)
    imgs = list(seen.values())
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
    if os.environ.get("MLY_SKIP_FIXED"):  # and a building's photo another area's readers already had (read then, nothing in it)
        had = {(r["osm"], r["photo"]) for f in glob.glob(os.path.join(os.path.dirname(OUT), "*", "index.json")) if os.path.dirname(f) != OUT
               for r in json.load(open(f))}
        picks = [p for p in picks if (p[0]["id"], p[1]["id"]) not in had]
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
            data = None
            for k_ in range(5):  # (U55.3: a few tries: one time-out after 1,665 photos had ended the run)
                try:
                    data = urllib.request.urlopen(url, timeout=90).read()
                    break
                except (OSError, http.client.HTTPException) as e:  # (U55.8: a body cut short, IncompleteRead, too)
                    print("retry", im["id"], e)
            if data is None:
                continue
            open(path, "wb").write(data)
        try:
            ph = Image.open(path).convert("RGB")
        except OSError:  # (U55.3: a photo cut short by a dropped connection: left out, fetched again next run)
            os.remove(path)
            continue
        rot = {3: 180, 6: 270, 8: 90}.get(im.get("exif_orientation"))  # taken upside down or sideways (U55: the
        if rot:  # bazaar's photos came out upside down and sideways with only 3 handled)
            ph = ph.rotate(rot, expand=True)
        if max(ph.convert("L").getextrema()) - min(ph.convert("L").getextrema()) < 24:  # a blank (grey or black) thumbnail
            continue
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
