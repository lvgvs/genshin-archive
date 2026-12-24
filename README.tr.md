# Genshin Archive

[English](README.md)

Genshin Impact profilinizin vitrinindeki karakter build'lerini kaydeden, tarihli geçmişini tutan ve yapay zekâ asistanlarının bunları MCP üzerinden okumasını sağlayan, kendi sunucunuzda çalışan bir uygulama.

> [!WARNING]
> `WEB_PASSWORD` ayarlanmadıkça web arayüzünde giriş yoktur. Ev ağınızda tutun ya da dışarı açmadan önce bir şifre belirleyin.

> [!NOTE]
> Bu proje yapay zekâ kodlama asistanlarıyla geliştiriliyor. İşi yazar yönlendiriyor ve her değişikliği inceliyor.

![Karakter ızgarası](docs/screenshots/profile.webp)

## Ne yapar

- **Vitrininizi okur.** Bir UID girersiniz, uygulama o oyuncunun oyundaki vitrininde duran karakterleri (en fazla 12) [Enka.Network](https://enka.network) üzerinden çeker. HoYoLAB girişi gerekmez.
- **Geçmişi tutar.** Her yenilemede karakterin silahı, artifact'ları, statları, yetenekleri ve constellation'ı tarihli bir snapshot olarak kaydedilir; ama yalnızca bir şey değiştiyse. Vitrinden çıkardığınız karakterlerin son snapshot'ı kalır. Böylece vitrini değiştirerek zamanla bütün kadronuzu arşivleyebilirsiniz. Karakter sayfası her snapshot'ı ve aralarında neyin değiştiğini listeler (seviye, yetenekler, silah, hangi artifact'ın değiştiği ya da geliştirildiği).
- **Build'leri görselleriyle gösterir.** Splash art, silah ve artifact ikonları, oyundaki stat paneli, set bonusları ve artifact başına kritik değeri. Görseller bir kez indirilip diskte tutulur.
- **Kendi etiketleriniz.** "Ana takım", "build'lenecek" gibi etiketler oluşturur, renk verir ve bir karakteri istediğiniz kadar etikete koyarsınız. Izgarayı etikete ya da elemente göre süzebilir; seviyeye, constellation'a, kritik değerine veya son güncellemeye göre sıralayabilirsiniz. Her karakterin bir de serbest not alanı var.
- **Yapay zekâ asistanları için MCP sunucusu.** Asistan build'leri, geçmişi ve etiketleri okuyabilir, yenilemeyi başlatabilir ve var olan etiketleri ekleyip kaldırabilir. Etiket oluşturamaz ya da silemez, not düzenleyemez, build verisini değiştiremez. Yaptığı her etiket değişikliği etiketler sayfasındaki kayıtta geri alma düğmesiyle birlikte görünür.
- **GOOD dışa aktarma.** Build'lerinizi GOOD formatında indirip [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/)'a aktarabilirsiniz.
- **Türkçe ve İngilizce.** Arayüz tarayıcınızın dilini izler, üstten değiştirilebilir. Karakter, silah ve set isimleri de seçilen dilde gelir.

| Karakter sayfası | Türkçe arayüz |
|---|---|
| ![Karakter sayfası](docs/screenshots/character.webp) | ![Türkçe arayüz](docs/screenshots/character-tr.webp) |

## Ne yapmaz

Genshin Archive envanteri değil, karakterleri takip eder. Enka yalnızca vitrindeki karakterlerin üzerindekileri görür; bu yüzden uygulama çantanızdaki bir artifact'ın daha iyi olup olmadığını söyleyemez. Hasar hesaplayıcı ya da artifact optimizasyonu da yok. Bunlar için GOOD olarak dışa aktarıp Genshin Optimizer'ı kullanın.

## Kurulum

İmaj `ghcr.io/lvgvs/genshin-archive` (linux/amd64 ve linux/arm64). Uygulama konteyner içinde 8080 portunu dinler ve her şeyi `/data` altında tutar.

### ZimaOS

1. App Store'u açın, Custom Install'u, ardından Import'u seçin ve Docker Compose'u işaretleyin.
2. [deploy/zimaos/docker-compose.yml](deploy/zimaos/docker-compose.yml) dosyasını yapıştırın.
3. `CHANGE_ME_long_random_token` yerine kendi token'ınızı yazın (`openssl rand -hex 32`) ya da MCP kapalı kalsın istiyorsanız o satırı silin.
4. Kurun ve `http://<zima-ip>:8780` adresini açın.

Veriler `/DATA/AppData/genshin-archive` altına yazılır.

### Docker

```sh
docker run -d --name genshin-archive -p 8780:8080 \
  -v ./genshin-archive:/data \
  -e MCP_TOKEN="$(openssl rand -hex 32)" \
  --restart unless-stopped \
  ghcr.io/lvgvs/genshin-archive:0.1.0
```

`deploy/zimaos` altındaki Compose dosyası, volume yolunu değiştirdikten sonra `docker compose up -d` ile de çalışır.

### Docker olmadan

Python 3.12 veya üstü:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v0.1.0
DATA_DIR=./data MCP_TOKEN=change-me genshin-archive
```

## İlk kullanım

1. Oyunda Paimon menüsünü açın, profilinize gidin, Düzenle'yi seçin ve Karakter Vitrini'ne en fazla 12 karakter koyun.
2. "Karakter Detaylarını Göster"i açın; yoksa Enka vitrini görür ama build'leri göremez.
3. Uygulamada UID'nizi ekleyin. Vitrin hemen çekilir.
4. Başka karakterleri de arşivlemek için onları vitrine koyup "Vitrinden yenile"ye basın. Enka her profili yaklaşık bir dakika önbellekte tutar; düğme bu süre dolana kadar bekler.

## Ayarlar

| Değişken | Varsayılan | Ne yapar |
|---|---|---|
| `MCP_TOKEN` | yok | `/mcp` adresindeki MCP sunucusunu açar. İstemciler `Authorization: Bearer <token>` göndermelidir. Ayarlanmazsa `/mcp` 503 döner. |
| `WEB_PASSWORD` | yok | Web arayüzü için HTTP Basic girişini açar. |
| `WEB_USER` | `admin` | Bu girişin kullanıcı adı. |
| `DATA_DIR` | imajda `/data` | Veritabanı, oyun verisi ve görsellerin tutulduğu yer. |
| `PORT` | `8080` | Konteyner içindeki port. |
| `PUID` / `PGID` | `1000` | Konteyner root olarak başlar, `/data`'nın sahibini bu kullanıcı ve grup yapar, sonra onlarla çalışır. |
| `TZ` | UTC | Arayüzdeki tarihler için saat dilimi. |
| `META_MAX_AGE_HOURS` | `24` | İsim ve ikon listelerinin ne sıklıkla yeniden indirileceği. |
| `ENKA_USER_AGENT` | `genshin-archive/<sürüm>` | Enka'ya ve diğer kaynaklara gönderilen User-Agent. |

## Yapay zekâ asistanı bağlama

Streamable HTTP destekleyen herhangi bir MCP istemcisini `http://<host>:8780/mcp` adresine yönlendirin ve `Authorization: Bearer <MCP_TOKEN>` başlığını ekleyin. Çoğu istemci şuna benzer bir ayar alır:

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://192.168.1.10:8780/mcp",
      "headers": { "Authorization": "Bearer <MCP_TOKEN>" }
    }
  }
}
```

Arşivde tek profil varsa hiçbir araçta `uid` vermek gerekmez. Karakterler İngilizce ("Hu Tao"), Türkçe ya da `list_characters`'taki anahtarla belirtilebilir.

| Araç | Erişim | Ne döndürür ya da yapar |
|---|---|---|
| `list_profiles` | okuma | Kayıtlı UID'ler: takma ad, Macera Seviyesi, karakter sayısı, son yenileme. |
| `list_characters` | okuma | Arşivdeki her karakter: seviye, constellation, silah, kritik değeri, etiketler, snapshot tarihi ve şu an vitrinde olup olmadığı. İsteğe bağlı etiket süzgeci. |
| `get_build` | okuma | Bir karakterin tamamı: yetenekler (taban ve constellation bonusu), silah, panel statları, yan statlarıyla artifact'lar, set bonusları, etiketler ve not. İsteğe bağlı `snapshot_id` alır. |
| `get_build_history` | okuma | Bir karakterin bütün snapshot'ları ve aralarındaki değişiklikler. |
| `list_tags` | okuma | Etiketler: açıklama, renk ve üyeler. |
| `export_good` | okuma | En son build'ler GOOD JSON olarak, atlananlarla birlikte. |
| `refresh_profile` | çekmeyi başlatır | Uygulamadan vitrini Enka'dan çekmesini ister. Veriyi uygulama yazar; asistan yalnızca başlatır. |
| `tag_character` | etiket yazma | Bir karaktere var olan bir etiketi ekler. Kayda geçer, geri alınabilir. |
| `untag_character` | etiket yazma | Bir karakterden etiketi kaldırır. Kayda geçer, geri alınabilir. |

İki veri kaynağının da henüz tanımadığı bir isim `#<id>` olarak görünür ve araç çıktısında `unresolved` altında listelenir; böylece asistan tahmin yürütmek yerine bilmediğini söyleyebilir.

