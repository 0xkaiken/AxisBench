# AxisBench

**[English](README.md) · [Türkçe](README.tr.md)**

![AxisBench tanıtımı: DSC dosyası içe aktarma, analiz çalıştırma ve açık/koyu temada sayfalar arasında gezinme](docs/media/axisbench-demo.gif)

AxisBench, MIT lisanslı açık kaynaklı bir malzeme karakterizasyonu çalışma ortamıdır. DSC, TGA, DTA, FTIR, Raman ve XRD verilerini içe aktarma, işleme, referans kütüphanesi eşleştirme, karşılaştırma ve raporlama için tek bir çalışma alanında bir araya getirir.

[Yerel kurulumu tamamlayın](#yerel-kurulum) ve yerleşik sentetik verilerle [iki TGA koşusunu karşılaştırın](#cihaz-dosyası-olmadan-deneyin). Hesap, API anahtarı veya cihaz dosyası gerekmez.

## Neler yapar?

- **Termal analiz (DSC, TGA, DTA):** camsı geçiş (`Tg`) hesabı, erime ve kristalleşme pikleri, sinyal birimi ve ısıtma hızı bilindiğinde entalpi ve `dCp`, ISO 11358 kütle kaybı basamakları, DTG türev eğrileri, hedef sıcaklıklarda kalıntı kütle, pik dekonvolüsyonu ve çoklu ısıtma hızı kinetiği (Kissinger, Ozawa-Flynn-Wall, Kissinger-Akahira-Sunose, Friedman, Vyazovkin).
- **Spektroskopi (FTIR, Raman):** dalga sayısı/dalga boyu ve geçirgenlik/absorbans dönüşümü, yumuşatma, taban çizgisi düzeltme (AsLS, doğrusal, rubberband vb.), normalizasyon, bant algılama, bölge integrasyonu ve açık spektral kütüphane eşleştirme (Open Specy, RRUFF, ROD).
- **Toz kırınımı (XRD):** 2theta/d-aralığı işleme, yumuşatma ve arka plan giderme, pik bulma, açık referans desenlerine karşı nitel faz taraması (COD, Materials Project, JARVIS-DFT, RRUFF) ve isteğe bağlı Scherrer kristalit boyutu tahmini.
- **Karşılaştırma ve doğrulama:** eğrileri üst üste görüntüleyin, ortak bir aralıkta referansa göre farkı hesaplayın, ortalamayı ve örneklem standart sapmasını inceleyin veya hizalı verileri indirin. Kayıtlı analizi, projeyi değiştirmeden özgün verisi ve tarifiyle doğrulayın. Yöntem, ölçüm ve kütüphane sıralaması farkları ayrı ayrı gösterilir.
- **Literatür ve dışa aktarma:** OpenAlex üzerinden canlı literatür araması, toplu şablon çalıştırma, CSV/XLSX tabloları, PNG/SVG/JPEG olarak indirilebilen düzenlenebilir grafikler, DOCX/PDF raporları ve `.axisbench` proje arşivleri (eski `.scopezip` ve `.thermozip` arşivleri de açılır).
- **Desteklenen dosya biçimleri:** CSV, TXT, TSV, XLSX, XLS, tek spektrumlu JCAMP-DX (`.jdx`, `.dx`, `.jcamp`), XY/DAT ve ölçülmüş toz CIF dosyaları; analiz öncesinde sütun eşleştirme ve veri kalitesi uyarıları ile birlikte.

## Yerel kurulum

**Gereksinimler:** Python 3.11+ ve `pip`.

```bash
git clone https://github.com/0xkaiken/AxisBench.git
cd AxisBench
python -m venv .venv
```

Sanal ortamı etkinleştirin:

```bash
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Paketi kurup sunucuyu başlatın:

```bash
pip install -e .
python -m dash_app.server
```

Tarayıcıda [http://127.0.0.1:8050](http://127.0.0.1:8050) adresini açın.

`python -m dash_app.server` komutu, Dash arayüzünü ve FastAPI arka ucunu aynı portta sunan tek bir süreç başlatır; `/` adresi doğrudan paneli açar. Ayrı bir arka uç sunucusu çalıştırmanız gerekmez.

AxisBench yalnızca yerel çalışır. Tanıtım sayfası, giriş ekranı, hesap veya ayarlar sayfası yoktur: her istek tek yerel kullanıcı adına çalışır. Tema ve dil kenar çubuğundan değiştirilir. Sunucu yalnızca yerel döngü adreslerine (`127.0.0.1`, `localhost`, `::1`) bağlanır; `0.0.0.0` gibi bir `--host` değerini reddeder.

## Kütüphaneler ve API anahtarlarının kurulumu (adım adım)

Kendi verinizi analiz etmek için bu adımların hiçbiri gerekmez. Yalnızca kullanmak istediğiniz özellikler için uygulayın.

**1. `.env` dosyası oluşturun.** Depo kök dizininde, `README.md` ile aynı yerde, `.env` adlı bir dosya oluşturun. Sunucu bu dosyayı başlangıçta okur. Kabukta zaten tanımlı olan değişkenler önceliklidir. `.env` git tarafından yok sayılır, bu yüzden anahtarlarınız commit'lere girmez. Aşağıdaki şablonla başlayıp yalnızca ihtiyacınız olan satırları doldurun:

```dotenv
# Literatür araması (OpenAlex)
MATERIALSCOPE_OPENALEX_EMAIL=siz@ornek.com
MATERIALSCOPE_OPENALEX_API_KEY=

# Yerelde oluşturduğunuz katalogda referans kütüphanesi araması
MATERIALSCOPE_LIBRARY_DEV_CLOUD_AUTH=1

# Materials Project aktarımı (yalnızca tools/ingest_materials_project.py kullanır)
MP_API_KEY=

# Yapay zeka destekli rapor taslağı (varsayılan olarak kapalı)
MATERIALSCOPE_LLM_ENABLED=0
ANTHROPIC_API_KEY=
```

**2. Literatür araması (OpenAlex, ücretsiz).** `MATERIALSCOPE_OPENALEX_EMAIL` değişkenine e-posta adresinizi yazın. OpenAlex bu durumda isteklerinizi daha hızlı olan "polite pool"a yönlendirir. OpenAlex API anahtarınız varsa daha yüksek istek limitleri için `MATERIALSCOPE_OPENALEX_API_KEY` değişkenini de tanımlayın.

**3. Tam referans kütüphaneleri (isteğe bağlı).** Yerleşik örnek veri ek bir kurulum gerektirmez. Açık kaynaklardan tam katalog oluşturmak için:

1. `pip install -e .` aktarım kütüphanelerini (`pymatgen`, `mp-api`, `pyreadr`) zaten kurar.
2. Materials Project için [materialsproject.org](https://materialsproject.org) adresinde ücretsiz hesap açın. Panelinizdeki API anahtarını kopyalayıp `MP_API_KEY` olarak tanımlayın.
3. İstediğiniz kaynakları aktarın. Örneğin:

   ```bash
   python tools/ingest_rruff.py --download-defaults --download-dir build/rruff_downloads
   python tools/ingest_jarvis.py --download --download-dir build/jarvis_downloads
   python tools/ingest_materials_project.py --all --cache-jsonl build/mp_all.jsonl --workers 4
   ```

   COD, Open Specy ve ROD komutları [docs/reference_library_ingest.md](docs/reference_library_ingest.md) dosyasındadır.
4. Aktarılan paketleri uygulamanın arama yaptığı katalog olarak yayımlayın:

   ```bash
   python tools/publish_hosted_library.py
   ```

   Katalog `build/reference_library_hosted/` dizinine yazılır. Başka bir dizinde tutmak için `MATERIALSCOPE_LIBRARY_HOSTED_ROOT` değişkenini bu iş için ayrılmış boş bir dizine ayarlayın.
5. Yerel sunucunun kütüphane aramalarını yetkilendirebilmesi için `.env` içinde `MATERIALSCOPE_LIBRARY_DEV_CLOUD_AUTH=1` satırını bırakın.

**4. Yapay zeka ile rapor taslağı (isteğe bağlı, ücretli).** [Anthropic Console](https://console.anthropic.com) üzerinden bir API anahtarı oluşturun. Ardından `MATERIALSCOPE_LLM_ENABLED=1` ve `ANTHROPIC_API_KEY` değerlerini tanımlayın. Aylık harcamayı sınırlamak için `MATERIALSCOPE_LLM_MONTHLY_BUDGET_USD` değişkenini de kullanabilirsiniz.

**5. Yeniden başlatın ve kontrol edin.** Sunucuyu `Ctrl+C` ile durdurup `python -m dash_app.server` komutunu yeniden çalıştırın. Değişkenler yalnızca başlangıçta okunur. Terminal, kütüphane yapılandırmasını açıklayan `[library-env]` satırları yazdırır.

## Cihaz dosyası olmadan deneyin

[Sinyal Gezgini](http://127.0.0.1:8050/app/explore) ile altı örnek eğriden birini seçip iki nokta arasındaki değişimi ölçün. Ok tuşlarıyla birer nokta ilerleyebilir veya grafikteki verileri CSV olarak indirebilirsiniz.

İki sentetik TGA koşusunda da son kütle, başlangıç kütlesinin yaklaşık %31,8'idir. Eğriler nerede ayrılıyor?

1. [TGA karşılaştırmasını](http://127.0.0.1:8050/app/compare?example=TGA) açın. **Referans koşusu** A iken **Fark** görünümünü seçin. **Alt sınır** için `320`, **Üst sınır** için `360` girip Tab tuşuna basın.
2. **Hizalı CSV indir** seçeneğini kullanın. 340 °C'de B'nin kalan kütle oranı A'nınkinden **15,3302 yüzde puan** yüksektir. B'yi referans seçtiğinizde farkın işareti tersine döner. Bu aşamada iki koşu da projenize eklenmez.
3. A koşusunu analiz etmek için [TGA örneğini](http://127.0.0.1:8050/app/?example=TGA) açıp **Projeye ekle** seçeneğine tıklayın. Ardından **TGA analizine git**, **Çalıştır sekmesine git** ve **TGA analizini çalıştır** adımlarını izleyin.
4. **Yöntem** bölümünde **Tarifi doğrula** seçeneğini kullanın. Varsayılan ayarlarla 1.551 nokta ve üç kütle kaybı basamağı görmelisiniz. Ayarları ve doğrulama sonucunu birlikte saklamak için tarifi ve doğrulama raporunu JSON olarak indirin.

[Sinyal iş akışları rehberi (İngilizce)](docs/signal-workflows.md) altı tekniğin örneklerini, tablodan veri yapıştırmayı, ölçümleri karşılaştırmayı, doğrulama sonuçlarını yorumlamayı ve projeleri yeniden açmayı anlatır.

## Geliştirme ve testler

Geliştirme bağımlılıklarını kurun:

```bash
pip install -e ".[dev]"
```

Kontrolleri çalıştırın:

```bash
# Linter
ruff check . --output-format concise

# Birim ve entegrasyon testleri
python -m pytest tests/ --ignore=tests/e2e -q

# Tarayıcı E2E testleri (Playwright yerel makinede kurulu Chrome'u kullanır)
python -m pytest tests/e2e -q
```

Tarayıcı testleri ekran görüntülerini, indirilen dosyaları ve JSON sonuçlarını `tests/e2e/artifacts/` dizinine yazar. CI ortamında Playwright'ın Chromium sürümü kullanılır. Sunucuda Plotly grafikleri oluşturmak için Kaleido'nun erişebileceği bir Chrome veya Chromium kurulumu gerekir.

## Veri ve isteğe bağlı servisler

- **Proje arşivleri:** yerel modda çalışma alanları bellekte ve yerel otomatik kayıt günlüklerinde tutulur. Sunucuyu kapatmadan veya başka bir bilgisayara geçmeden önce Proje sayfasından `.axisbench` arşivini indirin ve özgün cihaz dosyalarınızı ayrıca saklayın.
- **Referans kütüphaneleri:** AxisBench yerleşik örnek verilerle doğrudan çalışır; ayrıca açık veri sağlayıcılarından (COD, Materials Project, JARVIS-DFT, Open Specy, ROD, RRUFF) tam yerel katalog oluşturmayı destekler. Ayrıntılar için [docs/reference_library_ingest.md](docs/reference_library_ingest.md) dosyasına bakın.
- **İsteğe bağlı API anahtarı:** API uç noktalarında anahtar zorunlu kılmak için `python -m dash_app.server --token "YOUR_PRIVATE_TOKEN"` kullanabilirsiniz (`/health` kimlik doğrulaması istemez).
- **İsteğe bağlı LLM rapor taslağı:** raporlar varsayılan olarak deterministiktir ve yapay zeka gerektirmez. Hesaplanan sonuçlara dayalı Results and Discussion taslağı üretmek için `MATERIALSCOPE_LLM_ENABLED=1` ve kendi Anthropic API anahtarınızı (`ANTHROPIC_API_KEY`) tanımlayabilirsiniz. İsteğe bağlı harcama sınırı olarak `MATERIALSCOPE_LLM_MONTHLY_BUDGET_USD` ayarlanabilir.
- **İsteğe bağlı OpenAlex anahtarı:** literatür sorgularında daha yüksek hız limiti için sunucuyu başlatmadan önce `MATERIALSCOPE_OPENALEX_API_KEY` ayarlayabilirsiniz. AxisBench yalnızca bu anahtarı kullanır.
- **Uyumluluk tanımlayıcıları:** geriye dönük uyumluluk için `MATERIALSCOPE_*` / `THERMOANALYZER_*` ortam değişkenleri, yerel veritabanı adları (`materialscope_users.db`, `~/.materialscope`) ve eski arşiv uzantıları korunur.

## Diğer arayüzler

Depoda ayrıca eski Streamlit tabanlı Windows kurulum paketi ([packaging/windows/README.md](packaging/windows/README.md), port 8501) ve yalnızca arka ucu çalıştıran deneysel Electron kabuğu ([desktop/electron/README.md](desktop/electron/README.md)) yer alır. Ana web arayüzü yukarıdaki birleşik Dash + FastAPI sunucusudur.

## Bilimsel not

Analiz çıktıları karakterizasyon süreçlerini destekler; özellikle nitel FTIR, Raman ve XRD eşleştirmeleri ile kinetik yorumlarda uzman doğrulamasının yerini tutmaz.

## Katkıda bulunma

Hata bildirimleri, pull request'ler ve belge iyileştirmeleri memnuniyetle karşılanır. Ayrıntılar için [CONTRIBUTING.md](CONTRIBUTING.md) dosyasına bakın.

## Lisans

AxisBench, MIT Lisansı ile lisanslanmıştır. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.

Üçüncü taraf referans veri setleri, yazı tipleri ve kaynak atıfları [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) dosyasında yer alır.
