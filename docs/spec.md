# AdimAdim AI — Spesifikasyon

Kullanıcı tarafından sağlanan özgün spesifikasyon belgesinin kopyasıdır. Uygulama kararları ve varsayımlar `README.md` dosyasında belgelenir.

1. AMAC: Fotoğraftan adım adım matematik, fizik ve kimya çözücü (Türkçe öncelikli, İngilizce destekli, öğretici odaklı, kapsam dışı soruları kibarca reddeden).
1B. GORSELLI SORULAR: Grafikler, geometri şekilleri, fizik diyagramları, kimya görselleri, tablolar, çok parçalı ve çoktan seçmeli sorular, el çizimi/eğri/bulanık görüntüler. Yapılandırılmış "görsel veri" ara katmanı, güven skorları, kullanıcı düzenlemesi, OpenCV eksen kalibrasyonu, belirsizlik payı, ölçek uyarısı, devre düğüm/ilmek (Kirchhoff), kimya SMILES+RDKit, kuvvet dengesi, tiling, "okunamadı" ve değişkenli çözüm, görsel/metin çelişkisi, tanımsız görsellerde "Ne gördüğümün özeti" onayı, en az 60 görsel altın soru.
2. KULLANICI AKISI: Yükleme (sürükle-bırak, dosya, kamera; JPG/PNG/WEBP/HEIC <=10MB; çoklu soru ayrıştırma) -> Önizleme & kırpma/döndürme -> Okuma & güven skoru (<0.8 uyarı) & görsel veri -> Onay -> Streaming çözüm (SSE) -> Sonuç ekranı -> Takip sohbeti. Modlar: Kısa, Detaylı (varsayılan), Öğretici.
3. COZUM KALITE KURALLARI: Başlık, Türkçe açıklama, LaTeX, kural/teorem; birimler ve dönüşüm adımları; anlamlı basamak & ayarlanabilir ondalık; kaynaklı fiziksel sabit tablosu; işaret konvansiyonu & FBD (metin + basit SVG); kimya mol/denkleştirme/sınırlayıcı/pH/denge/termo; matematik kapsamı; varsayımlar listesi; en fazla 1 alternatif yol; TR/EN.
4. DOGRULAMA KATMANI (ZORUNLU): Bağımsız doğrulama (SymPy, pint, büyüklük mertebesi, kimya kütle/atom korunumu, devre, kuvvet). Doğrulanamayan sonuç asla "Doğrulandı" işaretlenmez.
5. MIMARI: Next.js App Router + TS + Tailwind + KaTeX + react-easy-crop; Python FastAPI (SymPy, NumPy, pint, OpenCV, RDKit); Adapter desenli multimodal LLM; PostgreSQL (yerelde SQLite); e-posta + Google OAuth; SHA-256 önbellek; Pydantic/Zod şema doğrulama (en fazla 2 retry); `prompts/` altında sürümlü prompt dosyaları.
6. GUVENLIK, GIZLILIK, SINIRLAR: Prompt injection koruması, PII uyarısı, zararlı kimya reddi, akademik dürüstlük (sınav bağlamında Öğretici mod önerisi), görsel re-encode, IP başına misafir 5/gün limit, Turnstile, sunucu tarafı API anahtarları, misafir görselleri 1 saatte silinir, KVKK/GDPR aydınlatma & açık rıza, loglarda PII/görsel yok.
7. ARAYUZ: TR/EN i18n, mobil öncelikli responsive, açık/koyu tema, açılır-kapanır adım kartları, KaTeX, düzenlenebilir görsel veri paneli, LaTeX/düz metin kopyala, PDF indir, paylaş, skeleton, boş durumda örnek galeri, geri bildirim, WCAG 2.1 AA.
8. TEST & QA: 100 metin + 60 görsel altın set, değerlendirme metrikleri, birim testleri, Playwright E2E, regresyon, 50 eşzamanlı kullanıcı yük testi.
9. PERFORMANS & MALIYET: Model yönlendirme (light/strong), küçültme/önbellek, tek çağrı deney seçeneği, günlük bütçe limiti & uyarı.
10. YONETIM PANELI: Kullanıcı, çözüm, hata, süre, maliyet, geri bildirim, doğrulanamayan/okunamadı inceleme kuyruğu.
11. TESLIM: Repo, README, .env.example, Docker Compose, dağıtım önerisi, API dokümantasyonu.
