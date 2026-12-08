# U53.1: the city's fixed views, before and after each change. The game is started once per view with the camera held
# there (-AutoShotCam), at 10.30 in the morning, without the HUD, and a 1600 x 900 shot taken after 45 s; the log's
# frame cost (the Perf lines of the shot's last 10 s: GPU, game and render ms) goes with it. Heights are over the ground
# of the city's terrain grid (../electro-web/istanbul/offline/dem.png) or over the sea.
#   Saved/Shots/<name>/<view>.png, perf.json and sheet.jpg (all views, labelled)
#   with --compare <a> <b>: Saved/Shots/compare_<a>_<b>.jpg, each view's a and b side by side
# Run: uv run --with pillow --with numpy python Tools/city_shots.py <name> [view ...]
#      uv run --with pillow --with numpy python Tools/city_shots.py --compare <a> <b>
import json
import math
import os
import re
import statistics
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UE = "/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
OUT = os.path.join(HERE, "Saved", "Shots")
# (U55.14: the game's own build's grid, 40.85-41.185 N, where it is; the web's stops at the old area and the islands and
# Sarıyer fell outside it)
DEM_DIR = os.path.join(HERE, "Import", "in", "web", "offline")  # Tools/fetch_city_inputs.py
if not os.path.exists(os.path.join(DEM_DIR, "dem.json")):
    DEM_DIR = os.path.join(HERE, "Saved", "runs", "web", "offline")
if not os.path.exists(os.path.join(DEM_DIR, "dem.json")):
    DEM_DIR = os.path.join(HERE, "..", "electro-web", "istanbul", "offline")
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))

