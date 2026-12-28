# Genshin Archive

[English](README.md)

> [!NOTE]
> Bu proje yapay zeka kodlama asistanlarıyla geliştiriliyor. İşi yazar yönlendiriyor ve her değişikliği gözden geçiriyor.

Genshin Archive, Genshin Impact hesabının tarihli bir geçmişini tutar: karakterlerinin giydiği her build, aralarında neyin ne zaman değiştiği, bir de artifact, silah ve malzeme envanterin. Bu geçmişi uygulamada inceleyebilir, Genshin Optimizer'a aktarabilir ya da onu okuyup karakterlerinle ilgili sorularını cevaplayan bir yapay zeka asistanı bağlayabilirsin. Her şey kendi makinende kalır.

Veriyi üç kaynaktan alır:

- [Enka.Network](https://enka.network) oyundaki vitrinindeki karakterleri okur, bir seferde en fazla 12 tane, giriş gerekmez. Sen istediğinde ya da belirlediğin aralıkla yenilenir. Her değişiklik yeni bir snapshot olarak kaydedilir, vitrinden çıkardığın karakterlerin son snapshot'ı kalır.
- HoYoLAB hesabındaki bütün karakterleri tek seferde okur: seviye, constellation, yetenekler, silah, artifactlar ve statlar. Bu içe aktarma deneysel.
- Irminsul'dan, başka bir envanter tarayıcısından ya da Genshin Optimizer'dan alınan bir GOOD dosyası, yalnızca karakterlerinin üstündekileri değil, çantandaki bütün artifact, silah ve malzemeleri de ekler.

Bunlarla her karakterin build'ini zaman içinde izleyebilir, artifactlarını yuvaya, sete ve ana stata göre süzebilir, bir karakteri ya da silahı yükseltmek için gerekenleri elindeki malzemelerle karşılaştırabilir, karakterlere etiket ve not ekleyebilir, hepsini Genshin Optimizer'a aktarabilirsin. MCP ile bağlanan bir asistan aynı verileri okur, artifactlarını bir karakter için önemli olan yan statlara göre arar, o karakterin parçalarıyla karşılaştırır, yükseltme maliyetlerini hesaplar ve etiketlerini yönetir.

Uygulamayı iki şekilde çalıştırabilirsin. İkisi de aynı uygulama, özellikleri de aynı:

- **Sunucunda sürekli çalışsın: Docker.** Ev sunucusunda ya da NAS'ta tek bir konteyner olarak çalışır, evdeki her cihazdan açılır. Vitrinini günün her saati yenileyebilir. Bkz. [Docker](#docker).
- **Kendi bilgisayarında aç-kapa: Desktop.** Windows, macOS ve Linux'ta kendi penceresini açan bir program. Pencere açıkken çalışır, kapatınca durur. Bkz. [Desktop](#desktop).

> [!WARNING]
> Docker'da `WEB_PASSWORD` ayarlamazsan web arayüzünde giriş yok. Arayüzü açabilen herkes arşivdeki build'lerini görebilir/değiştirebilir/silebilir ve yapay zeka asistanları için token oluşturabilir. Uygulamayı ev ağında tut ya da internete açmadan önce şifre koy. Masaüstü uygulaması arayüzünü yalnızca çalıştığı bilgisayarda gösterir.

![Profil özeti](docs/screenshots/profile.webp)

## Neler sunar

UID'ni eklediğinde uygulama vitrinini hemen okur. Uygulamaya hiçbir şifre vermezsin. HoYoLAB'e giriş yalnızca aşağıda anlatılan isteğe bağlı içe aktarma için gerekir.

Bir karakterin silahı, artifactları, statları, yetenekleri ya da constellation'ı her değiştiğinde uygulama tarihli bir snapshot kaydeder. Karakterleri sırayla vitrine koyarak zamanla bütün kadronu arşivleyebilirsin. Her karakter sayfası snapshot'ları ve aralarında neyin değiştiğini gösterir: seviye, yetenekler, silah, hangi artifactı değiştirdiğin ya da geliştirdiğin.

Bir build'de splash art, silah ve artifact ikonları, ana istatistikler, set bonusları ve her artifactın kritik değeri görünür. "Tüm istatistikler"i açınca oyundaki karakter ayrıntıları ekranında gördüğün listenin tamamı gelir: temel ve bonus olarak ayrılmış Can, Saldırı ve Savunma, iyileştirme, kalkan gücü, BS azaltımı, bütün hasar bonusları ve bütün dirençler.

Gezgin'in her elementi ayrı sayfada durur, çünkü oyunda yetenekler ve constellation'lar her elementte ayrıdır. Silah ve artifactlar ise ortak. Bu yüzden güncel ekipmanını yalnızca son yenilemedeki element gösterir. Diğer elementlerin sayfası son yenilemede hangi elementin olduğunu yazar ve kendi ekipmanının hangi tarihten kaldığını gösterir.

Her profil bir özetle açılır. En üstte oyunda seçtiğin profil resmiyle birlikte oyundaki adın, UID'in, sunucun, Macera ve Dünya Seviyen durur. Altında karakter, silah, artifact ve malzeme sayıların, etiketlerin ve en son güncellenen karakterler var. Ad, seviye ve resim son yenilemeye göre güncellenir. Listelerin tamamı Karakterler, Silahlar, Artifactlar, Envanter, Hesaplayıcı ve Etiketler sayfalarında.

Karakterlere "ana takım", "build'lenecek" gibi kendi etiketlerini her biri kendi rengi ve kısa açıklamasıyla verebilir, istediğin karaktere not yazabilirsin. Bağlı bir asistan etiketin ne anlama geldiğini açıklamasından anlar, bu yüzden açıklama yazmak işe yarar. Karakterler sayfası etikete, yıldıza ya da elemente göre süzülür, seviyeye, constellation'a, kritik değerine ya da son güncellemeye göre sıralanır. İsim listelerinde görseli olmayan bir karakter, örneğin oyuna yeni gelmiş biri, listeler güncellenene kadar ortak bir yer tutucu resimle görünür.

Silahlar sayfası karakterlerinin taktığı silahları ve her birinin kimde durduğunu listeler. Orada çanta dahil bütün envanterini görmek için bir GOOD dosyası yükle (aşağıya bak). Sayfa o zaman dosyadaki her kopyayı arıtması, seviyesi ve dosyaya göre kimde olduğuyla listeler. Envanterin değişince yeni bir dosya yükle.

![Silahlar](docs/screenshots/weapons.webp)

Artifactlar sayfası karakterlerinin son snapshot'larında taktığı bütün artifactları ve kimde olduklarını listeler. Nadirliğe, yuvaya, sete, ana stata, karaktere, kilide ve parçanın takılı olup olmadığına göre süzebilir, kritik değerine, seviyeye, sete ya da karaktere göre sıralayabilirsin. Başka bir nadirlik ya da hepsini seçmezsen sayfa 5★ parçaları gösterir. Her sayfada 50 parça gösterilir.

Bir parçanın kilitli olup olmadığını yalnızca GOOD dosyası söyler. Kilitli parçaların simgesinde küçük bir kilit durur. Dosyada olmayan takılı bir parçada kilit bilinmediği için "?" görünür. +4'ün altındaki parçalarda bir sonraki yükseltmede açılacak dördüncü bir yan stat olabilir. GOOD dosyaları bunu da yazar, kart bu satırı soluk gösterir. Kritik değerine katılmaz.

Enka ve HoYoLAB yalnızca takılı artifact ve silahları gösterir, malzemeleri hiç göstermez. Çantanı da görmek istersen Artifactlar, Silahlar ya da Envanter sayfasından bir GOOD dosyası yükle. [Irminsul](https://github.com/konkers/irminsul), başka envanter tarayıcıları ve Genshin Optimizer (Database → Export) bu dosyayı üretir. Dosyayı bu sayfalardan hangisine yüklersen yükle, üçü de güncellenir. Her yükleme öncekinin yerine geçer. Dosyada bölümlerin yalnızca bir kısmı varsa sadece o listeler değişir. Asistanın da aynı verileri okuyabilir, GOOD olarak dışa aktardığında da bu veriler dosyaya eklenir. Arşivdeki takılı bir parçayla eşleşen artifact yalnızca bir kez gösterilir. Karakter seviyeleri, yetenekler ve build'ler yine Enka ve HoYoLAB'den gelir. Dosyanın karakter bölümü okunmaz. Dosya bir karakterin son kaydından yeniyse ve karakterde başka artifactlar gösteriyorsa karakter sayfası hangi yuvaların farklı olduğunu ve karakteri nasıl güncelleyeceğini yazar. Bazı envanter tarayıcıları varsayılan olarak yalnızca 5★ parçaları dışa aktarır (Irminsul da öyle). 4★ parçaları da görmek istersen tarayıcının ayarından bunu değiştir.

Vitrinin ne zaman okunacağına sen karar verirsin: "Vitrinden yenile"ye basarsın ya da profil sayfasından otomatik yenilemeyi açıp ne sıklıkla çalışacağını seçersin. Elle ya da otomatik, her yenileme yalnızca o an vitrinde olan karakterleri okur.

Build'lerini [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/)'a aktarabilir (GOOD formatı) ya da bütün istatistikleriyle JSON olarak indirebilirsin. Yüklediğin GOOD dosyasından hiçbir kayıtta görünmeyen silah ve artifactlar GOOD dosyasına kuşanılmamış olarak girer, böylece Genshin Optimizer onları da kullanabilir. Genshin Optimizer yeni bir karakteri, silahı ya da artifact setini henüz tanımıyorsa dosya onu dışarıda bırakır ve sana söyler, çünkü Optimizer onu reddeder ya da artifactı başka bir set olarak alır. Dışarıda kalan bir karakterin silahı ve artifactları dosyada kuşanılmamış olarak durur. Optimizer eklediğinde bir sonraki dışa aktarmada dosyaya girer.

Envanter sayfası GOOD dosyandaki malzemeleri Karakter Geliştirme ve Malzemeler diye iki bölümde gösterir. Slime Condensate, Secretions ve Concentrate gibi 3'e 1 üretilen kademeler tek kartta birlikte durur. Üst kademelerin altındaki gri sayı, alt kademelerin hepsini o kademeye kadar üretirsen en fazla kaç tanen olacağını gösterir. Yemekler, gadgetlar, görev eşyaları ve farm edilmeyen diğer eşyalar listelenmez ama GOOD dışa aktarmada kalır.

Hesaplayıcı sayfası bir karakteri, bir silahı ya da ikisini birden yükseltmek için neler gerektiğini gösterir. Karakterlerinden birini ya da oyundaki herhangi bir karakteri seç, sonra silahı Silahların veya Bütün Silahlar listesinden al. Yalnızca silah da seçebilirsin. Her kaydırıcının iki tutamacı var. Biri başlangıcı, öbürü hedefi gösterir ve başlangıç varsayılan olarak şu anki durumdur. Silahların listesindeki kopya bulunduğu seviyeden, Bütün Silahlar'dan seçilen silah sıfırdan başlar. Gezgin listede tek kez geçer, seçince elementini belirlersin. Her malzeme sendeki / gereken biçiminde görünür ve alt kademeleri üretsen bile yetmiyorsa kırmızı olur. Toplam Mora en üstte durur. GOOD dosyalarında Masterless Stella Fortuna olmadığı için hesaplayıcı 95 ve 100. seviyelerde yalnızca kaç tane gerektiğini gösterir. Oyun Manekin ve Manekina'yı ücretsiz yükselttiği için listede yoklar. Her karakter sayfasında hesaplayıcıya bağlantı var. Mona ya da Xingqiu gibi karakterlerin pasiflerinden rastgele gelen iadeler hesaba katılmaz.

Arayüz Türkçe ve İngilizce. Tarayıcının dilini izler, sayfanın üstünden değiştirebilirsin. Karakter, silah, set ve istatistik isimleri de seçtiğin dilde gelir.

| Karakter sayfası | Tüm istatistikler |
|---|---|
| ![Karakter sayfası](docs/screenshots/character.webp) | ![Tüm istatistikler](docs/screenshots/all-stats.webp) |

## Ne yapmaz

Genshin Archive karakterleri izler. Enka ve HoYoLAB yalnızca karakterlerinin üstündekini görür; çantan ancak bir GOOD dosyası yüklersen bilinir ve uygulama oradaki bir artifactın daha iyi olup olmadığını söyleyemez. Hasar hesaplayıcısı ya da artifact optimizasyonu da yok. Bunlar için Genshin Optimizer'a aktar.

## Kurulum

### Docker

İmaj `ghcr.io/lvgvs/genshin-archive`, linux/amd64 ve linux/arm64 üzerinde çalışır.

#### Docker Compose

[compose.yaml](compose.yaml) dosyasını indir ve çalıştır:

```sh
docker compose up -d
```

`http://localhost:8780` adresini aç. Verilerin dosyanın yanındaki `data` klasörüne yazılır.

ZimaOS ya da CasaOS kullanıyorsan aynı dosyayı Custom Install → Import → Docker Compose ekranına yapıştır. Veriler diğer uygulamalarınla aynı yerde dursun diye volume'u `/DATA/AppData/genshin-archive:/data` yap.

Docker `port is already allocated` derse o makinede 8780'i başka bir program kullanıyor demektir. Port eşlemesinin sol tarafını değiştir, örneğin `8781:8080`, ve uygulamayı o porttan aç.

#### docker run

```sh
docker run -d --name genshin-archive -p 8780:8080 \
  -v ./genshin-archive:/data \
  --restart unless-stopped \
  ghcr.io/lvgvs/genshin-archive:3.0.1
```

#### Docker'ı güncelleme

İmaj adındaki sürümü değiştir, sonra `docker compose pull && docker compose up -d` çalıştır. Veritabanı güncellemesi gerekiyorsa uygulama bunu ilk açılışta yapar. Geri dönebilmek istersen önce ayarlar sayfasından yedek indir.

### Desktop

Sistemine uygun dosyayı [son sürümden](https://github.com/lvgvs/genshin-archive/releases/latest) indir. Kurulum yok.

| Sistem | Dosya |
|---|---|
| Windows x64 (Intel ya da AMD) | [genshin-archive-desktop-windows-x64.exe](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-windows-x64.exe) |
| Windows ARM64 | [genshin-archive-desktop-windows-arm64.exe](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-windows-arm64.exe) |
| macOS ARM64 (Apple işlemci, M1 ve sonrası) | [genshin-archive-desktop-macos-arm64.zip](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-macos-arm64.zip) |
| Linux x64 (Intel ya da AMD) | [genshin-archive-desktop-linux-x64.AppImage](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-linux-x64.AppImage) |
| Linux ARM64 | [genshin-archive-desktop-linux-arm64.AppImage](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-linux-arm64.AppImage) |

Dosyalar imzalı değil, bu yüzden sistemin ilk açılışta uyarır:

- **Windows:** SmartScreen "Windows kişisel bilgisayarınızı korudu" der. "Ek bilgi"ye, sonra "Yine de çalıştır"a tıkla. Güncellemeler dosyayı bulunduğu yerde değiştirdiği için `.exe`'yi Belgeler gibi ayrı bir klasöre koy. Pencere Windows 11'de hazır gelen Microsoft Edge WebView2'yi kullanır.
- **macOS:** Zip'i çıkar ve ilk kez açmadan önce "Genshin Archive"ı Uygulamalar klasörüne taşı. İndirilenler'den çalışırken güncellenemez. macOS ilk seferde uygulamayı açmaz. Uyarıda "Bitti"ye bas, sonra Sistem Ayarları → Gizlilik ve Güvenlik'e git ve Genshin Archive'ın yanındaki "Yine de Aç"a tıkla.
- **Linux:** Dosyayı çalıştırılabilir yap (`chmod +x genshin-archive-desktop-linux-x64.AppImage`) ve çalıştır. Ubuntu 22.04 üzerinde derlenir, çok daha eski dağıtımlarda çalışmayabilir.

Windows ve macOS'ta arayüz uygulamanın kendi penceresinde açılır. Linux'ta küçük bir pencere Genshin Archive'ın çalıştığını söyler ve arayüzü tarayıcında açar. O pencereyi açık tut, kapatırsan uygulama da kapanır. "Arayüzü aç" düğmesi tarayıcıyı yeniden açar, EN/TR de pencerenin dilini değiştirir.

| Windows | Linux |
|---|---|
| ![Windows'ta Genshin Archive Desktop](docs/screenshots/desktop-windows.webp) | ![Linux durum penceresi](docs/screenshots/desktop-linux.webp) |

Docker'dan farkları:

- Arayüz yalnızca uygulamanın çalıştığı bilgisayarda açılır, bu yüzden giriş sayfası yok. Başka bilgisayarlardaki yapay zeka asistanları MCP'ye yine token ile bağlanabilir (bkz. [Yapay zeka asistanı bağlama](#yapay-zeka-asistanı-bağlama)).
- Windows ilk açılışta uygulamanın ağlarında çalışmasına izin verip vermeyeceğini sorar. Başka bilgisayardaki bir asistan bağlanacaksa izin ver. Vermezsen bu bilgisayarda her şey yine çalışır. macOS'ta güvenlik duvarı açıksa macOS da aynısını sorar.
- Otomatik yenileme yalnızca uygulama açıkken çalışır.
- Verilerin kullanıcı klasöründe durur: Windows'ta `%APPDATA%\Genshin Archive`, macOS'ta `~/Library/Application Support/Genshin Archive`, Linux'ta `~/.local/share/genshin-archive`. Docker kurulumundan ayrıdır. İkisi arasında taşımak için ayarlar sayfasındaki yedeği kullan.

Uygulama Docker örneği gibi 8780 portunu kullanır. Bu portu başka bir program kullanıyorsa uygulama bunu söyler ve iki düğme gösterir. "Başka port kullan" 8781'den başlayarak ilk boş portu seçer, sonraki açılışlar için saklar ve yeni MCP adresini gösterir. "Genshin Archive'ı kapat" uygulamayı kapatır. Uygulama zaten açıksa bunun yerine onu söyler.

#### Desktop güncellemeleri

Uygulama her açılışta GitHub'a son sürümü sorar. Daha yeni bir sürüm varsa ilerlemesiyle birlikte "Güncelleniyor" ekranını gösterir. İndirilen dosyayı GitHub'ın o dosya için verdiği sağlama değeriyle karşılaştırır, veritabanını da yanına kopyalar (`archive.db.bak-<eski sürüm>`, yalnızca en yeni kopya saklanır). Sonra kendini değiştirip yeniden başlar. Yeni sürüm hangi sürümden güncellendiğini söyler ve sürüm notlarına bağlantı verir.

Yeni sürüm açılmazsa uygulama eski sürümü ve veritabanı kopyasını geri koyar, eskisi gibi açılır ve sürümler sayfasının bağlantısıyla birlikte bunu söyler. O sürümü bir daha denemez, sonraki sürüm her zamanki gibi kurulur. İnternet yoksa uygulama normal açılır. Güncellemeler kapatılamaz. Tek bir sürümde kalmak istersen Docker'ı kullan.

Uygulama yazamadığı bir klasörden ya da macOS'ta İndirilenler'den çalışıyorsa kendini değiştiremez. O zaman ne yapman gerektiğini söyler ve her zamanki gibi açılır.

Her indirmede `LICENSE` ile içindeki kütüphanelerin lisanslarını listeleyen `THIRD-PARTY-NOTICES.txt` de var.

### Docker ve Desktop olmadan

Python 3.12 ya da üstüyle:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v3.0.1
DATA_DIR=./data genshin-archive
```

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

Bunlar Docker için. `compose.yaml` içinde ya da `docker run` komutunda `-e` ile verirsin. Geri kalan her şey uygulamanın içinden ayarlanır.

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

Bu bölüm Docker için. Masaüstü uygulamasının arayüzü yalnızca kendi bilgisayarında açıldığı için girişi yok. `WEB_PASSWORD` ayarlarsan uygulama bir giriş sayfası gösterir. Giriş yaptığın tarayıcıda oturumun 30 gün açık kalır, **Çıkış yap** üst menüde durur. `WEB_USER` ya da `WEB_PASSWORD` değişince bütün tarayıcılarda oturum kapanır.

15 dakika içinde 10 yanlış denemeden sonra o IP adresinden giriş 15 dakika kilitlenir. Dışarıdan bakınca aynı ev ağındaki cihazlar genelde tek bir IP adresini paylaşır, bu yüzden kilit hepsini birden etkiler. Giriş sayfası 5 deneme hakkın kaldığında geri saymaya başlar, kilit seni hazırlıksız yakalamaz. Konteyneri yeniden başlatınca sayaç sıfırlanır. Kendini kilitlersen de içeri bu yolla girersin. Sınır tahmin etmeyi yavaşlatır ama yine de uzun bir şifre seç.

Betikler aynı kullanıcı adı ve şifreyi HTTP Basic ile gönderebilir (`curl -u admin:şifre`). Oradaki yanlış denemeler de aynı sınıra sayılır. Yapay zeka asistanları kendi token'larını kullanır, şifreye ihtiyaçları yok.

Şifreyi unutursan `compose.yaml` dosyandaki `WEB_PASSWORD` satırına bak (ya da `docker run` komutundaki `-e WEB_PASSWORD=` kısmına). Satırı boşaltıp konteyneri yeniden oluşturursan (`docker compose up -d`) giriş kapanır. Yeni bir şifreyi de aynı yoldan koyarsın.

Uygulama bir reverse proxy ya da Cloudflare Tunnel arkasındaysa bütün istekleri proxy'den geliyor sanar. O zaman bir kişinin yanlış denemeleri, sen de dahil herkesi dışarıda bırakır. `FORWARDED_ALLOW_IPS` ayarına proxy'nin IP adresini yaz, uygulama ziyaretçinin adresini proxy'nin gönderdiği `X-Forwarded-For` başlığından okusun. `*` değerini yalnızca uygulamanın portuna proxy'den başka hiçbir şey ulaşamıyorsa kullan. Yoksa herkes bu başlığı taklit edip sınırı aşabilir.

## Yapay zeka asistanı bağlama

MCP destekleyen bir yapay zeka asistanı build'lerini ve geçmişlerini, notlarını, etiketlerini, silah ve artifactlarını okuyabilir, bir profili yenileyebilir, etiketlerini yönetebilir: etiket oluşturur, adını ve rengini değiştirir, siler, karakterlere ekleyip kaldırır. Not düzenleyemez, build verisini değiştiremez. Senin ya da asistanın yaptığı her etiket değişikliği etiketler sayfasındaki geçmişte kimin yaptığıyla ve geri alma düğmesiyle görünür. Bir silmeyi geri alırsan etiket rengi, açıklaması ve karakterleriyle geri gelir.

1. Ayarlar sayfasını aç ve MCP erişimi bölümüne git.
2. Yeni token'a bir ad ver, asistanın görebileceği profilleri işaretle ve oluştur.
3. Token'ı kopyala. Yalnızca bir kez gösterilir.
4. Sunucuyu asistanına ekle. Adres `http://<host>:8780/mcp`, token ise `Authorization: Bearer <token>` başlığına yazılır. Baştaki `Bearer` kelimesi ve ardından gelen boşluk kalmalı, yoksa uygulama 401 döner. Codex, Claude Code, Antigravity ve Hermes için adımlar [Asistan kurulumu](#asistan-kurulumu) bölümünde.

Masaüstü uygulamasında aynı bilgisayardaki bir asistan ayarlar sayfasının gösterdiği `http://127.0.0.1:8780/mcp` adresini kullanır. Başka bilgisayardaki bir asistan `127.0.0.1` yerine bu bilgisayarın ev ağındaki adresini kullanır, Linux durum penceresi bu adresi gösterir. Uygulama başka bir porta geçtiyse o portu kullan.

![Ayarlar sayfasındaki MCP token'ları](docs/screenshots/settings-mcp.webp)

Sonradan bu bölüme dönüp token'ın hangi profilleri göreceğini değiştirebilir, sızdıysa yenileyebilir (eskisi hemen çalışmaz hale gelir) ya da silebilirsin. Sonradan eklediğin bir profil, sen işaretleyene kadar mevcut token'lara verilmez.

Token tek profil görüyorsa asistan sormadan onu kullanır. Birden fazla profil görüyorsa profili oyundaki adıyla ya da UID'siyle söyleyebilirsin. Hangisini kastettiğin belli değilse, örneğin aynı adı taşıyan iki hesap varsa, asistan her profilin UID'sini, adını, Macera Seviyesi'ni ve karakter sayısını alır ve sana sorabilir. Karakterleri İngilizce ("Hu Tao") ya da Türkçe adıyla anabilirsin. Gezgin elementiyle birlikte anılır, örneğin "Traveler (Anemo)". Yalnızca "Traveler" dersen son yenilemedeki element anlaşılır.

Asistan şu araçları kullanır:

| Araç | Erişim | Ne yapar |
|---|---|---|
| `list_profiles` | okuma | Token'ın görebildiği profiller: UID, oyundaki ad, sunucu, Macera ve Dünya Seviyesi, imza, karakter sayısı, son yenileme ve otomatik yenileme. |
| `list_characters` | okuma | Arşivdeki her karakter: seviye, constellation, silah, kritik değeri, etiketler, şu an vitrinde olup olmadığı, vitrinde en son ne zaman görüldüğü ve build'inin en son ne zaman değiştiği. Bir ya da birkaç etikete ve yıldıza göre süzebilir. |
| `get_build` | okuma | Bir karakterin tamamı: yetenekler, silah, bütün istatistikler, yan statları ve her yan statın kaç kez yükseldiğiyle artifactlar, set bonusları, etiketler ve not. Eski bir snapshot'ı da okuyabilir. GOOD yüklemesi varsa karakterin seviye ve yeteneklerinde kullanılan malzemeleri ve sende kaç tane olduğunu da listeler. |
| `get_build_history` | okuma | Bir karakterin bütün snapshot'ları ve aralarında neyin değiştiği. |
| `list_tags` | okuma | Etiketlerin: açıklama, renk ve üyeler. |
| `list_artifacts` | okuma | Karakterlerinin taktığı artifactlar ile GOOD dosyandaki parçalar arasında arama yapar. Yuvaya, sete, ana stata, zorunlu ve işe yarar yan statlara, seviyeye, kilide ve parçayı birinin giyip giymediğine göre süzer. Her parçanın işe yarar yan statlarını atış cinsinden sayar ve bu sayıya göre sıralar. Bir karakterin şu anki parçalarıyla karşılaştırabilir. Eşleşen en iyi 50 parçayı toplam sayıyla birlikte verir. Hiç filtre verilmezse set başına sayım döner. |
| `list_weapons` | okuma | Silahların. GOOD yüklemesi varsa çanta dahil her kopya arıtması, seviyesi ve o dosyaya göre kimde olduğuyla. Yoksa karakterlerinin taktığı silahlar ve kimde oldukları. |
| `list_inventory` | okuma | GOOD yüklemendeki malzemeler, bölüme ya da ada göre. Üretim aileleri birlikte gelir, her kademede üretimden sonra en fazla kaç tanen olabileceği ve karakterlerinden kimin kullandığıyla. |
| `upgrade_cost` | okuma | Bir karakteri (100. seviyeye kadar), yeteneklerini ve bir silahı yükseltmek için gereken malzemeler, EXP eşyaları ve Mora. Sendeki miktarı, üretimle karşılananı ve eksiği verir. Sende olmayan karakter ve silahlar için de çalışır. |
| `export_good` | okuma | En son build'lerinden bir GOOD dosyası hazırlar. GOOD yüklemesinden hiçbir kayıtta görünmeyen silah ve artifactlar da dosyaya girer. Dosyada ne olduğunu, neyin dışarıda kaldığını ve dosyayı web arayüzünden indirme bağlantısını döner. |
| `refresh_profile` | yenileme başlatır | Uygulamadan vitrini yeniden okumasını ister. Veriyi uygulama kaydeder, asistan build yazamaz. |
| `tag_character` | etiket değişikliği | Etiketlerinden birini bir ya da birkaç karaktere ekler. Bulunamayan bir isim varsa hiçbir şey değişmez. |
| `untag_character` | etiket değişikliği | Aynı kuralla bir ya da birkaç karakterden etiketi kaldırır. |
| `create_tag` | etiket değişikliği | Yeni etiket oluşturur. Ad zorunlu, renk ve açıklama isteğe bağlı. |
| `update_tag` | etiket değişikliği | Etiketin adını, rengini ya da açıklamasını değiştirir. Karakterleri aynı kalır. |
| `delete_tag` | etiket değişikliği | Etiketi siler ve bütün karakterlerden kaldırır. Asistana önce sana sorması söylenir. |

Bu araçlarla yapılan her etiket değişikliği etiket geçmişinde yapay zekanın yaptığı değişiklik olarak görünür, oradan geri alabilirsin.

Bir karakter için hangi yan statların önemli olduğuna asistan karar verir, uygulama yalnızca süzer ve sayar. Xiao'nun kadehini geçmek için hangi kadehe level basabileceğini sorarsan asistan kimsenin giymediği, level basılmamış ve crit yan statlı kadehleri ister, sonra bunları Xiao'nunkiyle karşılaştırır. Geriye yalnızca kalan bütün yükseltmeler bu yan statlara giderse Xiao'nun kadehini geçebilecek parçalar kalır. Tahmin yapılmaz. Sayım parçanın bugünkü değerlerine ve kalan yükseltme sayısına dayanır, bu yüzden GOOD dosyasından gelen parçalar da vitrindekiler gibi değerlendirilir.

Bir isim henüz bilinmiyorsa (örneğin yeni bir güncellemeyle gelen karakter) asistan `#<id>` görür ve öğenin çözülemediği söylenir. Böylece tahmin yürütmek yerine bilmediğini söyleyebilir.

### Asistan kurulumu

Aşağıdaki örneklerde `genshin_archive_ip`, `genshin_archive_port` ve `GENSHIN_ARCHIVE_MCP_TOKEN` yerine kendi değerlerini yaz. Sunucuyu Codex, Claude Code ya da Antigravity'ye ekledikten sonra uygulamayı tamamen kapatıp yeniden aç. Bu uygulamalar MCP araçlarını yalnızca açılırken yükler.

#### Codex

1. Ayarlar → Eklentiler → MCP'ler → Ekle → MCP sunucusu ekle yolunu izle.
2. Tür başlığında Akış destekli HTTP'yi seç. Diğer seçenek olan STDIO, bilgisayarında çalışan programlar içindir.
3. URL alanına `http://genshin_archive_ip:genshin_archive_port/mcp` yaz.
4. "Taşıyıcı token için ortam değişkeni" alanını boş bırak. Bu alan token'ın kendisini değil, bir ortam değişkeninin adını ister.
5. Başlıklar bölümüne anahtarı `Authorization`, değeri `Bearer GENSHIN_ARCHIVE_MCP_TOKEN` olan bir satır ekle.
6. Kaydet.

![Codex'te yer tutucularla doldurulmuş MCP sunucusu formu](docs/screenshots/mcp-codex.webp)

#### Claude Code

Claude Code'da başlık yazılacak bir alan yok. Bir kez terminal açıp şunu çalıştır:

```
claude mcp add --transport http --scope user genshin-archive http://genshin_archive_ip:genshin_archive_port/mcp --header "Authorization: Bearer GENSHIN_ARCHIVE_MCP_TOKEN"
```

`--scope user` sunucuyu bütün projelerde kullanılabilir yapar. Bağlanıp bağlanmadığını `claude mcp list` gösterir.

Claude uygulamasındaki özel bağdaştırıcı ekranı burada işe yaramaz. Bu ekran https adresi ister ve bağlantıyı Anthropic'in sunucuları kurar, bu yüzden ev ağındaki bir adrese ulaşamaz.

#### Antigravity

Antigravity sunucuları `mcp_config.json` dosyasından okur.

1. Eklentiler → Yüklü → MCP sunucuları yolunu izle. MCP sunucularına tıkla, sağda beliren kopyalama simgesine bas. Bu, dosyanın yolunu kopyalar. Windows'ta yol `C:\Users\<kullanıcı>\.gemini\config\mcp_config.json` olur.
2. Dosyayı aç. Yeni kurulumda boş gelir, şunu yapıştır. Dosyada başka sunucular varsa yalnızca `genshin-archive` kaydını `mcpServers` altına ekle.

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://genshin_archive_ip:genshin_archive_port/mcp",
      "headers": { "Authorization": "Bearer GENSHIN_ARCHIVE_MCP_TOKEN" }
    }
  }
}
```

3. Kaydet ve MCP sunucuları listesini yenile.

#### Hermes

1. Connections bölümünü aç ve `+` düğmesine bas.
2. "Paste a command or a snippet" alanını boş bırak.
3. Name: `genshin-archive`
4. Type: Streamable HTTP
5. URL: `http://genshin_archive_ip:genshin_archive_port/mcp`
6. Headers bölümünü boş bırak.
7. Auth: Bearer token
8. Bearer token: `GENSHIN_ARCHIVE_MCP_TOKEN`. Buraya `Bearer` kelimesi olmadan yalnızca token'ı yaz, Hermes onu kendisi ekler.
9. Kaydet, sonra yeni bir sohbet aç.

Ya da Hermes'in çalıştığı makinede şunu çalıştır:

```
hermes mcp add genshin-archive --url http://genshin_archive_ip:genshin_archive_port/mcp --auth header
```

Sunucunun kimlik doğrulaması isteyip istemediğini sorduğunda evet de, token'ı gizli giriş alanına yapıştır. Hermes token'ı `config.yaml` içinde değil, `.env` dosyasında saklar. `hermes mcp test genshin-archive` bağlantıyı dener ve araçları listeler.

#### Diğer asistanlar

Uzak MCP sunucusu destekleyen asistanların çoğu şuna benzer bir ayar alır:

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://genshin_archive_ip:genshin_archive_port/mcp",
      "headers": { "Authorization": "Bearer GENSHIN_ARCHIVE_MCP_TOKEN" }
    }
  }
}
```

### Tamamlayıcı skill

[Genshin Archive Companion](https://github.com/lvgvs/genshin-archive-companion/blob/main/README.tr.md) ayrı bir skill. Asistana bu verileri takım, build, silah, artifact ve yatırım önerilerinde nasıl kullanacağını anlatır. Okuduğu her kaydın tarihine bakar, farm önermeden önce elindeki ekipmanı karşılaştırır ve asistana bütün hesapları kodla yaptırır. Favoriler gibi karakter gruplarını etiketlerinden okur, yeni bir gruptan söz edersen onun için etiket açmayı önerir. İzin verirsen dil, spoiler sınırı ve harcama yaklaşımı gibi tercihlerini özel bir dosyaya kaydeder, yeni sohbetler de bunları kullanabilir. Genshin Archive'ı kurmaz ya da değiştirmez.

Önce MCP sunucusunu bağla. Asistanın hesaplar için kod çalıştırabilmesi, oyun mekanikleri için de web erişimi olması gerekir. Codex, Claude Code, Antigravity ve Hermes için adımlar skill'in [kurulum bölümünde](https://github.com/lvgvs/genshin-archive-companion/blob/main/README.tr.md#kurulum).

## Yedek ve taşıma

Ayarlar sayfası arşivinin tamamını tek bir yedek dosyası olarak indirir: profiller, snapshot'lar, etiketler, notlar, MCP token'ları ve GOOD yüklemenden okunan artifact ve silahlar. Başka bir makineye ya da Docker ile masaüstü uygulaması arasında geçmek için uygulamayı orada kur, ayarlar sayfasını aç ve dosyayı geri yükle. Görseller ve isim listeleri yedekte yok, uygulama onları yeniden indirir.

Baştan başlamak istersen ayarlar sayfasının en altındaki "Uygulamayı sıfırla"yı kullan. Kaç profil, snapshot, etiket, not, GOOD'dan yüklenen silah ve artifact ve MCP token'ının silineceğini gösterir ve onay ister.

## Veriler ve ağ

Her şey makinendeki veri klasöründe kalır. Her snapshot o karakterin ham Enka ya da HoYoLAB verisini de saklar.

Uygulama yalnızca şu sitelere bağlanır:

- Vitrinin ve görseller için `enka.network`
- Karakter verisi ve isimler için `raw.githubusercontent.com/EnkaNetwork/API-docs`
- Enka'da henüz olmayan isimler ve görseller için `gi.yatta.moe` ([Project Amber](https://gi.yatta.moe)). Yeni karakterler, çoğu artifact set ismi, malzeme isimleri ve yükseltme maliyetleri buradan gelir.
- Dışa aktarmayı kontrol etmek için Genshin Optimizer'ın listeleri: `raw.githubusercontent.com/frzyc/genshin-optimizer`
- HoYoLAB (`*.hoyolab.com`), yalnızca bir çerezi denediğinde ya da HoYoLAB içe aktarmasını çalıştırdığında
- Masaüstü uygulaması ayrıca her açılışta son sürümü `api.github.com`'a sorar, güncellemeleri `github.com`'dan indirir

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
ruff check src tests desktop
DATA_DIR=./data python -m genshin_archive
```

