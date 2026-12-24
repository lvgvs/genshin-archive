# Genshin Archive

[English](README.md)

Genshin Archive, Genshin Impact profil vitrinindeki karakterlerin build'lerini kaydeder ve tarihli bir geçmişini tutar. Bu kayıtlara tarayıcından bakabilir ya da bir yapay zeka asistanının okumasına izin verebilirsin. Kendi makinende tek bir Docker konteyneri olarak çalışır.

> [!WARNING]
> `WEB_PASSWORD` ayarlamazsan web arayüzünde giriş yok. Arayüzü açabilen herkes build'lerini görebilir ve yapay zeka asistanları için token oluşturabilir. Uygulamayı ev ağında tut ya da internete açmadan önce şifre koy.

> [!NOTE]
> Bu proje yapay zeka kodlama asistanlarıyla geliştiriliyor. İşi yazar yönlendiriyor ve her değişikliği gözden geçiriyor.

![Karakter ızgarası](docs/screenshots/profile.webp)

## Neler sunar

UID'ni eklediğinde uygulama oyundaki vitrininde duran karakterleri (en fazla 12) [Enka.Network](https://enka.network) üzerinden okur. Uygulamaya hiçbir şifre vermezsin. HoYoLAB'e giriş yalnızca aşağıda anlatılan isteğe bağlı içe aktarma için gerekir.

Bir karakterin silahı, artifact'ları, statları, yetenekleri ya da constellation'ı her değiştiğinde uygulama tarihli bir snapshot kaydeder. Vitrinden çıkardığın karakterlerin son snapshot'ı kalır. Böylece karakterleri sırayla vitrine koyarak zamanla bütün kadronu arşivleyebilirsin. Her karakter sayfası snapshot'ları ve aralarında neyin değiştiğini gösterir: seviye, yetenekler, silah, hangi artifact'ı değiştirdiğin ya da geliştirdiğin.

Bir build'de splash art, silah ve artifact ikonları, ana istatistikler, set bonusları ve her artifact'ın kritik değeri görünür. "Tüm istatistikler"i açınca oyundaki karakter ayrıntıları ekranında gördüğün listenin tamamı gelir: temel ve bonus olarak ayrılmış Can, Saldırı ve Savunma, iyileştirme, kalkan gücü, BS azaltımı, bütün hasar bonusları ve bütün dirençler.

Gezgin'in her elementi ayrı sayfada durur, çünkü oyunda yetenekler ve constellation'lar her elementte ayrıdır. Silah ve artifact'lar ise ortak. Bu yüzden güncel ekipmanını yalnızca son yenilemedeki element gösterir. Diğer elementlerin sayfası son yenilemede hangi elementin olduğunu yazar ve kendi ekipmanının hangi tarihten kaldığını gösterir.

Karakterlere "ana takım", "build'lenecek" gibi kendi etiketlerini her biri kendi rengiyle verebilir, istediğin karaktere not yazabilirsin. Izgara etikete ya da elemente göre süzülür, seviyeye, constellation'a, kritik değerine ya da son güncellemeye göre sıralanır.

Silahlar sayfası karakterlerinin taktığı silahları ve her birinin kimde durduğunu listeler. Çantandaki silahların da orada görünmesini istersen silah envanterini elle tutabilirsin: önce karakterlerinin taktığı silahlar eklenir, geri kalanları oyundaki bütün silahların listesinden (ikonlarıyla) seçer, arıtma ve seviyeyi girersin. Uygulama karakterlerinin taktığı silahları son kayıtlarına göre kopyalarınla eşleştirir. Bir karakter, envanterinde hiç kopyası olmayan bir silahla görünürse silah kendiliğinden eklenir. O silahın bir kopyası zaten varsa uygulama tahmin etmez, hangisi olduğunu sorar; çünkü diğer karakterin kaydı bir silah değişikliğinden eski olabilir. Yanlış karaktere eşleşen bir kopyanın bağını kaldırabilirsin. Bir karakterin son kaydı silah değişikliğinden eskiyse karakterin o silahı artık taşımadığını işaretleyebilirsin; bu işaret karakter vitrinde yeniden görünene kadar geçerli.

![Silah envanteri](docs/screenshots/weapons.webp)