# name: (lon, lat, metres over the ground (None: over the sea), pitch, yaw (0 east, 90 south), label)
VIEWS = {
    "sokak": (29.008031, 41.042724, 1.7, -2, -167, "Serencebey Yokuşu, Beşiktaş (sokak)"),
    "istiklal": (28.976435, 41.032554, 1.7, -2, -69, "İstiklal Caddesi (yaya, tramvay)"),
    "ist_galatasaray": (28.977329, 41.033551, 1.7, -4, -26, "İstiklal, Galatasaray durağına doğru: raylar, geçiş yeri, lambalar (U81)"),
    "ist_tunel": (28.974700, 41.028760, 1.7, -3, -56, "İstiklal, Tünel durağından Taksim'e doğru (U81)"),
    "ist_narmanli": (28.975090, 41.029099, 1.7, 10, -149.6, "Narmanlı Han, İstiklal'den (U81.4)"),
    "ist_cicek": (28.978138, 41.033799, 1.7, 10, -117.2, "Çiçek Pasajı, İstiklal'den (U81.4)"),
    "ist_antuan": (28.976348, 41.032502, 1.7, 10, 19.4, "Sent Antuan Kilisesi, İstiklal'deki kapısından (U81.4)"),
    "ist_gs_kapi": (28.977573, 41.033663, 1.7, 8, 55.3, "Galatasaray Lisesi'nin kapısı, İstiklal'den (U81.4)"),
    "cadde": (29.011422, 41.062175, 1.7, -2, 102, "Barbaros Bulvarı (cadde)"),
    "anit_gb": (28.9849079, 41.036839, 1.7, 9, -45, "Cumhuriyet Anıtı, güneybatıdan 24 m (U84)"),
    "ist_1016_tepe": (28.9757670, 41.030857, 35.0, -60, 105.9, "İstiklal, Taksim'den 1.016 m, 35 m'den aşağı (U83.4: sağdaki çim)"),
    "anit_kuzey": (28.9851179, 41.037249, 1.7, 9, 90, "Cumhuriyet Anıtı, kuzeyden 28 m (U84)"),
    "taksim_cami_kus": (28.9852, 41.0360, 70.0, -26, -130, "Taksim Camii, Cumhuriyet Anıtı'nın güneydoğusundan 70 m'den"),
    "taksim_cami_tepe": (28.9842, 41.0371, 160.0, -89, -90, "Taksim Camii, tepeden (kuzey yukarıda)"),
    "meydan": (28.98582, 41.03700, 6.0, -3, 180, "Taksim Meydanı"),
    "dolmabahce_cadde": (28.99947, 41.04042, 2.0, -3, -19, "Dolmabahçe Caddesi, sarayın kuzeyi: araç güzergâhı (U60.2)"),
    "dolmabahce_kus": (28.9985, 41.0398, 60.0, -35, -19, "Dolmabahçe Caddesi, 60 m'den güzergâh boyunca (U60.2)"),
    "osmanbey": (28.98735, 41.05150, 2.0, -3, -96, "Halaskargazi Caddesi, Osmanbey: metro istasyonu artık yolda bina değil (U60)"),
    "dolma": (28.99930, 41.04040, 2.5, -4, -10, "Dolmabahçe Caddesi, sarayın kuzeyi (U60)"),
    "dolma_top": (29.00060, 41.04075, 90.0, -89, -90, "Dolmabahçe Caddesi tepeden (U60)"),
    "kiyi": (29.00850, 41.04050, None, -3, 160, "Beşiktaş açığı, 3 m"),
    "bogaz": (29.02400, 41.04650, None, -3, 30, "Ortaköy açığı, 15 m"),
    "kus": (29.00000, 41.05200, 300.0, -25, 120, "Beşiktaş üstü, 300 m"),
    "kahvalti": (29.00254, 41.043828, 1.7, 3, -3, "Kahvaltıcılar Sokağı, Beşiktaş (tabelalar)"),
    "akaretler": (29.002691, 41.042455, 1.7, 3, -125, "Akaretler, Beşiktaş (tabelalar)"),
    "sultanahmet": (28.9752, 41.0058, 1.7, 8, 18, "Sultanahmet Meydanı, Sultanahmet Camii'ne doğru (U55.1)"),
    "divanyolu": (28.9730, 41.00834, 1.7, -2, 185, "Divanyolu, kuzey kaldırımı, batıya (U55.1)"),
    "eminonu": (28.9733, 41.0178, 1.7, 3, 146, "Eminönü, Yeni Cami'ye doğru (U55.1)"),
    "kumkapi": (28.972859, 41.006374, 1.7, 3, -167.6, "Kadırga, Kumkapı'nın kuzeyi (Mapillary 834711500728499'un yerinden; U55.2)"),
    "kumkapi2": (28.955107, 41.006276, 1.7, 3, -14.2, "Laleli–Kumkapı arası (Mapillary 2828006057455516'nın yerinden; U55.2)"),
    "kadikoy_carsi": (29.024398, 40.990121, 1.7, 2, -60.1, "Kadıköy çarşı, Mühürdar Caddesi'nin yaya kısmı, iskeleye doğru (U55.3)"),
    "bahariye": (29.0286497, 40.9881790, 1.7, 3, -168.4, "Bahariye Caddesi (Mapillary 3054733838185445'nin yerinden; U55.3)"),
    "moda": (29.024884, 40.985136, 1.7, 2, 115.4, "Moda Caddesi, güneye (U55.3)"),
    "kadikoy_kus": (29.0190, 40.9930, 250.0, -22, 38, "Kadıköy ve Moda üstü, 250 m (U55.3)"),
    "galip_dede": (28.974344, 41.027828, 1.7, 2, 82.0, "Galip Dede Caddesi, Galata Kulesi'ne doğru (U55.4)"),
    "karakoy": (28.977521, 41.023508, 1.7, 2, -45.6, "Karaköy, Mumhane Caddesi, kuzeydoğuya (U55.4)"),
    "bankalar": (28.974912, 41.023733, 1.7, 2, -170.2, "Bankalar Caddesi, batıya (U55.4)"),
    "galata_kus": (28.968, 41.017, 200.0, -25, -52.9, "Galata ve Karaköy, Haliç üstünden 200 m (U55.4)"),
    "vodina": (28.950964, 41.029801, 1.7, 2, -139.3, "Balat, Vodina Caddesi, kuzeybatıya (U55.5)"),
    "kiremit": (28.947595, 41.027992, 1.7, 2, -92.5, "Balat, Kiremit Caddesi, renkli evler, kuzeye (U55.5)"),
    "darussafaka": (28.949266, 41.020769, 1.7, 2, -102.1, "Fatih, Darüşşafaka Caddesi, kuzeye (U55.5)"),
    "balat_kus": (28.958, 41.019, 180.0, -24, -132.0, "Fener, Balat ve Fatih, güneydoğudan 180 m (U55.5)"),
    "galata_kule": (28.973720, 41.025200, 20.0, 12, -52.2, "Galata Kulesi, güneybatıdan 60 m, 20 m yukarıdan (U80)"),
    "samatya_kevork": (28.93236, 41.00166, 1.7, 4, -18.0, "Samatya, Marmara Caddesi'nden Surp Kevork Kilisesi'ne (U55.6)"),
    "samatya_kus": (28.933, 40.995, 150.0, -25, -90.0, "Samatya, Marmara kıyısından 150 m, kuzeye (U55.6)"),
    "zeytinburnu_sokak": (28.90576, 40.99010, 1.7, 2, 0.0, "Zeytinburnu, 42/6. Sokak (U55.6)"),
    "zeytinburnu_kus": (28.906, 40.980, 180.0, -25, -90.0, "Zeytinburnu, güneyden 180 m (U55.6)"),
    "yesilkoy_sokak": (28.82154, 40.95771, 1.7, 2, 0.0, "Yeşilköy, Yeşilbahçe Sokağı'ndan Aya Stefanos'a (U55.7)"),
    "yesilkoy_kus": (28.825, 40.952, 180.0, -25, -90.0, "Yeşilköy, kıyıdan 180 m, kuzeye (U55.7)"),
    "bakirkoy_meydan": (28.87441, 40.98156, 1.7, 2, 180.0, "Bakırköy, General Şükrü Kanatlı Caddesi'nden Özgürlük Meydanı'na (U55.7)"),
    "bakirkoy_kus": (28.873, 40.970, 180.0, -25, -90.0, "Bakırköy, güneyden 180 m (U55.7)"),
    "caddebostan_sokak": (29.06297, 40.9687, 1.7, 2, 13.8, "Caddebostan, Sarıgül Sokağı (U55.8)"),
    "caddebostan_kus": (29.0629, 40.955, 180.0, -25, -90.0, "Caddebostan, denizden 180 m, kuzeye (U55.8)"),
    "fenerbahce_kus": (29.040, 40.962, 120.0, -20, -90.0, "Fenerbahçe ve Kalamış, denizden 160 m, kuzeye (U55.12)"),
    "suadiye_kus": (29.085, 40.951, 160.0, -25, -90.0, "Suadiye ve Bostancı, denizden 160 m, kuzeye (U55.12)"),
    "bagdat_cadde": (29.0805, 40.9611, 1.7, 2, -25.0, "Bağdat Caddesi, Suadiye, doğuya (U55.12)"),
    "maslak_kus": (29.020, 41.088, 200.0, -20, -90.0, "Maslak, 200 m'den kuzeye (U55.13)"),
    "sariyer_kus": (29.060, 41.158, 120.0, -20, -90.0, "Sarıyer çarşısı ve kıyısı, 120 m'den kuzeye (U55.14)"),
    "heybeliada_kus": (29.095, 40.892, 120.0, -20, 90.0, "Heybeliada, denizden 120 m, iskeleye güneye (U55.14)"),
    "buyukada_kus": (29.123, 40.890, 120.0, -20, 90.0, "Büyükada, denizden 120 m, iskeleye güneye (U55.14)"),
    "buyukada_bati": (29.104, 40.874, 80.0, -15, 0.0, "Büyükada, batıdan, Heybeliada açığından 80 m (U55.14)"),
    "buyukada_tepe": (29.122, 40.866, 60.0, -40, 180.0, "Büyükada, adanın üstünden 60 m, batıya (U55.14)"),
    "uskudar_cadde": (29.01548, 41.0259, 1.7, 2, 67.0, "Üsküdar, Hakimiyeti Milliye Caddesi (U55.9)"),
    "uskudar_kus": (29.005, 41.026, 180.0, -25, 0.0, "Üsküdar, Boğaz'dan 180 m, doğuya (U55.9)"),
    "beylerbeyi_sokak": (29.04495, 41.04297, 1.7, 2, 89.5, "Beylerbeyi, Şemsiefendi Sokağı (U55.9)"),
    "cengelkoy_kus": (29.040, 41.050, 180.0, -25, 0.0, "Beylerbeyi ve Çengelköy, Boğaz'dan 180 m, doğuya (U55.9)"),
    "eyup_sokak": (28.93422, 41.04743, 1.7, 2, 98.2, "Eyüp Sultan, caminin yanı (U55.10)"),
    "eyup_kus": (28.945, 41.046, 180.0, -25, 180.0, "Eyüp, Haliç'ten 180 m, batıya (U55.10)"),
    "haskoy_sokak": (28.95191, 41.04209, 1.7, 2, -56.8, "Hasköy, Küçük Parmaklık Arka Sokağı (U55.10)"),
    "kasimpasa_cadde": (28.96552, 41.03512, 1.7, 2, 59.3, "Kasımpaşa, Kulaksız Caddesi (U55.10)"),
    "kasimpasa_kus": (28.958, 41.026, 180.0, -25, -90.0, "Hasköy ve Kasımpaşa, Haliç'ten 180 m, kuzeye (U55.10)"),
    "rumelihisari_sokak": (29.05549, 41.08607, 1.7, 2, 36.8, "Rumelihisarı, Hisar Meydanı Sokağı (U55.11)"),
    "rumelihisari_kus": (29.066, 41.086, 180.0, -25, 180.0, "Rumelihisarı, Boğaz'dan 180 m, batıya (U55.11)"),
    "emirgan_sokak": (29.05509, 41.10356, 1.7, 2, 24.1, "Emirgan, Ata Olgaç Sokağı (U55.11)"),
    "emirgan_kus": (29.066, 41.106, 180.0, -25, 180.0, "Emirgan ve İstinye, Boğaz'dan 180 m, batıya (U55.11)"),
    "ist_gs_guney": (28.978541, 41.034056, 1.7, 8, 134.5, "İstiklal, Çiçek Pasajı önünden güney yakaya: Çetinkaya, Ors, Mavi (U82.1)"),
    "ist_gs_kuzey": (28.978018, 41.033776, 1.7, 8, 169.0, "İstiklal, Çiçek Pasajı'nın batısından kuzey yakaya (U82.1)"),
    "ist_tokatliyan": (28.978393, 41.033915, 1.7, 12, -80.1, "İstiklal, Tokatlıyan'ın önü (U82.1)"),
    "ist_foto_cetinkaya": (28.978147, 41.033917, 1.4, 8.5, -6.6, "İstiklal, Mapillary 360886696932701 fotoğrafının yerinden (Çetinkaya; yatay açı 68.1°) (U82.1)"),
    "ist_foto_ors": (28.978181, 41.033928, 1.4, 5.9, 2.5, "İstiklal, Mapillary 1448795489323135 fotoğrafının yerinden (Ors; yatay açı 68.1°) (U82.1)"),
    "ist_foto_tokatliyan": (28.97836, 41.033916, 1.4, 12.4, 171.5, "İstiklal, Mapillary 1605542803636309 fotoğrafının yerinden (Tokatlıyan; yatay açı 69.3°) (U82.1)"),
    "ist_foto_mavi": (28.977864, 41.033923, 1.4, -1.7, 56.8, "İstiklal, Mapillary 218912973326275 fotoğrafının yerinden (Mavi; yatay açı 75.9°) (U82.1)"),
    "galata_kule_kus": (28.972424, 41.026714, 70.0, -12, 38.7, "Galata Kulesi, kuzeybatıdan 70 m yukarıdan (U80)"),
    "kiz": (29.003127, 41.020772, None, 4, -23, "Kız Kulesi, denizden batıdan, 4 m (U77)"),
    "kiz_kus": (29.003544, 41.021492, 45.0, -28, 42, "Kız Kulesi, kuzeybatıdan 45 m yukarıdan (U77)"),
    "sultanahmet_kus": (28.9765, 40.9985, 220.0, -22, -90.0, "Sultanahmet ve Ayasofya, Marmara'dan 220 m, kuzeye (U89.6)"),
    "kopru_kus": (29.0210, 41.0375, 120.0, -8, -38.0, "15 Temmuz Şehitler Köprüsü, Ortaköy açığından 120 m (U89.6)"),
    "halic_kus": (28.9780, 41.0235, 200.0, -22, 145.0, "Haliç, Galata Köprüsü ve Süleymaniye, Karaköy üstünden 200 m (U89.6)"),
    "plaka": (29.0028077, 41.0424517, 1.1, -10, -147, "Akaretler, park eden bir arabanın arkası (plaka)"),
    "plaka2": (29.0027567, 41.0424364, 1.1, -10, -76, "Akaretler, park eden bir arabanın arkası (plaka, öbür yan)"),
}
# U83.2: the points of the yürütücü's walk from Taksim to Tünel (data/istiklal_video.json, from Tools/video_compare.py's
# notes: the video's time, its place along the avenue from the landmarks, the avenue's heading there), eyes 1.6 m up
_vid = os.path.join(HERE, "data", "istiklal_video.json")
for _v in json.load(open(_vid)) if os.path.exists(_vid) else []:
    VIEWS[_v["name"]] = (_v["lon"], _v["lat"], 1.6, -2, _v["yaw"], "İstiklal, yürüyüş videosunun bir noktası (Taksim'den %d m) (U83)" % _v["s"])