Masaüstü uygulaması kaynaktan `python -m genshin_archive.desktop` ile çalışır. Derlemek için `.[dev,desktop]` kur ve şunu çalıştır:

```sh
python desktop/notices.py build/THIRD-PARTY-NOTICES.txt
pyinstaller desktop/genshin-archive.spec
```

GitHub Actions beş masaüstü dosyasının her birini kendi sisteminde derler. Her dosya yayınlanmadan önce derlenen dosyayı başlatır, arayüzün yalnızca o bilgisayarda açıldığını kontrol eder, yerel bir deneme sürümünden gerçek bir güncelleme kurar ve bozuk bir güncellemenin geri alındığını doğrular. Bir derleme ya da kontrol başarısız olursa Docker imajı dahil hiçbir şey yayınlanmaz.

Seviye EXP tabloları, EXP eşyalarının değerleri ile balık, yem ve Dust of Enlightenment adları `src/genshin_archive/data/static.json` dosyasında uygulamayla birlikte gelir, internetten indirilmez. `python scripts/build_static_data.py` bu dosyayı [AnimeGameData](https://github.com/DimbreathBot/AnimeGameData) ve [genshin-db](https://github.com/theBowja/genshin-db) verilerinden yeniden üretir (genshin-db MIT lisanslıdır, lisans metni dosyanın içindedir).

Testler `tests/fixtures` altındaki kaydedilmiş, anonimleştirilmiş yanıtlarla çevrimdışı çalışır. İngilizce ve Türkçe arayüz dosyalarının ve README'lerin birbirini izlediğini, GOOD dosyasının da Genshin Optimizer'ın içe aktarma kurallarına uyduğunu kontrol ederler. Haftalık bir iş akışı bilinen her karakter, silah ve set için üretilen anahtarları Optimizer'ın güncel listeleriyle karşılaştırır.

Genshin Archive bir hayran projesidir, HoYoverse ile bağlantısı yoktur. Genshin Impact ve ona ait içerikler HoYoverse'in ticari markalarıdır.

## Lisans

[MIT](LICENSE)
