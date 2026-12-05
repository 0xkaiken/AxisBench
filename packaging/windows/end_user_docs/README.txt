AxisBench Hızlı Yardım
======================

Bu yardım, Streamlit tabanlı mevcut Windows kurulum paketi içindir.
Dash arayüzü için kurulum: https://github.com/0xkaiken/AxisBench/blob/main/README.tr.md
Kurulum paketi Dash'i başlatmaz; öncelikle 8501 portunu, gerekirse boş bir portu kullanır. Dash'in varsayılan portu 8050'dir.

1. Programı nasıl açarım?
- Başlat Menüsü'nden veya masaüstü kısayolundan MaterialScope Beta'yı açın.
- Program tarayıcıda açılır. Bu normaldir.
- Uygulama bulutta değil, kendi bilgisayarınızda çalışır.
- Yapılandırılmış kütüphane ve literatür hizmetleri ağ istekleri yapabilir; tüm özelliklerin çevrimdışı çalışması garanti edilmez.

2. Temel test alanları (bilimsel doğrulama gerektirir)
- DSC analizi
- TGA analizi
- DTA analizi
- Karşılaştırma Alanı
- Toplu Şablon Uygulayıcı
- Rapor / dışa aktarma
- .axisbench proje kaydetme ve yeniden açma (eski .scopezip / .thermozip açma desteklenir)

3. Önizleme alanları (etkinleştirildiğinde görünür)
- Kinetik analiz
- Pik dekonvolüsyonu

Bu önizleme alanlarını kararlı çıktı gibi değerlendirmeyin.

4. Dosya yükleme
- Önerilen dosyalar: CSV, TXT / TSV, XLSX / XLS
- Bir dosya yükledikten sonra içe aktarma uyarılarını kontrol edin.
- Veri tipi, sıcaklık kolonu veya sinyal kolonu yanlış görünüyorsa kolon eşlemeyi elle düzeltin.

5. Temel kullanım akışı
- Dosyayı yükleyin
- Gerekirse kolonları düzeltin
- DSC veya TGA sayfasına gidin
- Analizi çalıştırın
- Sonucu kaydedin
- Rapor veya dışa aktarma alın

6. Rapor ve proje alma
- Rapor Merkezi sayfasından DOCX / PDF rapor alabilirsiniz.
- CSV / XLSX dışa aktarma alabilirsiniz.
- Çalışmayı daha sonra açmak için .axisbench proje arşivi kaydedebilirsiniz.
- Uygulamayı kapatmadan önce arşivi indirip diskte saklayın; oturum içinde sonuç kaydetmek kalıcı yedek değildir. Özgün ölçüm dosyalarını ayrıca saklayın.

7. Sorun bildirirken ne göndermeliyim?
- Mümkünse giriş dosyası
- Ekran görüntüsü
- İlgili .axisbench dosyası (veya eski .scopezip / .thermozip)
- Destek tanılama çıktısı

Destek tanılama çıktısını Rapor Merkezi içindeki destek alanından dışa aktarabilirsiniz.

8. Kısa notlar
- Program tarayıcıda açıldığı için ilk kullanımda tarayıcı penceresi görünür.
- Şüpheli bir içe aktarma varsa sonucu yorumlamadan önce dosyayı kontrol edin.
- Eksik kalibrasyon bilgisi varsa sonucu tam doğrulanmış kabul etmeyin.