SEA_Z = {"kiyi": 3.0, "bogaz": 15.0, "kiz": 4.0}


def ground(lon, lat):
    meta = json.load(open(os.path.join(DEM_DIR, "dem.json")))
    a = np.asarray(Image.open(os.path.join(DEM_DIR, "dem.png")).convert("RGB"), dtype=np.float64)
    dem = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    c = (lon - meta["w"]) / meta["step"]
    r = (meta["n"] - lat) / meta["step"]
    c0, r0 = int(c), int(r)
    fc, fr = c - c0, r - r0
    q = dem[r0:r0 + 2, c0:c0 + 2]
    return float(q[0, 0] * (1 - fc) * (1 - fr) + q[0, 1] * fc * (1 - fr) + q[1, 0] * (1 - fc) * fr + q[1, 1] * fc * fr)


def shoot(name, view):
    lon, lat, over, pitch, yaw, _ = VIEWS[view]
    z = SEA_Z[view] if over is None else max(ground(lon, lat), 0.0) + over
    x, y = (lon - LON0) * KX * 100, -(lat - LAT0) * KY * 100
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    png = os.path.join(d, view + ".png")
    cmd = [UE, os.path.join(HERE, "ElectroWorld.uproject"), "/Game/Maps/Istanbul", "-game", "-windowed", "-ResX=1600",
           "-ResY=900", "-nosound", "-AutoShot=" + png, "-AutoShotDelay=" + os.environ.get("SHOT_DELAY", "45"), "-AutoShotNoHUD", "-Hour=" + os.environ.get("SHOT_HOUR", "10.5"),
           f"-AutoShotCam={x:.0f},{y:.0f},{z * 100:.0f},{pitch},{yaw}"] + os.environ.get("SHOT_ARGS", "").split()
    # (to a file: the trace server Unreal forks keeps a pipe open after the game has quit)
    logf = os.path.join(d, view + ".log")
    with open(logf, "w") as f:
        subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=int(os.environ.get("SHOT_TIMEOUT", "400")))
    # the frame cost is in the game's own log (not on stdout); a copy beside the shot
    game_log = os.path.expanduser("~/Library/Logs/ElectroWorld/ElectroWorld.log")
    log = open(game_log, errors="replace").read() if os.path.exists(game_log) else ""
    open(logf, "a").write(log)
    perf = [tuple(map(float, m)) for m in re.findall(r"Perf: t (\d+) s, ([\d.]+) fps, game ([\d.]+) ms, render ([\d.]+) ms, GPU ([\d.]+) ms", log)]
    last = [p for p in perf if 35 <= p[0] <= 45]
    med = {k: round(statistics.median(p[i] for p in last), 1) for i, k in ((1, "fps"), (2, "game_ms"), (3, "render_ms"), (4, "gpu_ms"))} if last else {}
    print(view, "ok" if os.path.exists(png) else "NO SHOT", med, flush=True)
    return med


