# ELECTRO · İstanbul (Unreal Engine 5.8)

**Türkçe** · [English](README.en.md)

Gezilebilen, kendi kendine yeten bir İstanbul ve içinde ELECTRO elektrikli teslimat filosunun simülasyonu. Şehir
OpenStreetMap verisinden betiklerle üretilir: 1.051 kare (her biri 400 m), 39,77 milyon üçgen; cepheler, camiler, simge
yapılar, trafik, yayalar, vapurlar, nostaljik tramvay, gece ve gündüz. Google ya da Cesium verisi kullanılmaz.

![Beşiktaş'ın üstünden Boğaz'a bakış, 300 m](docs/img/kus.jpg)

> **Durum (2026-12-07):** Kılavuz temiz bir klonda denendi (aynı makinede, motor kuruluyken): klon, içerik paketi,
> denetim, derleme (25 sn) ve oyunun ilk açılışı (12 dk) sorunsuz; 4. adımdaki Epic içerikleri olmadan şehir, simge
> yapılar, tramvay rayı ve vitrinler görünür, arabalar ve insanlar görünmez. Başka bir makinede henüz denenmedi.
> Proje planı ve sonuç notları `electro-v2` deposundaki `PLAN.md` içinde. Şehrin nasıl kurulduğu aşağıda,
> "İstanbul'u nasıl modelledik" bölümünde.

## Depoda ne var, ne yok

| Depoda | Depoda değil |
|---|---|
| `Source/` oyunun C++ kodu (8.937 satır) | `Content/` oyunun içeriği (16 GB); 3. ve 4. adımla gelir |
| `Tools/` içeriği üreten ve Unreal'e aktaran betikler | `Import/` betiklerin ara çıktıları (9,1 GB); yalnız şehri yeniden üretmek için gerekir |
| `Config/` proje ayarları | Epic'in içerikleri (MetaHuman'lar, City Sample araçları, Megascans); lisansları gereği dağıtılamaz |
| `data/` cephe düzeltmeleri, tabela ve video noktaları, teslimat planı | Kurucunun ham girdileri (OpenStreetMap kesiti, arazi, dokular; 220 MB); `Tools/fetch_city_inputs.py` indirir |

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

## İstanbul'u nasıl modelledik

Şehir elle modellenmedi: açık veriden, betiklerle üretildi. Aynı betikler yeniden çalıştırıldığında şehir yeniden
kurulur. Bütün görüntüler oyunun içinden, hiçbir rötuş yapılmadan alındı (3.200 × 1.800 çekildi, 1.600 piksele
küçültüldü). Gökyüzü kadrajlarındaki mavi iğneler ve yoldaki mavi şerit ELECTRO filosunun harita işaretleridir.

### Kısaca

| | |
|---|---|
| Kapsam | Tarihî Yarımada, Beyoğlu, Beşiktaş, Boğaz'ın iki yakası (Sarıyer'e kadar), Kadıköy–Bostancı, Bakırköy–Yeşilköy, Heybeliada ve Büyükada |
| Ayrıntılı şehir | 1.051 kare (her biri 400 × 400 m), 39,77 milyon üçgen |
| Uzak şehir | 320.102 bina, 328 büyük kare, 5,38 milyon üçgen |
| Bina | 93.645 OpenStreetMap binası; 578 kubbe, 442 minare |
| Yol | 77.304 OpenStreetMap yolu |
| Sokak eşyası | 234.262 parça (36.369 sokak lambası dahil), 63.393 park etmiş araba |
| Tabela | 6.476 dükkân adı, gerçek yerinde |

### 1. Veri: her şey açık kaynaklardan

| Ne için | Kaynak |
|---|---|
| Binaların tabanı, yollar, parklar, kıyı, tramvay hattı, dükkân adları | OpenStreetMap |
| Arazi yüksekliği (yokuşlar, tepeler, kıyı) | Terrain Tiles (SRTM ve benzeri açık yükseklik verisi) |
| Mahalle mahalle kat sayıları | İBB Açık Veri Portalı (2017) |
| Tek tek binaların kat sayısı ve cephe tipi; İstiklal'in cephe dokuları ve tabelaları | Mapillary sokak fotoğrafları |
| Zemin, sıva, çatı ve kaplama dokuları | ambientCG (CC0) ve Megascans taramaları |

