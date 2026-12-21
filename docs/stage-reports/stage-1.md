# Aşama 1 Raporu — İskelet, Yükleme ve Mock Akış

## Yapılanlar
- Git deposu (`main`), `.gitignore`, `.env.example` ve `docs/spec.md` oluşturuldu.
- Backend (Python FastAPI, SQLAlchemy 2, SQLite/PostgreSQL uyumlu) kuruldu:
  - `app/config.py`: Tüm ayarlar ortam değişkenlerinden.
  - `app/logging.py`: JSON log formatı ve `RedactingFilter` (e-posta, IPv4/IPv6, 11 haneli kimlik no, telefon, base64 blob maskeleme).
  - `app/pipeline/upload_validation.py`: Magic bytes kontrolü (JPG, PNG, WEBP, HEIC), 10 MB / 40 MP sınırı, `exif_transpose` ile yön düzeltme, EXIF/GPS/ek veri silinerek PNG re-encode (polyglot önlemi), en uzun kenar 2048 px.
  - `app/pipeline/preprocess.py` ve `tiling.py`: LLM için renkli CLAHE, OpenCV için gri tonlama; >2500 px'te 4 örtüşen tile.
  - `app/tools/faces.py`: Yüz tespitiyle PII uyarısı.
  - `app/schemas/*.py`: Pydantic v2 sözleşmeleri (`ExtractionResult`, `VisualData`, `Solution`, `FormalProblem`, SSE olayları).
- Frontend (Next.js 16 App Router, TypeScript, Tailwind CSS v4, next-intl TR/EN, next-themes açık/koyu/sistem):
  - `Uploader`, `CropStep` (`react-easy-crop`), `ExampleGallery`, `ConsentDialog`, `SettingsMenu`, `Skeletons`, `lib/flow.ts` durum makinesi ve `lib/sse.ts`.
  - BFF proxy route handler'ları (`/api/uploads`, `/api/extract`, `/api/solve`, ...).

## Test Sonuçları
- `pytest tests/test_stage1_upload_and_schemas.py`: 12/12 geçti (magic bytes, PDF-as-JPG reddi, >10 MB 413, HEIC orientation+GPS silme, polyglot PNG temizleme, 2048 px, tiling, yüz tespiti, şema doğrulama, PII log maskeleme).
- `vitest run`: `flowReducer` ve `createSSEParser` testleri dahil 6/6 geçti.

## Açık Kalanlar
- Gerçek OCR/görsel okuma ve doğrulama Aşama 2–4'te eklendi.
- Docker/PostgreSQL yerel ortamda kurulu olmadığı için Compose dosyası yalnızca CI'da test edilir.
