# İstanbul'u nasıl modelledik

Bu belge, oyundaki İstanbul'un nereden geldiğini ve hangi adımlarla kurulduğunu anlatır. Şehir elle modellenmedi:
açık veriden, betiklerle üretildi. Aynı betikler yeniden çalıştırıldığında aynı şehir yeniden kurulur. Google ya da
Cesium verisi kullanılmadı.

Bütün görüntüler oyunun içinden, hiçbir rötuş yapılmadan alındı (Unreal Engine 5.8; 3.200 × 1.800 çekildi, belge için 1.600 piksele küçültüldü). Gökyüzü kadrajlarındaki
mavi iğneler ve yoldaki mavi şerit ELECTRO filosunun harita işaretleridir.

![Beşiktaş'ın üstünden Boğaz'a bakış, 300 m](img/kus.jpg)
*Beşiktaş'ın üstünden, 300 m yükseklikten.*

## Kısaca

| | |
|---|---|
| Kapsam | Tarihî Yarımada, Beyoğlu, Beşiktaş, Boğaz'ın iki yakası (Sarıyer'e kadar), Kadıköy–Bostancı, Bakırköy–Yeşilköy, Heybeliada ve Büyükada |
| Ayrıntılı şehir | 1.051 kare (her biri 400 × 400 m), 39,77 milyon üçgen |
| Uzak şehir | 320.102 bina, 328 büyük kare, 5,38 milyon üçgen |
| Bina | 93.645 OpenStreetMap binası; 578 kubbe, 442 minare |
| Yol | 77.304 OpenStreetMap yolu |
| Sokak eşyası | 234.262 parça (36.369 sokak lambası dahil), 63.393 park etmiş araba |
| Tabela | 6.476 dükkân adı, gerçek yerinde |

## 1. Veri: her şey açık kaynaklardan

| Ne için | Kaynak |
|---|---|
| Binaların tabanı, yollar, parklar, kıyı, tramvay hattı, dükkân adları | OpenStreetMap |
| Arazi yüksekliği (yokuşlar, tepeler, kıyı) | Terrain Tiles (SRTM ve benzeri açık yükseklik verisi) |
| Mahalle mahalle kat sayıları | İBB Açık Veri Portalı (2017) |
| Tek tek binaların kat sayısı ve cephe tipi; İstiklal'in cephe dokuları ve tabelaları | Mapillary sokak fotoğrafları |
| Zemin, sıva, çatı ve kaplama dokuları | ambientCG (CC0) ve Megascans taramaları |

Lisansların tam listesi `CREDITS.md` içindedir.

## 2. Arazi

Şehrin altında bir yükseklik ızgarası vardır. Her bina, yol ve ağaç yüksekliğini bu ızgaradan alır; İstanbul'un
yokuşları bu yüzden yerindedir. Yokuştaki binalarda zemin kat sokağın eğimine göre basamaklanır: 37.700 bina
yükseltildi, ortanca yükseltme 0,51 m.

