# Genshin Archive

[English](README.md)

Genshin Archive, Genshin Impact profil vitrinindeki karakterlerin build'lerini kaydeder ve tarihli bir geçmişini tutar. Bu kayıtlara tarayıcından bakabilir ya da bir yapay zeka asistanının okumasına izin verebilirsin. Kendi makinende tek bir Docker konteyneri olarak çalışır.

> [!WARNING]
> `WEB_PASSWORD` ayarlamazsan web arayüzünde giriş yok. Arayüzü açabilen herkes arşivdeki build'lerini görebilir/değiştirebilir/silebilir ve yapay zeka asistanları için token oluşturabilir. Uygulamayı ev ağında tut ya da internete açmadan önce şifre koy.

> [!NOTE]
> Bu proje yapay zeka kodlama asistanlarıyla geliştiriliyor. İşi yazar yönlendiriyor ve her değişikliği gözden geçiriyor.

![Profil özeti](docs/screenshots/profile.webp)

## Neler sunar

UID'ni eklediğinde uygulama oyundaki vitrininde duran karakterleri (en fazla 12) [Enka.Network](https://enka.network) üzerinden okur. Uygulamaya hiçbir şifre vermezsin. HoYoLAB'e giriş yalnızca aşağıda anlatılan isteğe bağlı içe aktarma için gerekir.

Bir karakterin silahı, artifactları, statları, yetenekleri ya da constellation'ı her değiştiğinde uygulama tarihli bir snapshot kaydeder. Vitrinden çıkardığın karakterlerin son snapshot'ı kalır. Böylece karakterleri sırayla vitrine koyarak zamanla bütün kadronu arşivleyebilirsin. Her karakter sayfası snapshot'ları ve aralarında neyin değiştiğini gösterir: seviye, yetenekler, silah, hangi artifactı değiştirdiğin ya da geliştirdiğin.

Bir build'de splash art, silah ve artifact ikonları, ana istatistikler, set bonusları ve her artifactın kritik değeri görünür. "Tüm istatistikler"i açınca oyundaki karakter ayrıntıları ekranında gördüğün listenin tamamı gelir: temel ve bonus olarak ayrılmış Can, Saldırı ve Savunma, iyileştirme, kalkan gücü, BS azaltımı, bütün hasar bonusları ve bütün dirençler.

Gezgin'in her elementi ayrı sayfada durur, çünkü oyunda yetenekler ve constellation'lar her elementte ayrıdır. Silah ve artifactlar ise ortak. Bu yüzden güncel ekipmanını yalnızca son yenilemedeki element gösterir. Diğer elementlerin sayfası son yenilemede hangi elementin olduğunu yazar ve kendi ekipmanının hangi tarihten kaldığını gösterir.

Her profil bir özetle açılır. En üstte oyunda seçtiğin profil resmiyle birlikte oyundaki adın, UID'in, sunucun, Macera ve Dünya Seviyen durur. Altında karakter, silah ve artifact sayıların, etiketlerin ve en son güncellenen karakterler var. Ad, seviye ve resim son yenilemeye göre güncellenir. Listelerin tamamı Karakterler, Silahlar, Artifactlar ve Etiketler sayfalarında.

Karakterlere "ana takım", "build'lenecek" gibi kendi etiketlerini her biri kendi rengiyle verebilir, istediğin karaktere not yazabilirsin. Karakterler sayfası etikete, yıldıza ya da elemente göre süzülür, seviyeye, constellation'a, kritik değerine ya da son güncellemeye göre sıralanır. İsim listelerinde görseli olmayan bir karakter, örneğin oyuna yeni gelmiş biri, listeler güncellenene kadar ortak bir yer tutucu resimle görünür.

Silahlar sayfası karakterlerinin taktığı silahları ve her birinin kimde durduğunu listeler. Orada çanta dahil bütün envanterini görmek için bir GOOD dosyası yükle (aşağıya bak). Sayfa o zaman dosyadaki her kopyayı arıtması, seviyesi ve dosyaya göre kimde olduğuyla listeler. Envanterin değişince yeni bir dosya yükle.

![Silahlar](docs/screenshots/weapons.webp)

Artifactlar sayfası karakterlerinin son snapshot'larında taktığı bütün artifactları ve kimde olduklarını listeler. Nadirliğe, yuvaya, sete, ana stata, karaktere ve parçanın takılı olup olmadığına göre süzebilir, kritik değerine, seviyeye, sete ya da karaktere göre sıralayabilirsin. Başka bir nadirlik ya da hepsini seçmezsen sayfa 5★ parçaları gösterir. Her sayfada 50 parça gösterilir.

