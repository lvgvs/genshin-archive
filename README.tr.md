# Genshin Archive

[English](README.md)

Genshin Impact profilinizin vitrinindeki karakter build'lerini kaydeden, tarihli geçmişini tutan ve yapay zekâ asistanlarının bunları MCP üzerinden okumasını sağlayan, kendi sunucunuzda çalışan bir uygulama.

> [!NOTE]
> Bu proje yapay zekâ kodlama asistanlarıyla geliştiriliyor. İşi yazar yönlendiriyor ve her değişikliği inceliyor.

## Durum

Erken geliştirme aşamasında. Henüz çalışan bir şey ve sürüm yok. Bu README ilk sürümün ne yapacağını anlatıyor.

## Ne yapar

- UID'nizi girersiniz, uygulama oyundaki vitrininizde bulunan karakterleri (en fazla 12) [Enka.Network](https://enka.network) üzerinden okur. HoYoLAB girişi gerekmez.
- Her güncellemede karakterin silahı, artifact'ları, statları, talent'ları ve constellation'ı tarihli bir snapshot olarak kaydedilir; ama yalnızca bir şey değiştiyse. Vitrinden çıkardığınız karakterlerin son snapshot'ı kalır. Böylece vitrini değiştirerek zamanla bütün kadronuzu kaydedebilirsiniz.
- Karakter, silah ve artifact görselleri bir kez indirilir ve yerel depodan sunulur.
- Kendi etiketlerinizi oluşturursunuz ("ana takım", "build'lenecek", ne isterseniz) ve bir karakteri istediğiniz kadar etikete koyarsınız.
- MCP sunucusu yapay zekâ asistanlarına build'leri, geçmişi ve etiketleri okuma erişimi verir. Asistan ayrıca güncellemeyi başlatabilir ve var olan etiketleri ekleyip kaldırabilir. Build verisini, notları ya da etiket listesinin kendisini düzenleyemez; yaptığı her etiket değişikliği kayda geçer ve arayüzden geri alınabilir.
- Build'lerinizi [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/)'da açmak için GOOD formatında dışa aktarma.
- Türkçe ve İngilizce arayüz.

## Ne yapmaz

Genshin Archive envanteri değil, karakterleri takip eder. Enka yalnızca vitrindeki karakterlerin üzerindekileri görür; bu yüzden uygulama çantanızdaki hangi artifact'ın daha iyi olacağını söyleyemez. Hasar hesaplayıcı ya da artifact optimizasyonu da yok. Bunlar için GOOD olarak dışa aktarıp Genshin Optimizer'ı kullanın.

## Çalıştırma

Uygulama tek bir Docker konteyneri olarak gelecek: GHCR'de bir imaj ve ZimaOS'a yapıştırabileceğiniz ya da Docker çalışan her yerde kullanabileceğiniz bir Compose dosyası. Kurulum adımları ilk sürümle eklenecek.

## Veri kaynakları

- Vitrin verisi için [Enka.Network API](https://api.enka.network)
- Karakter meta verisi ve isimler için [EnkaNetwork/API-docs](https://github.com/EnkaNetwork/API-docs)
- Enka'da eksik olan isimler ve görseller için (yeni çıkan karakterler, artifact set isimleri gibi) [Project Amber (gi.yatta.moe)](https://gi.yatta.moe)

Bir isim hiçbir kaynakta bulunamazsa uygulama tahmin etmez; ham ID'yi saklar ve "çözülemedi" olarak işaretler.

Genshin Archive bir hayran projesidir ve HoYoverse ile bağlantısı yoktur. Genshin Impact ve varlıkları HoYoverse'in ticari markalarıdır.

## Lisans

[MIT](LICENSE)
