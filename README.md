# ELECTRO · İstanbul (Unreal Engine 5.8)

Gezilebilen, kendi kendine yeten bir İstanbul ve içinde ELECTRO elektrikli teslimat filosunun simülasyonu. Şehir
OpenStreetMap verisinden betiklerle üretilir: 1.051 kare (her biri 400 m), 39,77 milyon üçgen; cepheler, camiler, simge
yapılar, trafik, yayalar, vapurlar, nostaljik tramvay, gece ve gündüz. Google ya da Cesium verisi kullanılmaz.

> **Durum (2026-12-07):** Kılavuz temiz bir klonda denendi (aynı makinede, motor kuruluyken): klon, içerik paketi,
> denetim, derleme (25 sn) ve oyunun ilk açılışı (12 dk) sorunsuz; 4. adımdaki Epic içerikleri olmadan şehir, simge
> yapılar, tramvay rayı ve vitrinler görünür, arabalar ve insanlar görünmez. Başka bir makinede henüz denenmedi.
> Proje planı ve sonuç notları `electro-v2` deposundaki `PLAN.md` içinde. Şehrin nasıl kurulduğu:
> [`docs/istanbul-modeli.md`](docs/istanbul-modeli.md).

## Depoda ne var, ne yok

| Depoda | Depoda değil |
|---|---|
| `Source/` oyunun C++ kodu (8.937 satır) | `Content/` oyunun içeriği (16 GB); 3. ve 4. adımla gelir |
| `Tools/` içeriği üreten ve Unreal'e aktaran betikler | `Import/` betiklerin ara çıktıları (9,1 GB); yalnız şehri yeniden üretmek için gerekir |
| `Config/` proje ayarları | Epic'in içerikleri (MetaHuman'lar, City Sample araçları, Megascans); lisansları gereği dağıtılamaz |
| `data/` cephe düzeltmeleri, tabela ve video noktaları | Şehir kurucusu (`build_offline_city.py`); ileride eklenecek (U89.5) |

## Gerekenler

- Apple Silicon (M serisi) Mac. Proje yalnız şu makinede denendi: Apple M4 Pro, 48 GB bellek, macOS 27.2. Windows ve
  Linux denenmedi.