Enka ve HoYoLAB yalnızca takılı artifact ve silahları gösterir. Çantanı da görmek istersen Artifactlar ya da Silahlar sayfasından bir GOOD dosyası yükle. [Irminsul](https://github.com/konkers/irminsul), başka envanter tarayıcıları ve Genshin Optimizer (Database → Export) bu dosyayı üretir. Dosyayı bu iki sayfadan hangisine yüklersen yükle, iki envanter de güncellenir. Her yükleme öncekinin yerine geçer. Dosyada yalnızca artifactlar ya da yalnızca silahlar varsa sadece o liste değişir. Asistanın da aynı verileri okuyabilir, GOOD olarak dışa aktardığında da bu veriler dosyaya eklenir. Arşivdeki takılı bir parçayla eşleşen artifact yalnızca bir kez gösterilir. Karakter seviyeleri, yetenekler ve build'ler yine Enka ve HoYoLAB'den gelir. Dosyanın karakter ve malzeme bölümleri okunmaz. Dosya bir karakterin son kaydından yeniyse ve karakterde başka artifactlar gösteriyorsa karakter sayfası hangi yuvaların farklı olduğunu ve karakteri nasıl güncelleyeceğini yazar. Bazı envanter tarayıcıları varsayılan olarak yalnızca 5★ parçaları dışa aktarır (Irminsul da öyle). 4★ parçaları da görmek istersen tarayıcının ayarından bunu değiştir.

Vitrinin ne zaman okunacağına sen karar verirsin: "Vitrinden yenile"ye basarsın ya da profil sayfasından otomatik yenilemeyi açıp ne sıklıkla çalışacağını seçersin. Elle ya da otomatik, her yenileme yalnızca o an vitrinde olan karakterleri okur.

Build'lerini [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/)'a aktarabilir (GOOD formatı) ya da bütün istatistikleriyle JSON olarak indirebilirsin. Yüklediğin GOOD dosyasından hiçbir kayıtta görünmeyen silah ve artifactlar GOOD dosyasına kuşanılmamış olarak girer, böylece Genshin Optimizer onları da kullanabilir. Genshin Optimizer yeni bir karakteri, silahı ya da artifact setini henüz tanımıyorsa dosya onu dışarıda bırakır ve sana söyler, çünkü Optimizer onu reddeder ya da artifactı başka bir set olarak alır. Dışarıda kalan bir karakterin silahı ve artifactları dosyada kuşanılmamış olarak durur. Optimizer eklediğinde bir sonraki dışa aktarmada dosyaya girer.

Arayüz Türkçe ve İngilizce. Tarayıcının dilini izler, sayfanın üstünden değiştirebilirsin. Karakter, silah, set ve istatistik isimleri de seçtiğin dilde gelir.

| Karakter sayfası | Tüm istatistikler |
|---|---|
| ![Karakter sayfası](docs/screenshots/character.webp) | ![Tüm istatistikler](docs/screenshots/all-stats.webp) |

## Ne yapmaz

Genshin Archive karakterleri izler. Enka ve HoYoLAB yalnızca karakterlerinin üstündekini görür; çantan ancak bir GOOD dosyası yüklersen bilinir ve uygulama oradaki bir artifactın daha iyi olup olmadığını söyleyemez. Hasar hesaplayıcısı ya da artifact optimizasyonu da yok. Bunlar için Genshin Optimizer'a aktar.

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
  ghcr.io/lvgvs/genshin-archive:1.4.1
```

### Docker olmadan

Python 3.12 ya da üstüyle:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v1.4.1
DATA_DIR=./data genshin-archive
```

### Güncelleme

İmaj adındaki sürümü değiştir, sonra `docker compose pull && docker compose up -d` çalıştır. Veritabanı güncellemesi gerekiyorsa uygulama bunu ilk açılışta yapar. Geri dönebilmek istersen önce ayarlar sayfasından yedek indir.

## İlk kullanım

1. Oyunda Paimon menüsünü aç, profiline git, Düzenle'yi seç ve Karakter Vitrini'ne en fazla 12 karakter koy.
2. "Karakter Detaylarını Göster"i aç. Kapalıysa uygulama vitrinde hangi karakterlerin durduğunu görür ama build'lerini göremez.
3. Uygulamada UID'ni ekle. Vitrinin hemen okunur.
4. Başka karakterleri de arşivlemek için onları vitrine koy ve "Vitrinden yenile"ye bas. Enka her profili yaklaşık bir dakika tutar, düğme bu süre dolana kadar bekler.
5. Uygulamanın kendi kendine bakmasını istersen profil sayfasında "Otomatik yenileme"yi işaretle ve aralığı ayarla, en az 10 dakika.

## HoYoLAB'den bütün karakterleri içe aktarma (deneysel)

Vitrine 12 karakter sığar. Geri kalanları vitrinde sırayla dolaştırmadan arşivlemek istersen hesabındaki bütün karakterleri HoYoLAB'den bir kez okuyabilirsin: seviye, constellation, yetenekler, silah, artifactlar ve statlar. Bundan sonra karakterler her zamanki gibi, vitrine koyduğunda Enka'dan güncellenir.

> [!WARNING]
> HoYoLAB'in herkese açık bir API'si yok. İçe aktarma, HoYoLAB sitesinin kendi kullandığı adresleri [genshin.py](https://github.com/thesadru/genshin.py) kütüphanesiyle çağırır ve HoYoLAB bunları değiştirdiğinde çalışmayı bırakır. HoYoLAB'in [kullanım koşulları](https://www.hoyolab.com/agreement) (madde 6 c), hizmetlerinin COGNOSPHERE'in önceden verilmiş yazılı izni olmadan indirilemeyeceğini ve kazınamayacağını ("downloaded, scraped") söylüyor. İçe aktarmayı kullanmak senin kararın, risk de sende.

Önce UID eklemen gerekmez.

1. Ana sayfada "Bütün karakterleri HoYoLAB'den al"a bas (Ayarlar'da da var). Sayfa HoYoLAB çerezini tarayıcıdan nasıl kopyalayacağını anlatıyor.
2. Çerezi yapıştır ve "Bağlantıyı dene"ye bas. Sayfa o girişteki Genshin hesaplarını listeler. Birden fazla sunucuda oynuyorsan her sunucunun hesabı ayrı görünür.
3. İstediğin hesapları işaretle ve "Seçilenleri içe aktar"a bas. Her hesap kendi profili olur; profil yoksa açılır. Build'i zaten arşivde olan karaktere yeni snapshot açılmaz. İçe aktarmanın hemen ardından uygulama her profilin vitrinini Enka'dan bir kez okur.

Uygulama çerezi hesaplarını okumak ve seçtiklerini içe aktarmak için kullanır. Başka bir hesabı yeniden yapıştırmadan aktarabilmen için çerez sayfada kalır ama sunucuya ya da tarayıcı depolamasına kaydedilmez. Şifre gibi koru ve yalnızca uygulamaya yapıştır.

Enka'dan farkları:

- HoYoLAB, seviye sınırında (20, 40, 50, 60, 70 ya da 80) duran bir karakterin yükseltilip yükseltilmediğini söylemiyor. Uygulama bunu karakterin temel Can değerini [Project Amber](https://gi.yatta.moe)'ın büyüme tablolarıyla karşılaştırarak bulur. Bulamazsa yükseliş, Enka karakteri gönderene kadar bilinmiyor olarak kalır.
- Enka statları yuvarlamadan gönderir, uygulama gösterirken yuvarlar; HoYoLAB ise yuvarlanmış gönderir ve Can, Saldırı, Savunma bonuslarını düz ve yüzde olarak ayırmaz. Karakter sayfası bu snapshot'larda bunu belirtir. Enka daha sonra aynı build'i gönderdiğinde uygulama yeni snapshot açmadan değerleri Enka'nın tam değerleriyle değiştirir.
- HoYoLAB, Gezgin'in yalnızca şu anki elementini gösterir.

## Konteyner ayarları

Bunları `compose.yaml` içinde ya da `docker run` komutunda `-e` ile verirsin. Geri kalan her şey uygulamanın içinden ayarlanır.

| Ayar | Varsayılan | Ne yapar |
|---|---|---|
| `WEB_PASSWORD` | boş | Giriş sayfasını açar. Bkz. [Web girişi](#web-girişi). |
| `WEB_USER` | `admin` | Bu girişin kullanıcı adı. |
| `TZ` | UTC | Arayüzdeki tarihlerin saat dilimi, örneğin `Europe/Istanbul`. |
| `PUID` / `PGID` | `1000` | Veri klasöründeki dosyaların sahibi olan kullanıcı ve grup. |
| `DATA_DIR` | imajda `/data` | Uygulamanın verilerini tuttuğu yer. |
| `PORT` | `8080` | Konteyner içindeki port. 8780 doluysa bunun yerine port eşlemesinin sol tarafını değiştir. |
| `AUTO_REFRESH_MINUTES` | `60` | Otomatik yenilemeyi ilk açtığında profilin başlangıç aralığı. Her profil için uygulamadan değiştirebilirsin. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Ziyaretçinin IP adresini bildirmesine güvenilen proxy'ler. Bkz. [Web girişi](#web-girişi). |

## Web girişi

`WEB_PASSWORD` ayarlarsan uygulama bir giriş sayfası gösterir. Giriş yaptığın tarayıcıda oturumun 30 gün açık kalır, **Çıkış yap** üst menüde durur. `WEB_USER` ya da `WEB_PASSWORD` değişince bütün tarayıcılarda oturum kapanır.

15 dakika içinde 10 yanlış denemeden sonra o IP adresinden giriş 15 dakika kilitlenir. Dışarıdan bakınca aynı ev ağındaki cihazlar genelde tek bir IP adresini paylaşır, bu yüzden kilit hepsini birden etkiler. Giriş sayfası 5 deneme hakkın kaldığında geri saymaya başlar, kilit seni hazırlıksız yakalamaz. Konteyneri yeniden başlatınca sayaç sıfırlanır. Kendini kilitlersen de içeri bu yolla girersin. Sınır tahmin etmeyi yavaşlatır ama yine de uzun bir şifre seç.

Betikler aynı kullanıcı adı ve şifreyi HTTP Basic ile gönderebilir (`curl -u admin:şifre`). Oradaki yanlış denemeler de aynı sınıra sayılır. Yapay zeka asistanları kendi token'larını kullanır, şifreye ihtiyaçları yok.

Şifreyi unutursan `compose.yaml` dosyandaki `WEB_PASSWORD` satırına bak (ya da `docker run` komutundaki `-e WEB_PASSWORD=` kısmına). Satırı boşaltıp konteyneri yeniden oluşturursan (`docker compose up -d`) giriş kapanır. Yeni bir şifreyi de aynı yoldan koyarsın.

Uygulama bir reverse proxy ya da Cloudflare Tunnel arkasındaysa bütün istekleri proxy'den geliyor sanar. O zaman bir kişinin yanlış denemeleri, sen de dahil herkesi dışarıda bırakır. `FORWARDED_ALLOW_IPS` ayarına proxy'nin IP adresini yaz, uygulama ziyaretçinin adresini proxy'nin gönderdiği `X-Forwarded-For` başlığından okusun. `*` değerini yalnızca uygulamanın portuna proxy'den başka hiçbir şey ulaşamıyorsa kullan. Yoksa herkes bu başlığı taklit edip sınırı aşabilir.

## Yapay zeka asistanı bağlama

MCP destekleyen bir yapay zeka asistanı build'lerini ve geçmişlerini, notlarını, etiketlerini, silah ve artifactlarını okuyabilir, bir profili yenileyebilir, etiketlerini yönetebilir: etiket oluşturur, adını ve rengini değiştirir, siler, karakterlere ekleyip kaldırır. Not düzenleyemez, build verisini değiştiremez. Bir karaktere etiket ekleyip kaldırdığında değişiklik etiketler sayfasındaki kayıtta geri alma düğmesiyle görünür. Etiket oluşturma, düzenleme ve silme kayda geçmez, silinen bir etiket kayıttan geri getirilemez.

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
| `list_profiles` | okuma | Token'ın görebildiği profiller: UID, oyundaki ad, sunucu, Macera ve Dünya Seviyesi, imza, karakter sayısı, son yenileme ve otomatik yenileme. |
| `list_characters` | okuma | Arşivdeki her karakter: seviye, constellation, silah, kritik değeri, etiketler, şu an vitrinde olup olmadığı, vitrinde en son ne zaman görüldüğü ve build'inin en son ne zaman değiştiği. Etikete ve yıldıza göre süzebilir. |
| `get_build` | okuma | Bir karakterin tamamı: yetenekler, silah, bütün istatistikler, yan statları ve her yan statın kaç kez yükseldiğiyle artifactlar, set bonusları, etiketler ve not. Eski bir snapshot'ı da okuyabilir. |
| `get_build_history` | okuma | Bir karakterin bütün snapshot'ları ve aralarında neyin değiştiği. |
| `list_tags` | okuma | Etiketlerin: açıklama, renk ve üyeler. |
| `list_artifacts` | okuma | Karakterlerinin taktığı artifactlar ile GOOD dosyandaki parçalar arasında arama yapar. Yuvaya, sete, ana stata, zorunlu ve işe yarar yan statlara, seviyeye ve parçayı birinin giyip giymediğine göre süzer. Her parçanın işe yarar yan statlarını atış cinsinden sayar ve bu sayıya göre sıralar. Bir karakterin şu anki parçalarıyla karşılaştırabilir. Eşleşen en iyi 50 parçayı toplam sayıyla birlikte verir. Hiç filtre verilmezse set başına sayım döner. |
| `list_weapons` | okuma | Silahların. GOOD yüklemesi varsa çanta dahil her kopya arıtması, seviyesi ve o dosyaya göre kimde olduğuyla. Yoksa karakterlerinin taktığı silahlar ve kimde oldukları. |
| `export_good` | okuma | En son build'lerinden bir GOOD dosyası hazırlar. GOOD yüklemesinden hiçbir kayıtta görünmeyen silah ve artifactlar da dosyaya girer. Dosyada ne olduğunu, neyin dışarıda kaldığını ve dosyayı web arayüzünden indirme bağlantısını döner. |
| `refresh_profile` | yenileme başlatır | Uygulamadan vitrini yeniden okumasını ister. Veriyi uygulama kaydeder, asistan build yazamaz. |
| `tag_character` | etiket değişikliği | Etiketlerinden birini bir ya da birkaç karaktere ekler. Bulunamayan bir isim varsa hiçbir şey değişmez. Kayda geçer, geri alınabilir. |
| `untag_character` | etiket değişikliği | Aynı kuralla bir ya da birkaç karakterden etiketi kaldırır. Kayda geçer, geri alınabilir. |
| `create_tag` | etiket değişikliği | Yeni etiket oluşturur. Ad zorunlu, renk ve açıklama isteğe bağlı. |
| `update_tag` | etiket değişikliği | Etiketin adını, rengini ya da açıklamasını değiştirir. Üyeler aynı kalır. |
| `delete_tag` | etiket değişikliği | Etiketi siler ve bütün karakterlerden kaldırır. Geri alınamaz. Asistana önce sana sorması söylenir. Yanıtta silinen etiketi üyeleriyle birlikte alır, gerekirse yeniden oluşturabilir. |

Bir karakter için hangi yan statların önemli olduğuna asistan karar verir, uygulama yalnızca süzer ve sayar. Xiao'nun kadehini geçmek için hangi kadehe level basabileceğini sorarsan asistan kimsenin giymediği, level basılmamış ve crit yan statlı kadehleri ister, sonra bunları Xiao'nunkiyle karşılaştırır. Geriye yalnızca kalan bütün yükseltmeler bu yan statlara giderse Xiao'nun kadehini geçebilecek parçalar kalır. Tahmin yapılmaz. Sayım parçanın bugünkü değerlerine ve kalan yükseltme sayısına dayanır, bu yüzden GOOD dosyasından gelen parçalar da vitrindekiler gibi değerlendirilir.

Bir isim henüz bilinmiyorsa (örneğin yeni bir güncellemeyle gelen karakter) asistan `#<id>` görür ve öğenin çözülemediği söylenir. Böylece tahmin yürütmek yerine bilmediğini söyleyebilir.

## Yedek ve taşıma

Ayarlar sayfası arşivinin tamamını tek bir yedek dosyası olarak indirir: profiller, snapshot'lar, etiketler, notlar, MCP token'ları ve GOOD yüklemenden okunan artifact ve silahlar. Başka bir makineye geçmek için uygulamayı orada kur, ayarlar sayfasını aç ve dosyayı geri yükle. Görseller ve isim listeleri yedekte yok, uygulama onları yeniden indirir.

Baştan başlamak istersen ayarlar sayfasının en altındaki "Uygulamayı sıfırla"yı kullan. Kaç profil, snapshot, etiket, not, GOOD'dan yüklenen silah ve artifact ve MCP token'ının silineceğini gösterir ve onay ister.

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
- Manekin ya da Manekina için seçtiğin elementi Enka bildirmez. Uygulama elementi HoYoLAB içe aktarmasından öğrenir ve sonraki vitrin yenilemelerinde korur. O zamana kadar karakter sayfasında "? Element" görünür.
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