Artifact'lar sayfası karakterlerinin son snapshot'larında taktığı bütün artifact'ları ve kimde olduklarını listeler. Yuvaya, sete ve ana stata göre süzebilir, kritik değerine, seviyeye, sete ya da karaktere göre sıralayabilirsin. Enka ve HoYoLAB yalnızca takılı artifact'ları gösterir. Çantanı da görmek istersen o sayfadan bir GOOD dosyası yükle; bir envanter tarayıcısından ya da Genshin Optimizer'dan (Database → Export) alabilirsin. Uygulama dosyadan yalnızca artifact'ları okur, takılı bir parçayla eşleşen parçayı bir kez gösterir ve her yüklemede öncekinin yerine yenisini koyar. Elle artifact ekleme formu yok.

Vitrinin ne zaman okunacağına sen karar verirsin: "Vitrinden yenile"ye basarsın ya da profil sayfasından otomatik yenilemeyi açıp ne sıklıkla çalışacağını seçersin.

Build'lerini [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/)'a aktarabilir (GOOD formatı) ya da bütün istatistikleriyle JSON olarak indirebilirsin. Envanterindeki, hiçbir karakterin taşımadığı silahlar ve yüklediğin GOOD dosyasından hiçbir kayıtta görünmeyen artifact'lar GOOD dosyasına kuşanılmamış olarak girer, böylece Genshin Optimizer onları da kullanabilir. Genshin Optimizer yeni bir karakteri, silahı ya da artifact setini henüz tanımıyorsa dosya onu dışarıda bırakır ve sana söyler, çünkü Optimizer onu reddeder ya da artifact'ı başka bir set olarak alır. Optimizer eklediğinde bir sonraki dışa aktarmada dosyaya girer.

Arayüz Türkçe ve İngilizce. Tarayıcının dilini izler, sayfanın üstünden değiştirebilirsin. Karakter, silah, set ve istatistik isimleri de seçtiğin dilde gelir.

| Karakter sayfası | Tüm istatistikler |
|---|---|
| ![Karakter sayfası](docs/screenshots/character.webp) | ![Tüm istatistikler](docs/screenshots/all-stats.webp) |

## Ne yapmaz

Genshin Archive karakterleri izler. Enka ve HoYoLAB yalnızca karakterlerinin üstündekini görür; çantan ancak bir GOOD dosyası yüklersen bilinir ve uygulama oradaki bir artifact'ın daha iyi olup olmadığını söyleyemez. Hasar hesaplayıcısı ya da artifact optimizasyonu da yok. Bunlar için Genshin Optimizer'a aktar.

## Kurulum

Docker gerekir. İmaj `ghcr.io/lvgvs/genshin-archive`, linux/amd64 ve linux/arm64 üzerinde çalışır.

### Docker Compose

[compose.yaml](compose.yaml) dosyasını indir ve çalıştır:

```sh
docker compose up -d
```

`http://localhost:8780` adresini aç. Verilerin dosyanın yanındaki `data` klasörüne yazılır.

ZimaOS ya da CasaOS kullanıyorsan aynı dosyayı Custom Install → Import → Docker Compose ekranına yapıştır. Veriler diğer uygulamalarınla aynı yerde dursun diye volume'u `/DATA/AppData/genshin-archive:/data` yap.

### docker run

```sh
docker run -d --name genshin-archive -p 8780:8080 \
  -v ./genshin-archive:/data \
  --restart unless-stopped \
  ghcr.io/lvgvs/genshin-archive:1.0.2
```

### Docker olmadan