- Yaklaşık 120 GB boş disk: motor 60 GB, proje ve içerik 20 GB, Unreal'in önbelleği 30–40 GB.
- [Epic Games Launcher](https://store.epicgames.com/download) ile **Unreal Engine 5.8**, varsayılan yerine
  (`/Users/Shared/Epic Games/UE_5.8`). Betikler bu yolu varsayar.
- **Xcode** (denenen sürüm 27.2); bir kez açılıp lisansı kabul edilmeli. C++ kodu ilk açılışta derlenir.
- Betikler için [uv](https://docs.astral.sh/uv/); bazı hazırlık betikleri için [Blender](https://www.blender.org)
  (denenen sürüm 5.2).
- Ücretsiz bir Epic Games hesabı (4. adım için).

## Kurulum

### 1. Depoyu klonla

```bash
git clone https://github.com/asimsinan/electro-unreal.git
```

### 2. Kurulumu denetle

```bash
cd electro-unreal && python3 Tools/check_setup.py
```

Betik motoru, Xcode'u ve içerik klasörlerini arar; eksik olanı ve hangi adımla geleceğini söyler. Her adımdan sonra
yeniden çalıştırılabilir.

### 3. İçerik paketini indir

Deponun [Releases](https://github.com/asimsinan/electro-unreal/releases) sayfasındaki `electro-icerik.tar.*`
iki parçasını (toplam 3,1 GB) ve `SHA256SUMS` dosyasını indir, sağlamasını yap ve deponun köküne aç:

```bash
shasum -a 256 -c SHA256SUMS
```

```bash
cat electro-icerik.tar.* | tar -x -C .
```

Paket, açık veriden üretilen ve dağıtılabilen içeriği getirir: şehir (`Content/City`), harita (`Content/Maps`), simge
yapılar, İstiklal Caddesi, sokak eşyaları, ELECTRO kamyonetleri, yayalar, sesler, arayüz ve oyunun okuduğu veri
dosyaları (`Content/Data`). Paketi `Tools/make_content_pack.sh` üretir; nelerin dışarıda bırakıldığı başında yazar.

### 4. Epic'in içeriklerini kendi hesabınla ekle

Bunlar ücretsizdir, ama Epic'in lisansı başkasının dağıtmasına izin vermez. Eksik kalan parça tabloda yazıyor.

| İçerik | Nereden | Sonra çalıştır | Yoksa ne eksik kalır |
|---|---|---|---|
| City Sample Vehicles | [Fab](https://www.fab.com), "Add to Project" → `Content/CitySampleVehicles` | `Tools/import_vehicles.py` | Park etmiş ve hareket eden arabalar |
| Megascans, sokak eşyaları: Wooden Bench, Trash Can, Decorative Metal Planter, Metal Bollard, Metal Manhole Cover (3 adet), Graffiti (2), Graffiti Tag (3) | Fab; Launcher ile kitaplığa indir | `Tools/prep_megascans.py`, `Tools/import_megascans.py` | Banklar, çöp kutuları, rögar kapakları, duvar yazıları |
| Megascans, yüzeyler: Stucco Wall, Worn Painted Wall, Fresh Wall Plaster, Flaked Paint Wall, Fine American Road, Worn Pavement | Fab; Launcher ile kitaplığa indir | `Tools/make_facade_tex.py`, `Tools/prep_surfaces.py`, sonra `Tools/import_megascans.py` | Üç cephe tipinin ve düz zemin katların dokusu; asfalt ve kaldırım taraması |
| MetaHuman Crowd Sample (kalabalığın giysileri ve saçları; motor eklentisi) | Fab, "Install to Engine"; sonra depo kökünde `mkdir -p Plugins && ln -s "/Users/Shared/Epic Games/UE_5.8/Engine/Plugins/Marketplace/MetaHumanCrowdSample_5.8" Plugins/MetaHumanCrowdContent` | `Tools/import_crowd.py` | Kalabalığın giysileri ve saçları. Eklenti isteğe bağlıdır; yokken proje yine derlenir |
| MetaHuman'lar (oyuncu ve yakındaki yayalar) | Editörde Epic hesabıyla bir kez oturum aç | `Tools/make_metahumans.py`, `Tools/make_player_mh.py`, `Tools/make_crowd_mh.py` | Oyuncunun bedeni ve gerçekçi kalabalık |
| Ağaçların dalları (motorun Procedural Vegetation Editor içeriği) | Motorla gelir | `Tools/export_pve_twigs.py`, `Tools/make_trees_full.py`, `Tools/make_trees_ue.py` | Yapraklı ağaçlar |

Her betiğin başında ne yaptığı ve nasıl çalıştırılacağı yazar. Editörde koşan betiklerin ortak biçimi:

```bash
"/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$PWD/ElectroWorld.uproject" -run=pythonscript -script="$PWD/Tools/import_vehicles.py" -unattended -nosplash
```

### 5. Projeyi aç

`ElectroWorld.uproject` dosyasına çift tıkla. İlk açılışta Unreal modülü derlemeyi önerir ("Yes"); ardından şehrin
gölgelendiricilerini ve Nanite verisini kendi önbelleğine kurar. **İlk açılış 10–20 dakika sürer** (denenen makinede 12 dk);
sonrakiler bir iki dakika alır.

### 6. Oyna

Editörde Play düğmesi, ya da editörsüz:

```bash
"/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$PWD/ElectroWorld.uproject" /Game/Maps/Istanbul -game -windowed -ResX=1920 -ResY=1080
```

## Tuşlar

Oyunda H tuşu güncel listeyi gösterir.

| Tuş | Ne yapar |
|---|---|
| W A S D, fare | Hareket ve bakış |
| F | Yürüme / uçma |
| C | Bakış açısını değiştir |
| Sol Shift | Hızlan |
| Fare tekerleği, + / − | Hareket hızı |
| [ / ] | Bakış hassasiyeti |
| V | Kuşbakışı |
| M | Harita (açıkken S: arama) |
| T / G | Saati ileri / geri al |
| P | Zamanı akıt |
| N | Gündüz / gece |
| Boşluk | Filo simülasyonunu başlat / durdur |
| . / , | Simülasyon hızı |
| R | Simülasyonu baştan başlat |
| Tab | Sıradaki kamyoneti izle |
| E | Kamyonete bin |
| K | Sürüş (ok tuşları ya da W A S D) |
| B | Önden görünüm |
| Esc | Çık / geri |

## Şehri yeniden üretmek

Şehir üç aşamada kurulur:

1. **Kurucu** OpenStreetMap verisinden karelerin geometrisini ve dokuları `Import/istanbul` altına yazar. Kurucu
   (`build_offline_city.py`) henüz bu depoda değildir (U89.5).
2. **Hazırlık betikleri** (`Tools/make_*.py`, `Tools/prep_*.py`) tabelaları, park etmiş arabaları, simge yapıları, rayları
   ve benzerlerini `Import/` altına üretir.
3. **Aktarma betikleri** (`Tools/import_*.py`) bunları editörde `Content/` altına ve haritaya yazar.

`fbx/` ve `data/rc101_poses.json` ilk pilottan (U29) kalmıştır: web sahnesinin Blender modelleri ve rc101 planının
16 kamyonunun konumları.

## Lisans ve kaynaklar

Kullanılan üçüncü taraf veri ve içerik `CREDITS.md` içinde. Şehrin geometrisi © OpenStreetMap katkıcıları (ODbL 1.0).