Lisansların tam listesi [`CREDITS.md`](CREDITS.md) içindedir.

### 2. Arazi

Şehrin altında bir yükseklik ızgarası vardır. Her bina, yol ve ağaç yüksekliğini bu ızgaradan alır; İstanbul'un
yokuşları bu yüzden yerindedir. Yokuştaki binalarda zemin kat sokağın eğimine göre basamaklanır: 37.700 bina
yükseltildi, ortanca yükseltme 0,51 m.

![Üsküdar, Boğaz'dan](docs/img/uskudar_kus.jpg)
*Üsküdar, Boğaz'dan: şehir kıyıdan tepelere doğru yükselir.*

### 3. Binalar

Her bina OpenStreetMap'teki taban çizgisinden yükseltilir. Yükseklik üç kaynaktan, güvenilirlik sırasıyla gelir:

1. **Sokak fotoğrafı.** 8.518 binanın kat sayısı ve cephe tipi Mapillary fotoğraflarından okundu.
2. **OpenStreetMap'teki yükseklik ya da kat sayısı**, yazılmışsa.
3. **Mahallenin dağılımı.** İBB'nin verisinden 234 mahalledeki 73.869 binaya, o mahallede kaç katlı binadan kaç tane
   olduğuna uygun bir kat sayısı verilir.

Cepheler düz bir resim değildir. Kurucu her duvarı 3 m'lik bölmelere ve katlara ayırır; her bölmeye bir **cephe
kitinden** gerçek ölçülü bir parça koyar: girintili pencere, mermer denizlik, panjur kutusu, balkon ve korkuluğu, cumba,
kapı, dükkân vitrini. Kitin altı konut tipi vardır: betonarme apartman (açık ya da kapalı balkonlu), Beyoğlu'nun
kemerli Levanten taş cephesi, balkon kapılı, ikiz dar pencereli, şerit pencereli modern ve boyalı ahşap Osmanlı evi.
Şehrin tamamında 3,39 milyon duvar parçası vardır.

![Sultanahmet Meydanı](docs/img/sultanahmet.jpg)
*Sultanahmet Meydanı'ndan Sultanahmet Camii.*

Çatılar da tipe göre değişir: eski semtlerde eğimli kiremit, apartmanlarda parapetli düz çatı, üstünde su depoları.

### 4. Yollar ve sokak hayatı

Yollar OpenStreetMap çizgilerinin etrafına, sınıfına ve şerit sayısına göre genişlik verilerek kurulur. Ana yollarda
asfalt ve şerit çizgileri, eski semtlerin dar sokaklarında parke taşı, yaya alanlarında granit vardır. Kaldırım, yol
ile binalar arasında kalan şerittir.

Sokakları dolduran her şey kurallarla yerleştirilir:

- **Park etmiş arabalar** kaldırım kenarındaki boş yerlere: 118.849 yerden, şeritleri kapatmayan 63.393'üne. Renkleri
  Türkiye'deki dağılıma göre (çoğu beyaz, gri ve siyah; taksiler sarı), plakaları Türk plakası.
- **Dükkân tabelaları** OpenStreetMap'teki 17.664 gerçek dükkânın adıyla, kendi binasının zemin katında.
- **Ağaçlar** üç türdür: çınar, fıstık çamı ve servi. OpenStreetMap'teki 5.288 ağaç noktasına ve parkların içine dikilir.
- Sokak lambaları, banklar, çöp kutuları, rögar kapakları, klimalar ve duvar yazıları.

![Bağdat Caddesi](docs/img/bagdat_cadde.jpg)
*Bağdat Caddesi, Suadiye.*

### 5. Simge yapılar

Ücretsiz modeli bulunmayan yapılar yayımlanmış ölçülerine göre Blender'da betikle kuruldu:

- **15 Temmuz Şehitler Köprüsü:** 1.560 m; ana açıklık 1.074 m, kuleler denizden 165 m.
- **Klasik camiler** tek bir üreteçten: Ayasofya (kubbesi 31 m genişlikte, 55,6 m yüksekte), Sultanahmet (altı
  minareli), Süleymaniye, Yeni Cami. Kubbe, yarım kubbeler, revaklı avlu, şadırvan ve şerefeli minareler ölçülerine göre.
- **Taksim Cumhuriyet Anıtı**, **Galata Kulesi** ve **Kız Kulesi**.

Yerleri ve yönleri OpenStreetMap'teki taban çizgilerinden alınır. Şehirdeki diğer 578 kubbe ve 442 minare, cami
olarak işaretlenmiş binalara kurucu tarafından eklenir.

![Tarihî Yarımada, Marmara'dan](docs/img/sultanahmet_kus.jpg)
*Sultanahmet ve Ayasofya, Marmara tarafından 220 m yükseklikten.*

![15 Temmuz Şehitler Köprüsü](docs/img/kopru_kus.jpg)
*15 Temmuz Şehitler Köprüsü, Ortaköy açığından.*

![Kız Kulesi](docs/img/kiz_kus.jpg)
*Kız Kulesi, 45 m yukarıdan.*

### 6. Bir caddeye yakından bakmak: İstiklal

İstiklal Caddesi, yöntemin en ileri götürüldüğü yerdir. Tünel'den Taksim'e 1.300 m boyunca:

- Her cephenin pencere sütunu sayısı, kat yüksekliği ve rengi o binanın fotoğraflarından okundu.
- Cephe dokuları, cephe başına 24'e kadar sokak fotoğrafının **ortancasından** üretildi. Böylece önden geçen insanlar
  ve gölgeler kendiliğinden silinir.
- 113 binadaki 159 tabela fotoğraflardan okundu.
- Cadde duvardan duvara granit kaplıdır; nostaljik tramvayın 1.930 m'lik rayı kaplamaya gömülüdür.
- Sonuç, caddenin baştan sona yürünerek çekilmiş bir videosuyla 17 noktada yan yana karşılaştırıldı.

![İstiklal'de yayalar](docs/img/istiklal.jpg)
*İstiklal Caddesi: yayalar, tramvay rayı ve fotoğraflardan okunan tabelalar.*

![İstiklal Caddesi](docs/img/vid_0298.jpg)
*İstiklal Caddesi, Taksim'den 298 m.*

![Taksim Meydanı ve Cumhuriyet Anıtı](docs/img/anit_gb.jpg)
*Taksim Meydanı, Cumhuriyet Anıtı.*

### 7. Deniz, gökyüzü ve hareket

- **Deniz** yakında gerçek dalga yüzeyi (Gerstner dalgaları), uzakta kayan dalga dokularıdır; Boğaz'da vapurlar gider.
- **Gökyüzü ve ışık** fizikseldir: güneşin yeri saate göre değişir, gece sokak lambaları ve pencereler yanar.
- **Trafik** yol şeritlerini izler; **yayalar** kaldırımlarda yürür. Kameraya yakın olanlar MetaHuman'dır.
- **ELECTRO filosu**, doğrulanmış teslimat planının saatine göre şehirde dolaşır; kamyonetler izlenebilir ve sürülebilir.

![Galata ve Karaköy, gece](docs/img/galata_kus_gece.jpg)
*Galata ve Karaköy, saat 21:00.*

### 8. Uzak şehir

1.051 ayrıntılı karenin dışında kalan İstanbul, basitleştirilmiş 320.102 binayla çizilir. Ufuk bu sayede boş kalmaz;
ayrıntılı şehir ise oyuncunun gezdiği yerlerde bütün ayrıntısıyla durur.

### Semt semt

![Haliç, Galata Köprüsü ve Süleymaniye](docs/img/halic_kus.jpg)
*Haliç: Karaköy'ün üstünden Tarihî Yarımada'ya.*

![Galata ve Karaköy](docs/img/galata_kus.jpg)
*Galata ve Karaköy, Haliç tarafından.*

![Eminönü](docs/img/eminonu.jpg)
*Eminönü, Yeni Cami'ye doğru.*

![Dolmabahçe Caddesi](docs/img/dolmabahce_cadde.jpg)
*Dolmabahçe Caddesi; mavi şerit bir kamyonetin güzergâhıdır.*

![Kadıköy ve Moda](docs/img/kadikoy_kus.jpg)
*Kadıköy ve Moda, 250 m yükseklikten.*

![Boğaz](docs/img/bogaz.jpg)
*Boğaz ve köprü, Ortaköy açığından deniz seviyesinde.*

![Kız Kulesi, denizden](docs/img/kiz.jpg)
*Kız Kulesi, denizden.*

![Büyükada](docs/img/buyukada_tepe.jpg)
*Büyükada: adanın tepesindeki çamlık ve kıyıdaki evler.*

### Sınırlar

- Binaların iç mekânı yoktur; dükkân vitrinlerinin arkasında derinlik hissi veren bir iç görünüm vardır.
- Fotoğraftan okunmayan binalarda cephe tipi ve renk, semtin karakterine göre seçilir; tek tek binalar gerçeğinden
  farklı olabilir.
- OpenStreetMap'te eksik ya da yanlış olan şey modelde de eksik ya da yanlıştır.

Kadrajlar tek komutla yeniden çekilebilir (liste `Tools/city_shots.py` içindeki `VIEWS` tablosunda):

```bash
uv run --with pillow --with numpy python Tools/city_shots.py belge kus
```

## Şehri yeniden üretmek

Oynamak için gerekmez; içerik paketi kurulmuş şehri getirir. Şehri değiştirmek ya da güncel OpenStreetMap ile yeniden
kurmak için:

```bash
uv run --with osmium --with numpy --with pillow python Tools/fetch_city_inputs.py
```

```bash
uv run --with osmium --with shapely python Tools/make_floors.py Import/in/osm/Istanbul_adalar.osm.pbf
```

```bash
Tools/build_city.sh deneme
```

1. **Girdiler** (`fetch_city_inputs.py`, 220 MB): BBBike'ın İstanbul OpenStreetMap kesiti ile Overpass'tan Adalar
   birleştirilir; arazi ızgarası AWS Terrain Tiles'tan kurulur; 16 ambientCG doku takımı indirilir. `make_floors.py`
   İBB'nin mahalle bazlı kat sayılarını OpenStreetMap'in mahalle sınırlarına bağlar.
2. **Kurucu** (`Tools/build_offline_city.py`) 1.051 karenin geometrisini, dokuları ve sokak verisini
   `Import/build_<ad>/` altına yazar. Denenen makinede 1 saat 20 dakika sürer. `BUILD_ONLY=1` burada durur.
3. **Hazırlık ve aktarma:** değişen kareler `Import/istanbul` altına kopyalanır, tabelalar ve park etmiş arabalar
   yeniden üretilir (`make_signs.py`, `park_cars.py`), Unreal bunları `Content/` altına ve haritaya yazar
   (`import_city.py` ve diğerleri). Bütün kareler için yaklaşık 5 saat.

İndirilen OpenStreetMap bugünkü veridir; yayımlanan şehir 2026-10-30 (Adalar 2026-11-20) kesitinden kuruldu. Yeniden
kurulan şehir bu yüzden yayımlananla birebir aynı olmaz. Simge yapılar, İstiklal, raylar ve benzerleri ayrı hazırlık
betikleriyle (`Tools/make_*.py`, `Tools/prep_*.py`) üretilir; her birinin başında nasıl çalıştırılacağı yazar.

`fbx/` ve `data/rc101_poses.json` ilk pilottan (U29) kalmıştır: web sahnesinin Blender modelleri ve rc101 planının
16 kamyonunun konumları.

## Lisans ve kaynaklar

Kullanılan üçüncü taraf veri ve içerik `CREDITS.md` içinde. Şehrin geometrisi © OpenStreetMap katkıcıları (ODbL 1.0).