Python 3.12 ya da üstüyle:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v1.0.2
DATA_DIR=./data genshin-archive
```

### Güncelleme

İmaj adındaki sürümü değiştir, sonra `docker compose pull && docker compose up -d` çalıştır. Arşivin ilk açılışta yeni sürüme dönüştürülür. Geri dönebilmek istersen önce ayarlar sayfasından yedek indir.

## İlk kullanım

1. Oyunda Paimon menüsünü aç, profiline git, Düzenle'yi seç ve Karakter Vitrini'ne en fazla 12 karakter koy.
2. "Karakter Detaylarını Göster"i aç. Kapalıysa uygulama vitrinde hangi karakterlerin durduğunu görür ama build'lerini göremez.
3. Uygulamada UID'ni ekle. Vitrinin hemen okunur.
4. Başka karakterleri de arşivlemek için onları vitrine koy ve "Vitrinden yenile"ye bas. Enka her profili yaklaşık bir dakika tutar, düğme bu süre dolana kadar bekler.
5. Uygulamanın kendi kendine bakmasını istersen profil sayfasında "Otomatik yenileme"yi işaretle ve aralığı ayarla, en az 10 dakika.

## HoYoLAB'den bütün karakterleri içe aktarma (deneysel)

Vitrine 12 karakter sığar. Geri kalanları vitrinde sırayla dolaştırmadan arşivlemek istersen hesabındaki bütün karakterleri HoYoLAB'den bir kez okuyabilirsin: seviye, constellation, yetenekler, silah, artifact'lar ve statlar. Bundan sonra karakterler her zamanki gibi, vitrine koyduğunda Enka'dan güncellenir.

> [!WARNING]
> HoYoLAB'in herkese açık bir API'si yok. İçe aktarma, HoYoLAB sitesinin kendi kullandığı adresleri [genshin.py](https://github.com/thesadru/genshin.py) kütüphanesiyle çağırır ve HoYoLAB bunları değiştirdiğinde çalışmayı bırakır. HoYoLAB'in [kullanım koşulları](https://www.hoyolab.com/agreement) (madde 6 c), hizmetlerinin COGNOSPHERE'in önceden verilmiş yazılı izni olmadan indirilemeyeceğini ve kazınamayacağını ("downloaded, scraped") söylüyor. İçe aktarmayı kullanmak senin kararın, risk de sende.

Önce UID eklemen gerekmez.

1. Ana sayfada "Bütün karakterleri HoYoLAB'den al"a bas (Ayarlar'da da var). Sayfa HoYoLAB çerezini tarayıcıdan nasıl kopyalayacağını anlatıyor.
2. Çerezi yapıştır ve "Bağlantıyı dene"ye bas. Sayfa o girişteki Genshin hesaplarını listeler. Birden fazla sunucuda oynuyorsan her sunucunun hesabı ayrı görünür.
3. İstediğin hesapları işaretle ve "Seçilenleri içe aktar"a bas. Her hesap kendi profili olur; profil yoksa açılır. Build'i zaten arşivde olan karaktere yeni snapshot açılmaz. İçe aktarmanın hemen ardından uygulama her profilin vitrinini Enka'dan bir kez okur.

Çerez yalnızca o istekte kullanılır, hiçbir yere kaydedilmez. Çerezi ele geçiren biri HoYoLAB'den çıkış yapana kadar hesabını kullanabilir, bu yüzden onu yalnızca uygulamaya yapıştır.

Enka'dan farkları:

- HoYoLAB, seviye sınırında (20, 40, 50, 60, 70 ya da 80) duran bir karakterin yükseltilip yükseltilmediğini söylemiyor. Uygulama bunu karakterin temel Can değerini [Project Amber](https://gi.yatta.moe)'ın büyüme tablolarıyla karşılaştırarak bulur. Bulamazsa yükseliş, Enka karakteri gönderene kadar bilinmiyor olarak kalır.
- Enka statları yuvarlamadan gönderir, uygulama gösterirken yuvarlar; HoYoLAB ise yuvarlanmış gönderir ve Can, Saldırı, Savunma bonuslarını düz ve yüzde olarak ayırmaz. Karakter sayfası bu snapshot'larda bunu belirtir. Enka daha sonra aynı build'i gönderdiğinde uygulama yeni snapshot açmadan değerleri Enka'nın tam değerleriyle değiştirir.
- HoYoLAB, Gezgin'in yalnızca şu anki elementini gösterir.

## Konteyner ayarları

Bunları `compose.yaml` içinde ya da `docker run` komutunda `-e` ile verirsin. Geri kalan her şey uygulamanın içinden ayarlanır.

| Ayar | Varsayılan | Ne yapar |
|---|---|---|
| `WEB_PASSWORD` | boş | Web arayüzünü göstermeden önce kullanıcı adı ve şifre sorar. |
| `WEB_USER` | `admin` | Bu girişin kullanıcı adı. |
| `TZ` | UTC | Arayüzdeki tarihlerin saat dilimi, örneğin `Europe/Istanbul`. |
| `PUID` / `PGID` | `1000` | Veri klasöründeki dosyaların sahibi olan kullanıcı ve grup. |
| `DATA_DIR` | imajda `/data` | Uygulamanın verilerini tuttuğu yer. |
| `PORT` | `8080` | Konteyner içindeki port. 8780 doluysa bunun yerine port eşlemesinin sol tarafını değiştir. |
| `AUTO_REFRESH_MINUTES` | `60` | Otomatik yenilemeyi ilk açtığında profilin başlangıç aralığı. Her profil için uygulamadan değiştirebilirsin. |

## Yapay zeka asistanı bağlama

MCP destekleyen bir yapay zeka asistanı build'lerini, geçmişini ve etiketlerini okuyabilir, bir profili yenileyebilir, oluşturduğun etiketleri karakterlere ekleyip kaldırabilir. Etiket oluşturamaz ya da silemez, not düzenleyemez, build verisini değiştiremez. Yaptığı her etiket değişikliği etiketler sayfasındaki kayıtta geri alma düğmesiyle görünür.

1. Ayarlar sayfasını aç ve MCP erişimi bölümüne git.
2. Yeni token'a bir ad ver, asistanın görebileceği profilleri işaretle ve oluştur.
3. Token'ı kopyala. Yalnızca bir kez gösterilir.
4. Sunucuyu asistanına `http://<host>:8780/mcp` adresi ve `Authorization: Bearer <token>` başlığıyla ekle. Çoğu asistan şuna benzer bir ayar alır:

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