def label(im, text, font):
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, 0, im.width, 34), fill=(0, 0, 0))
    dr.text((10, 6), text, fill=(255, 255, 255), font=font)
    return im


def font(size):
    for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def sheet(name):
    d = os.path.join(OUT, name)
    perf = json.load(open(os.path.join(d, "perf.json")))
    tiles = []
    for v in VIEWS:
        p = os.path.join(d, v + ".png")
        if os.path.exists(p):
            im = Image.open(p).convert("RGB").resize((800, 450))
            pf = perf.get(v, {})
            tiles.append(label(im, f"{VIEWS[v][5]}  ·  GPU {pf.get('gpu_ms', '?')} ms, {pf.get('fps', '?')} kare/sn", font(18)))
    cols = 2
    rows = math.ceil(len(tiles) / cols)
    s = Image.new("RGB", (800 * cols, 450 * rows), (20, 20, 20))
    for i, t in enumerate(tiles):
        s.paste(t, ((i % cols) * 800, (i // cols) * 450))
    s.save(os.path.join(d, "sheet.jpg"), quality=88)


def compare(a, b):
    rows = []
    for v in VIEWS:
        pa, pb = os.path.join(OUT, a, v + ".png"), os.path.join(OUT, b, v + ".png")
        if os.path.exists(pa) and os.path.exists(pb):
            r = Image.new("RGB", (1600, 450))
            r.paste(label(Image.open(pa).convert("RGB").resize((800, 450)), f"{a} · {VIEWS[v][5]}", font(18)), (0, 0))
            r.paste(label(Image.open(pb).convert("RGB").resize((800, 450)), f"{b} · {VIEWS[v][5]}", font(18)), (800, 0))
            rows.append(r)
    s = Image.new("RGB", (1600, 450 * len(rows)))
    for i, r in enumerate(rows):
        s.paste(r, (0, i * 450))
    out = os.path.join(OUT, f"compare_{a}_{b}.jpg")
    s.save(out, quality=88)
    print(out)


if __name__ == "__main__":
    if sys.argv[1] == "--compare":
        compare(sys.argv[2], sys.argv[3])
        sys.exit()
    name, views = sys.argv[1], sys.argv[2:] or list(VIEWS)
    pj = os.path.join(OUT, name, "perf.json")
    perf = json.load(open(pj)) if os.path.exists(pj) else {}
    for v in views:
        perf[v] = shoot(name, v)
        json.dump(perf, open(pj, "w"), indent=1)
    sheet(name)
    print(os.path.join(OUT, name, "sheet.jpg"))
