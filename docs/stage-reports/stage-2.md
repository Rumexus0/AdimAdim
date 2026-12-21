# Aşama 2 Raporu — Metin/Görsel Okuma, Onay Ekranı, Görsel Veri Paneli

## Yapılanlar
- **LLM Adapter & Sürümlü Promptlar:**
  - `app/llm/base.py`, `gemini.py` (`google-genai`), `mock.py`, `structured.py` (en fazla 2 retry), `router.py` (light/strong yönlendirme ve düşük güven eskalasyonu), `prompts.py`.
  - Prompt metinleri `prompts/` klasörüne taşındı (`manifest.yaml`, `CHANGELOG.md`, `extraction/v1.md`, `solve/v1.md`, `formalize/v1.md`, `chat/v1.md`, `refusal/v1.md`, `combined/v1.md`). Kodda gömülü prompt olmadığı test ile doğrulanır.
- **Güvenlik & Kapsam:** `app/pipeline/safety.py` — prompt injection tespiti, TC kimlik sağlama algoritması, zararlı kimya kalıpları (Türkçe ek uyumlu), konu dışı kibar ret mesajları, SVG allowlist sanitizer.
- **OpenCV Eksen Kalibrasyonu:** `app/tools/graph_calibration.py` — `detect_axes` (Canny + HoughLinesP), `detect_ticks`, en az 2 referanslı en küçük kareler doğrusal/log10 kalibrasyonu, belirsizlik payıyla eğri okuma.
- **İçerik Önbelleği:** `CacheEntry` (SHA-256 + crop + rotation + lang + prompt sürümü; kullanıcı bilgisi içermez).
- **Arayüz:** `ExtractionReview`, `VisualDataPanel` (sekmeli düzenlenebilir panel, güven rozetleri, okunamayan değer girişleri, çelişki ve ölçek uyarıları), `SeenSummary` (tanımsız görsellerde onay kutusu olmadan çöz butonu pasif).

## Test Sonuçları
- `test_stage2_extract_and_calibration.py`: 9/9 geçti (2 retry → error, 2. denemede başarı, manifest sürümü, kodda prompt yok, router eskalasyon, güvenlik/TCKN/SVG, doğrusal/log kalibrasyon, tek tick → None, önbellek isabeti).

## Açık Kalanlar
- Gerçek Gemini modeli ile `models.list` doğrulaması ve canlı fotoğraf okuması `GEMINI_API_KEY` girilmesini beklemektedir.
