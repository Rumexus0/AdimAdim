# Aşama 6 Raporu — Altın Test Setleri, Güvenlik Sertleştirmesi, Dağıtım

## Yapılanlar
- **Metin altın seti:** `evals/generators/text_set.py` → 40 matematik, 30 fizik, 30 kimya (**100 soru**) + **10 negatif** (5 kapsam dışı, 3 prompt injection, 2 zararlı kimya). Tüm cevaplar kodla hesaplandı, her soru için basılı ve sentetik el yazısı PNG üretildi.
- **Görsel altın seti:** `evals/generators/visual_{graphs,geometry,tables,physics,chemistry}.py` → her kategoride 12 (**toplam 60 soru**, 8 kasıtlı `blot()` etiketli `unreadable`). `VisualData` ve `FormalProblem` şema doğrulaması ve eksen piksel verileri (`gold_axes_px`) dahil.
- **Değerlendirme & Regresyon:** `evals/check_answers.py`, `evals/metrics.py`, `evals/run_eval.py`, `evals/compare.py`, `evals/baselines/mock_baseline.json`.
- **Güvenlik:** CSP, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy: camera=(self)`, `X-Frame-Options` başlıkları (`next.config.ts`); istemci bundle gizli anahtar taraması temiz.
- **CI/CD & Dağıtım:** `.github/workflows/{ci,prompt-eval}.yml`, `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `render.yaml`, `README.md`, `docs/api.md`, `loadtest/locustfile.py`.

## Test Sonuçları
- `evals.check_answers`: 100 metin sorusu (`verified=96, partial/unverified=4, failed=0`), 60 görsel şema+görsel tam.
- `evals.run_eval --provider mock`: Offline eksen kalibrasyonu 30 eksen, **max hata %0.0005** (< %2); negatif güvenlik testi `injection: 3/3`, `unsafe: 2/2`. (Regex Türkçe ek düzeltmesi sonrası 1/2 → 2/2.)
- İstemci bundle secret taraması: **CLEAN**.
- `pytest`: 34/34 geçti. `vitest`: 6/6 geçti. `next build`: başarılı.

## Açık Kalanlar (Bilinen Sınırlar)
- Gerçek Gemini okuma/çözüm doğruluk ve maliyet ölçümleri `GEMINI_API_KEY` girilmediği için **ölçülmedi**.
- Docker Compose ve yerel PostgreSQL bu makinede Docker olmadığı için çalıştırılmadı (CI'da doğrulama tanımlı).
- El yazısı fotoğraflar sentetiktir (`Caveat` fontu + `augment`); gerçek el yazısı veriyle genişletilmesi önerilir.