![Üsküdar, Boğaz'dan](img/uskudar_kus.jpg)
*Üsküdar, Boğaz'dan: şehir kıyıdan tepelere doğru yükselir.*

## 3. Binalar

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

![Sultanahmet Meydanı](img/sultanahmet.jpg)
*Sultanahmet Meydanı'ndan Sultanahmet Camii.*

Çatılar da tipe göre değişir: eski semtlerde eğimli kiremit, apartmanlarda parapetli düz çatı, üstünde su depoları.

## 4. Yollar ve sokak hayatı

Yollar OpenStreetMap çizgilerinin etrafına, sınıfına ve şerit sayısına göre genişlik verilerek kurulur. Ana yollarda
asfalt ve şerit çizgileri, eski semtlerin dar sokaklarında parke taşı, yaya alanlarında granit vardır. Kaldırım, yol
ile binalar arasında kalan şerittir.

Sokakları dolduran her şey kurallarla yerleştirilir:

- **Park etmiş arabalar** kaldırım kenarındaki boş yerlere: 118.849 yerden, şeritleri kapatmayan 63.393'üne. Renkleri
  Türkiye'deki dağılıma göre (çoğu beyaz, gri ve siyah; taksiler sarı), plakaları Türk plakası.
- **Dükkân tabelaları** OpenStreetMap'teki 17.664 gerçek dükkânın adıyla, kendi binasının zemin katında.
- **Ağaçlar** üç türdür: çınar, fıstık çamı ve servi. OpenStreetMap'teki 5.288 ağaç noktasına ve parkların içine dikilir.
- Sokak lambaları, banklar, çöp kutuları, rögar kapakları, klimalar ve duvar yazıları.

![Bağdat Caddesi](img/bagdat_cadde.jpg)
*Bağdat Caddesi, Suadiye.*

## 5. Simge yapılar

Ücretsiz modeli bulunmayan yapılar yayımlanmış ölçülerine göre Blender'da betikle kuruldu:

- **15 Temmuz Şehitler Köprüsü:** 1.560 m; ana açıklık 1.074 m, kuleler denizden 165 m.
- **Klasik camiler** tek bir üreteçten: Ayasofya (kubbesi 31 m genişlikte, 55,6 m yüksekte), Sultanahmet (altı
  minareli), Süleymaniye, Yeni Cami. Kubbe, yarım kubbeler, revaklı avlu, şadırvan ve şerefeli minareler ölçülerine göre.
- **Taksim Cumhuriyet Anıtı**, **Galata Kulesi** ve **Kız Kulesi**.

Yerleri ve yönleri OpenStreetMap'teki taban çizgilerinden alınır. Şehirdeki diğer 578 kubbe ve 442 minare, cami
olarak işaretlenmiş binalara kurucu tarafından eklenir.

![Tarihî Yarımada, Marmara'dan](img/sultanahmet_kus.jpg)
*Sultanahmet ve Ayasofya, Marmara tarafından 220 m yükseklikten.*

![15 Temmuz Şehitler Köprüsü](img/kopru_kus.jpg)
*15 Temmuz Şehitler Köprüsü, Ortaköy açığından.*

![Kız Kulesi](img/kiz_kus.jpg)
*Kız Kulesi, 45 m yukarıdan.*

## 6. Bir caddeye yakından bakmak: İstiklal

İstiklal Caddesi, yöntemin en ileri götürüldüğü yerdir. Tünel'den Taksim'e 1.300 m boyunca:

- Her cephenin pencere sütunu sayısı, kat yüksekliği ve rengi o binanın fotoğraflarından okundu.
- Cephe dokuları, cephe başına 24'e kadar sokak fotoğrafının **ortancasından** üretildi. Böylece önden geçen insanlar
  ve gölgeler kendiliğinden silinir.
- 113 binadaki 159 tabela fotoğraflardan okundu.
- Cadde duvardan duvara granit kaplıdır; nostaljik tramvayın 1.930 m'lik rayı kaplamaya gömülüdür.
- Sonuç, caddenin baştan sona yürünerek çekilmiş bir videosuyla 17 noktada yan yana karşılaştırıldı.

![İstiklal'de yayalar](img/istiklal.jpg)
*İstiklal Caddesi: yayalar, tramvay rayı ve fotoğraflardan okunan tabelalar.*

![İstiklal Caddesi](img/vid_0298.jpg)
*İstiklal Caddesi, Taksim'den 298 m.*

![Taksim Meydanı ve Cumhuriyet Anıtı](img/anit_gb.jpg)
*Taksim Meydanı, Cumhuriyet Anıtı.*

## 7. Deniz, gökyüzü ve hareket

- **Deniz** yakında gerçek dalga yüzeyi (Gerstner dalgaları), uzakta kayan dalga dokularıdır; Boğaz'da vapurlar gider.
- **Gökyüzü ve ışık** fizikseldir: güneşin yeri saate göre değişir, gece sokak lambaları ve pencereler yanar.
- **Trafik** yol şeritlerini izler; **yayalar** kaldırımlarda yürür. Kameraya yakın olanlar MetaHuman'dır.
- **ELECTRO filosu**, doğrulanmış teslimat planının saatine göre şehirde dolaşır; kamyonetler izlenebilir ve sürülebilir.

![Galata ve Karaköy, gece](img/galata_kus_gece.jpg)
*Galata ve Karaköy, saat 21:00.*

## 8. Uzak şehir

1.051 ayrıntılı karenin dışında kalan İstanbul, basitleştirilmiş 320.102 binayla çizilir. Ufuk bu sayede boş kalmaz;
ayrıntılı şehir ise oyuncunun gezdiği yerlerde bütün ayrıntısıyla durur.

## Semt semt

![Haliç, Galata Köprüsü ve Süleymaniye](img/halic_kus.jpg)
*Haliç: Karaköy'ün üstünden Tarihî Yarımada'ya.*

![Galata ve Karaköy](img/galata_kus.jpg)
*Galata ve Karaköy, Haliç tarafından.*

![Eminönü](img/eminonu.jpg)
*Eminönü, Yeni Cami'ye doğru.*

![Dolmabahçe Caddesi](img/dolmabahce_cadde.jpg)
*Dolmabahçe Caddesi; mavi şerit bir kamyonetin güzergâhıdır.*

![Kadıköy ve Moda](img/kadikoy_kus.jpg)
*Kadıköy ve Moda, 250 m yükseklikten.*

![Boğaz](img/bogaz.jpg)
*Boğaz ve köprü, Ortaköy açığından deniz seviyesinde.*

![Kız Kulesi, denizden](img/kiz.jpg)
*Kız Kulesi, denizden.*

![Büyükada](img/buyukada_tepe.jpg)
*Büyükada: adanın tepesindeki çamlık ve kıyıdaki evler.*

## Sınırlar

- Binaların iç mekânı yoktur; dükkân vitrinlerinin arkasında derinlik hissi veren bir iç görünüm vardır.
- Fotoğraftan okunmayan binalarda cephe tipi ve renk, semtin karakterine göre seçilir; tek tek binalar gerçeğinden
  farklı olabilir.
- OpenStreetMap'te eksik ya da yanlış olan şey modelde de eksik ya da yanlıştır.

## Kendi bilgisayarında

Kurulum `README.md` içinde adım adım anlatılır. Bu belgedeki kadrajların tümü tek komutla yeniden çekilebilir:

```bash
uv run --with pillow --with numpy python Tools/city_shots.py belge kus
```

Kadrajların listesi (`kus`, `sultanahmet`, `kopru_kus`, …) `Tools/city_shots.py` içindeki `VIEWS` tablosundadır.
