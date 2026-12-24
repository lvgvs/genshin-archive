# Genshin Archive

[English](README.md)

Genshin Archive, Genshin Impact profil vitrinindeki karakter build'lerini kaydeder, tarihli geçmişini tutar ve yapay zeka asistanlarının bunları MCP üzerinden okumasını sağlar. Kendi makinende tek bir Docker konteyneri olarak çalışır.

> [!WARNING]
> `WEB_PASSWORD` ayarlamazsan web arayüzünde giriş yok ve arayüzü açabilen herkes MCP token'ı da oluşturabilir. Uygulamayı ev ağında tut ya da dışarı açmadan önce şifre koy.

> [!NOTE]
> Bu proje yapay zeka kodlama asistanlarıyla geliştiriliyor. İşi yazar yönlendiriyor ve her değişikliği inceliyor.

![Karakter ızgarası](docs/screenshots/profile.webp)

## Ne yapar

Bir UID girdiğinde uygulama, o oyuncunun oyundaki vitrininde duran karakterleri (en fazla 12) [Enka.Network](https://enka.network) üzerinden okur. HoYoLAB girişi gerekmez.

Her yenilemede karakterin silahı, artifact'ları, statları, yetenekleri ve constellation'ı değiştiyse tarihli bir snapshot kaydedilir. Vitrinden çıkardığın karakterlerin son snapshot'ı kalır. Böylece vitrine sırayla başka karakterler koyup zamanla bütün kadronu arşivleyebilirsin. Karakter sayfası her snapshot'ı ve aralarında neyin değiştiğini gösterir: seviye, yetenekler, silah ve hangi artifact'ın değişip hangisinin geliştirildiği.

Gezgin her element için ayrı kayıt olarak tutulur, çünkü oyunda yetenekler ve constellation'lar her elementte ayrıdır. Silah ve artifact'lar ise ortak. Bu yüzden ekipman yalnızca Gezgin'in en son kaydındaki elementte güncel. Diğer elementlerin sayfası en son kayıttaki elementi yazar ve kendi ekipmanının hangi tarihten kaldığını gösterir.

Yenileme elle yapılır. İstersen profil sayfasından o profil için otomatik yenilemeyi açıp aralığını ayarlayabilirsin (en az 10 dakika). Yeni profiller `AUTO_REFRESH_MINUTES` değeriyle başlar, varsayılanı 60.

Build'ler splash art, silah ve artifact ikonları, ana istatistikler, set bonusları ve her artifact'ın kritik değeriyle görünür. Altındaki "Tüm istatistikler" bölümü Enka'nın bildirdiği her istatistiği listeler: temel ve bonus olarak ayrılmış Can, Saldırı ve Savunma, ayrıca iyileştirme, kalkan gücü, BS azaltımı, bütün hasar bonusları ve bütün dirençler. Görseller bir kez indirilip diskte tutulur.

Etiketleri sen tanımlarsın: "ana takım", "build'lenecek" gibi, her biri kendi rengiyle. Bir karaktere istediğin kadar etiket verebilirsin. Izgara etikete ya da elemente göre süzülür, seviyeye, constellation'a, kritik değerine ya da son güncellemeye göre sıralanır. Her karakterin bir de serbest not alanı var.

Silahlar sayfası arşivdeki karakterlerin taktığı bütün silahları, kaç tane olduklarını ve kimde durduklarını listeler.

MCP sunucusu sayesinde bir yapay zeka asistanı build'leri, geçmişi ve etiketleri okuyabilir, yenilemeyi başlatabilir, var olan etiketleri karakterlere ekleyip kaldırabilir. Etiket oluşturamaz ya da silemez, not düzenleyemez, build verisini değiştiremez. Yaptığı her etiket değişikliği etiketler sayfasındaki kayıtta geri alma düğmesiyle görünür.

Build'leri GOOD formatında dışa aktarıp [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/)'a yükleyebilir ya da her karakterin tüm istatistikleriyle JSON olarak indirebilirsin. GOOD dosyası Genshin Optimizer'ın kendi anahtar listeleriyle karşılaştırılır. Optimizer'ın henüz tanımadığı karakter, silah ya da artifact seti dosyaya konmaz ve listelenir, çünkü Optimizer onu reddeder ya da artifact'ı başka bir set olarak alır.

Arayüz Türkçe ve İngilizce. Tarayıcının dilini izler, sayfanın üstünden değiştirebilirsin. Karakter, silah, set ve istatistik isimleri de seçtiğin dilde gelir.

| Karakter sayfası | Türkçe arayüz |
|---|---|
| ![Karakter sayfası](docs/screenshots/character.webp) | ![Türkçe arayüz](docs/screenshots/character-tr.webp) |

## Ne yapmaz

Genshin Archive envanteri değil, karakterleri takip eder. Enka yalnızca vitrindeki karakterlerin üzerindekini görür. Bu yüzden uygulama çantandaki bir artifact'ın daha iyi olup olmadığını söyleyemez. Hasar hesaplayıcı ya da artifact optimizasyonu da yok. Bunlar için GOOD olarak dışa aktarıp Genshin Optimizer'ı kullan.

## Kurulum

İmaj linux/amd64 ve linux/arm64 için `ghcr.io/lvgvs/genshin-archive`. Uygulama konteyner içinde 8080 portunu dinler ve her şeyi `/data` altında tutar.

### Docker Compose

[compose.yaml](compose.yaml) dosyasını indir ve çalıştır:

```sh
docker compose up -d
```

`http://localhost:8780` adresini aç. Veriler dosyanın yanındaki `./data` klasörüne yazılır.

ZimaOS ya da CasaOS kullanıyorsan aynı dosyayı Custom Install → Import → Docker Compose ekranına yapıştırabilirsin. Veriler diğer uygulamalarınla aynı yerde dursun diye volume'u `/DATA/AppData/genshin-archive:/data` yap.

### docker run

```sh
docker run -d --name genshin-archive -p 8780:8080 \
  -v ./genshin-archive:/data \
  --restart unless-stopped \
  ghcr.io/lvgvs/genshin-archive:0.2.0
```

### Docker olmadan

Python 3.12 ya da üstüyle:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v0.2.0
DATA_DIR=./data genshin-archive
```

## İlk kullanım

1. Oyunda Paimon menüsünü aç, profiline git, Düzenle'yi seç ve Karakter Vitrini'ne en fazla 12 karakter koy.
2. "Karakter Detaylarını Göster"i aç. Kapalıysa Enka vitrini görür ama build'leri göremez.
3. Uygulamada UID'ni ekle. Vitrin hemen çekilir.
4. Başka karakterleri de arşivlemek için onları vitrine koyup "Vitrinden yenile"ye bas. Enka her profili yaklaşık bir dakika önbellekte tutar. Bu süre dolana kadar düğme pasif kalır.

## Ayarlar

| Değişken | Varsayılan | Ne yapar |
|---|---|---|
| `WEB_PASSWORD` | yok | Web arayüzü için HTTP Basic girişini açar. |
| `WEB_USER` | `admin` | Bu girişin kullanıcı adı. |
| `DATA_DIR` | imajda `/data` | Veritabanının, oyun verisinin ve görsellerin durduğu yer. |
| `PORT` | `8080` | Konteyner içindeki port. |
| `PUID` / `PGID` | `1000` | Konteyner root olarak başlar, `/data`'yı bu kullanıcıya ve gruba verir, sonra onlarla çalışır. |
| `TZ` | UTC | Arayüzdeki tarihlerin saat dilimi. |
| `META_MAX_AGE_HOURS` | `24` | İsim ve ikon listelerinin kaç saatte bir yeniden indirileceği. |
| `ENKA_USER_AGENT` | `genshin-archive/<sürüm>` | Enka'ya ve diğer kaynaklara gönderilen User-Agent. |
| `AUTO_REFRESH_MINUTES` | `60` | Kendi aralığı ayarlanmamış profillerin otomatik yenileme aralığı. En az 10. |

## Yapay zeka asistanı bağlama

Bir token oluşturana kadar MCP kapalıdır. Ayarlar sayfasındaki MCP erişimi bölümünde token'a bir ad ver ve görebileceği profilleri işaretle. Token yalnızca bir kez gösterilir, o anda kopyala. Sonradan profilleri işaretleyip kaldırabilir, token'ı yenileyebilir (eskisi hemen çalışmaz hale gelir) ya da silebilirsin. Sonradan eklediğin profiller mevcut token'lara verilmez.

![Ayarlar sayfasındaki MCP token'ları](docs/screenshots/settings-mcp.webp)

Sonra Streamable HTTP destekleyen bir MCP istemcisini `Authorization: Bearer <token>` başlığıyla `http://<host>:8780/mcp` adresine yönlendir. Çoğu istemci şuna benzer bir ayar alır:

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://192.168.1.10:8780/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

Her araç isteğe bağlı bir `profile` alır: UID ya da oyundaki ad. Token tek profil görüyorsa verilmesi gerekmez. Birden fazla profil varsa asistan her profilin UID'sini, adını, Macera Seviyesi'ni ve karakter sayısını alır ve hangisini kastettiğini sana sorabilir. İki profil aynı adı taşıyorsa UID'yi kullanır, onları bu bilgilerle ayırt eder. Karakteri İngilizce ("Hu Tao"), Türkçe ya da `list_characters`'taki anahtarla belirtebilirsin. Gezgin elementiyle birlikte anılır, örneğin "Traveler (Anemo)". Yalnızca "Traveler" yazarsan en son kayıttaki element seçilir.

| Araç | Erişim | Ne döndürür ya da yapar |
|---|---|---|
| `list_profiles` | okuma | Bu token'ın görebildiği profiller: UID, oyundaki ad, Macera Seviyesi, karakter sayısı, son yenileme ve otomatik yenileme. |
| `list_characters` | okuma | Arşivdeki her karakter: seviye, constellation, silah, kritik değeri, etiketler, şu an vitrinde olup olmadığı, vitrinde en son ne zaman görüldüğü ve build'inin en son ne zaman değiştiği. İsteğe bağlı etiket süzgeci. |
| `get_build` | okuma | Bir karakterin tamamı: yetenekler (taban ve constellation bonusu), silah, Enka'nın bildirdiği bütün istatistikler, yan statlarıyla artifact'lar, set bonusları, etiketler ve not. İsteğe bağlı `snapshot_id`. |
| `get_build_history` | okuma | Bir karakterin bütün snapshot'ları ve aralarındaki değişiklikler. |
| `list_tags` | okuma | Etiketler: açıklama, renk ve üyeler. |
| `list_weapons` | okuma | Arşivdeki karakterlerin silahları: kaç tane oldukları, kimde durdukları, seviye ve arıtma. |
| `export_good` | okuma | En son build'ler GOOD JSON olarak, atlananların listesiyle. |
| `refresh_profile` | çekmeyi başlatır | Uygulamadan vitrini Enka'dan çekmesini ister. Veriyi uygulama yazar, asistan yalnızca çekmeyi başlatır. |
| `tag_character` | etiket yazma | Bir karaktere var olan bir etiketi ekler. Kayda geçer, geri alınabilir. |
| `untag_character` | etiket yazma | Bir karakterden etiketi kaldırır. Kayda geçer, geri alınabilir. |

İki veri kaynağının da henüz tanımadığı bir isim `#<id>` olarak görünür ve araç çıktısında `unresolved` altında listelenir. Böylece asistan o öğeyi bilmediğini söyleyebilir.

## Veri ve ağ

Her şey `/data` altında durur: `archive.db` (SQLite), `meta/` (isim ve ikon listeleri) ve `images/`. Her snapshot o karakterin ham Enka verisini de saklar.

Ayarlar sayfasından veritabanını tek bir yedek dosyası olarak indirip sonra geri yükleyebilirsin, örneğin başka bir makineye taşınırken. Görseller ve isim listeleri yedekte yok, uygulama onları yeniden indirir.

Uygulama yalnızca şu adreslere istek gönderir:

- Vitrin verisi ve görseller için `enka.network`
- Karakter meta verisi ve isimler için `raw.githubusercontent.com/EnkaNetwork/API-docs`
- Enka listelerinde olmayan isimler ve görseller için `gi.yatta.moe` ([Project Amber](https://gi.yatta.moe)). Yeni karakterler ve çoğu artifact set ismi buradan gelir.
- GOOD dosyasını kontrol etmek için Genshin Optimizer'ın anahtar listeleri: `raw.githubusercontent.com/frzyc/genshin-optimizer`

İki kaynakta da isim yoksa uygulama ham ID'yi saklar ve "çözülemedi" diye işaretler. Ayarlar sayfası bunları listeler. Kaynaklar güncellenince isimler kendiliğinden dolar.

## Sınırlar

- Yalnızca vitrindeki karakterler okunabilir, aynı anda 12 tane. Enka ve oyun böyle çalışıyor.
- Enka'nın meta verisinden yeni bir karakterde yetenek sırası ve constellation yetenek bonusu Enka güncellenene kadar bilinmez. Karakter sayfası bunu belirtir.
- İstatistikler Enka'nın bildirdiği oyun içi değerler. Uygulama bunları yeniden hesaplamaz. Enka'nın göndermediği bir istatistik 0 olarak görünür.
- `/data`'yı yerel diskte tut. Ağ paylaşımındaki SQLite kilitlenebilir.

## Geliştirme

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check src tests
DATA_DIR=./data python -m genshin_archive
```

Testler `tests/fixtures` altındaki kaydedilmiş, anonimleştirilmiş yanıtlarla çevrimdışı çalışır. Ayrıca İngilizce ve Türkçe arayüz dosyalarında anahtarların ve yer tutucuların, iki README'de de başlıkların, tabloların ve kod bloklarının aynı olduğunu kontrol eder. `tests/test_good.py` GOOD dosyasını Genshin Optimizer'ın içe aktarma kurallarına göre denetler. Haftalık bir iş akışı `scripts/check_good_keys.py` betiğini çalıştırır: bilinen her karakter, silah ve set için üretilen anahtarı Optimizer'ın listeleriyle karşılaştırır, yazım farkı varsa hata verir.

Genshin Archive bir hayran projesi. HoYoverse ile bağlantısı yok. Genshin Impact ve varlıkları HoYoverse'in ticari markası.

## Lisans

[MIT](LICENSE)