![Ayarlar sayfasındaki MCP token'ları](docs/screenshots/settings-mcp.webp)

Sonradan bu bölüme dönüp token'ın hangi profilleri göreceğini değiştirebilir, sızdıysa yenileyebilir (eskisi hemen çalışmaz hale gelir) ya da silebilirsin. Sonradan eklediğin bir profil, sen işaretleyene kadar mevcut token'lara verilmez.

Token tek profil görüyorsa asistan sormadan onu kullanır. Birden fazla profil görüyorsa profili oyundaki adıyla ya da UID'siyle söyleyebilirsin. Hangisini kastettiğin belli değilse, örneğin aynı adı taşıyan iki hesap varsa, asistan her profilin UID'sini, adını, Macera Seviyesi'ni ve karakter sayısını alır ve sana sorabilir. Karakterleri İngilizce ("Hu Tao") ya da Türkçe adıyla anabilirsin. Gezgin elementiyle birlikte anılır, örneğin "Traveler (Anemo)". Yalnızca "Traveler" dersen son yenilemedeki element anlaşılır.

Asistan şu araçları kullanır:

| Araç | Erişim | Ne yapar |
|---|---|---|
| `list_profiles` | okuma | Token'ın görebildiği profiller: UID, oyundaki ad, sunucu, Macera Seviyesi, karakter sayısı, son yenileme ve otomatik yenileme. |
| `list_characters` | okuma | Arşivdeki her karakter: seviye, constellation, silah, kritik değeri, etiketler, şu an vitrinde olup olmadığı, vitrinde en son ne zaman görüldüğü ve build'inin en son ne zaman değiştiği. Silah envanteri elle tutuluyorsa karakterin silahının bir kopyayla eşleşip eşleşmediği de. Etikete göre süzebilir. |
| `get_build` | okuma | Bir karakterin tamamı: yetenekler, silah, bütün istatistikler, yan statları ve her yan statın kaç kez yükseldiğiyle artifact'lar, set bonusları, etiketler ve not. Eski bir snapshot'ı da okuyabilir. |
| `get_build_history` | okuma | Bir karakterin bütün snapshot'ları ve aralarında neyin değiştiği. |
| `list_tags` | okuma | Etiketlerin: açıklama, renk ve üyeler. |
| `list_artifacts` | okuma | Karakterlerinin taktığı artifact'lar; her biri kimde olduğu ve her substatın kaç kez yükseldiğiyle. Yüklediğin GOOD dosyasından hiçbir kayıtta görünmeyen parçalar da gelir. Yuvaya, sete ve ana stata göre süzebilir. |
| `list_weapons` | okuma | Silahların. Elle tutulan envanter varsa her kopya arıtması, seviyesi ve kimde olduğuyla, ayrıca henüz eşleşmemiş silahlar ve silahını artık taşımıyor olarak işaretlenen karakterler. Yoksa karakterlerinin taktığı silahlar ve kimde oldukları. |
| `export_good` | okuma | En son build'ler GOOD formatında; kuşanılmamış silahlar ve GOOD'dan yüklenen artifact'lar da içinde, dışarıda kalanların listesiyle. |
| `refresh_profile` | yenileme başlatır | Uygulamadan vitrini yeniden okumasını ister. Veriyi uygulama kaydeder, asistan build yazamaz. |
| `tag_character` | etiket değişikliği | Etiketlerinden birini bir karaktere ekler. Kayda geçer, geri alınabilir. |
| `untag_character` | etiket değişikliği | Bir karakterden etiketi kaldırır. Kayda geçer, geri alınabilir. |

Bir isim henüz bilinmiyorsa (örneğin yeni bir güncellemeyle gelen karakter) asistan `#<id>` görür ve öğenin çözülemediği söylenir. Böylece tahmin yürütmek yerine bilmediğini söyleyebilir.

## Yedek ve taşıma

Ayarlar sayfası arşivinin tamamını tek bir yedek dosyası olarak indirir: profiller, snapshot'lar, etiketler, notlar, silah envanterin ve GOOD dosyasından yüklediğin artifact'lar. Başka bir makineye geçmek için uygulamayı orada kur, ayarlar sayfasını aç ve dosyayı geri yükle. Görseller ve isim listeleri yedekte yok, uygulama onları yeniden indirir.

Baştan başlamak istersen ayarlar sayfasının en altındaki "Uygulamayı sıfırla"yı kullan. Kaç profil, snapshot, etiket, not, envanter silahı, GOOD'dan yüklenen artifact ve MCP token'ının silineceğini gösterir ve onay ister.

## Veriler ve ağ

Her şey makinendeki veri klasöründe kalır. Her snapshot o karakterin ham Enka ya da HoYoLAB verisini de saklar.

Uygulama yalnızca şu sitelere bağlanır:

- Vitrinin ve görseller için `enka.network`
- Karakter verisi ve isimler için `raw.githubusercontent.com/EnkaNetwork/API-docs`
- Enka'da henüz olmayan isimler ve görseller için `gi.yatta.moe` ([Project Amber](https://gi.yatta.moe)). Yeni karakterler ve çoğu artifact set ismi buradan gelir.
- Dışa aktarmayı kontrol etmek için Genshin Optimizer'ın listeleri: `raw.githubusercontent.com/frzyc/genshin-optimizer`
- HoYoLAB (`*.hoyolab.com`), yalnızca bir çerezi denediğinde ya da HoYoLAB içe aktarmasını çalıştırdığında

Bir ismi henüz hiçbir kaynak bilmiyorsa uygulama ham ID'yi gösterir ve ayarlar sayfasında listeler. Kaynaklar güncellenince isim kendiliğinden gelir.

## Sınırlar

- Enka yalnızca vitrindeki karakterleri okur, bir seferde 12 tane. HoYoLAB içe aktarması hepsini bir kez okur ama haber vermeden bozulabilir.
- Enka'nın verisinden yeni bir karakterde yetenek sırası ve constellation'dan gelen yetenek bonusu Enka güncellenene kadar bilinmez. Karakter sayfası bunu belirtir.
- İstatistikler oyundaki karakter ayrıntıları ekranının değerleri. Yalnızca savaşta geçerli olan etkiler dahil değil, uygulama da hiçbir şeyi yeniden hesaplamaz. Oyunun sıfır bildirdiği bir istatistik 0 görünür.
- Veri klasörünü yerel bir diskte tut. Veritabanı ağ paylaşımında kilitlenebilir.

## Geliştirme

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check src tests
DATA_DIR=./data python -m genshin_archive
```

Testler `tests/fixtures` altındaki kaydedilmiş, anonimleştirilmiş yanıtlarla çevrimdışı çalışır. İngilizce ve Türkçe arayüz dosyalarının ve README'lerin birbirini izlediğini, GOOD dosyasının da Genshin Optimizer'ın içe aktarma kurallarına uyduğunu kontrol ederler. Haftalık bir iş akışı bilinen her karakter, silah ve set için üretilen anahtarları Optimizer'ın güncel listeleriyle karşılaştırır.

Genshin Archive bir hayran projesidir, HoYoverse ile bağlantısı yoktur. Genshin Impact ve ona ait içerikler HoYoverse'in ticari markalarıdır.

## Lisans

[MIT](LICENSE)