## Veri ve ağ

Her şey `/data` altında durur: `archive.db` (SQLite), `meta/` (isim ve ikon listeleri) ve `images/`. Her snapshot o karakterin ham Enka verisini de saklar.

Uygulama yalnızca şu adreslere istek gönderir:

- `enka.network`: vitrin verisi ve görseller
- `raw.githubusercontent.com/EnkaNetwork/API-docs`: karakter meta verisi ve isimler
- `gi.yatta.moe` ([Project Amber](https://gi.yatta.moe)): Enka listelerinde henüz olmayan isimler ve görseller; yeni karakterler ve çoğu artifact set ismi gibi

Bir isim iki kaynakta da bulunamazsa uygulama ham ID'yi saklar ve "çözülemedi" olarak işaretler. Ayarlar sayfası bunları listeler; kaynaklar güncellenince kendiliğinden dolarlar.

## Sınırlar

- Yalnızca vitrindeki karakterler okunabilir, aynı anda 12 tane. Enka ve oyun böyle çalışıyor.
- Enka'nın meta verisinden daha yeni bir karakter için yetenek sırası ve constellation yetenek bonusu, Enka güncellenene kadar bilinmez. Sayfa bunu belirtir.
- Statlar Enka'dan gelen oyundaki panel değerleridir. Uygulama bunları yeniden hesaplamaz.
- `/data`'yı yerel diskte tutun. Ağ paylaşımındaki SQLite kilitlenebilir.

## Geliştirme

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check src tests
DATA_DIR=./data python -m genshin_archive
```

Testler `tests/fixtures` altındaki kaydedilmiş, anonimleştirilmiş yanıtlarla çevrimdışı çalışır.

Genshin Archive bir hayran projesidir ve HoYoverse ile bağlantısı yoktur. Genshin Impact ve varlıkları HoYoverse'in ticari markalarıdır.

## Lisans

[MIT](LICENSE)
