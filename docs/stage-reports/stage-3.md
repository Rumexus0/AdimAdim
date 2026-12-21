# Aşama 3 Raporu — Çözüm Motoru, SSE Streaming, KaTeX

## Yapılanlar
- `app/pipeline/stream_parser.py`: Escape ve string farkındalıklı artımlı JSON adım ayrıştırıcı (`StepStreamParser`).
- `app/tools/data/constants.json` & `constants.py`: 17 fiziksel sabit (SI 2019 / CODATA 2018 / ISO 80000 kaynaklı); prompt'a enjekte edilir ve doğrulayıcıda sapma kontrolü yapılır.
- `app/pipeline/solve.py`: SSE sırası (`meta → assumptions → step* → verification → final → done`). Paralel bağımsız `formalize` çağrısı; `final` olayı `verification` bitmeden asla gönderilmez. Akış ortası hatada kota iade edilir.
- Arayüz: `MathBlock` (KaTeX `htmlAndMathml` + `aria-label`), `StepCard` (`<details>` açılır/kapanır, mod duyarlı), `VerificationBadge`, `ResultView` (LaTeX/düz metin kopyala, PDF yazdırma sayfası, paylaş, benzer soru, sık hatalar, alternatif yol).

## Test Sonuçları
- `test_stream_parser_incremental_and_escaped_latex`, `test_sse_order_verification_before_final`, `test_stream_midway_error_no_final_and_quota_refunded` geçti.
- `frontend/app/[locale]/solution/[id]/print/page.tsx` ve `next build` hatasız derlendi.

## Açık Kalanlar
- `PIPELINE_COMBINED=true` tek çağrı optimizasyonunun gerçek Gemini ile gecikme/maliyet karşılaştırması anahtar bekleniyor.
