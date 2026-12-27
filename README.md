<p align="center">
  <img src="assets/banner.jpg" alt="AdimAdim AI Banner" width="100%" />
</p>

# AdimAdim AI

Fotoğraftan, **PDF'ten** ve metinden adım adım **tüm okul ve sınav dersleri** (Matematik, Geometri, Fizik, Kimya, Biyoloji, Türkçe, Edebiyat, Tarih, Coğrafya, Felsefe, Din Kültürü, İngilizce vb.) için öğretici çözücü — bağımsız Python doğrulama katmanlı, çok modlu ve KVKK/GDPR duyarlı web uygulaması.

## Mimari

```
Tarayıcı (Next.js 16 App Router, TR/EN, açık/koyu tema, KaTeX, react-easy-crop)
   │  same-origin /api/*  (CORS yok, API anahtarları istemciye hiç gitmez)
   ▼
Next.js BFF (Better Auth + Turnstile + CSRF + hibrit hız sınırı + X-Internal-Token proxy)
   │
   ▼
Python FastAPI (backend/)
   ├─ Yükleme & PDF güvenliği: magic bytes, ≤10 MB, 40 MP limiti, EXIF/GPS silme, PNG re-encode,
   │   2048 px, yüz tespiti, çok sayfalı güvenli PDF rasterizasyonu (pypdfium2, maks. 50 sayfa)
   ├─ Ön işleme & tiling (v2): tutarlı satır eğrilik düzeltme (deskew), gölge dengeleme,
   │   renkli CLAHE + keskinleştirme, bulanıklık tespiti, ≥1400 px'te (yoğun kenarda ≥1100 px) 4 örtüşen tile
   ├─ Yerel çözücü + LLM yönlendirme: basit sorular LLM'siz çözülür; geri kalanı sürüm takipli prompts/ v2
   ├─ Sayısal görsel araçlar: OpenCV eksen kalibrasyonu, RDKit SMILES/formül/MW, NumPy DC MNA/Kirchhoff
   ├─ Paralel bağımsız formalize çağrısı → AST beyaz listeli SymPy / pint / kimya / MNA / kuvvet doğrulama
   ├─ Pedagojik çıktı: her adımda hint + why ("Neden bu adım?") ve key_takeaway ("Bu Sorudan Aklında Kalsın")
   ├─ Doğrulayıcı (durumu tek atayan yer): verified | partial | unverified | failed
   ├─ SSE Streaming: meta → assumptions → step* → verification → final → done
   ├─ Güvenlik (DDoS kalkanı): pure-ASGI limitleri (414/431/413/429/503), hibrit user_id + IP hız sınırı,
   │   eşzamanlı görüntü işleme limiti, prompt injection savunması, TCKN/e-posta/yüz tespiti, SVG sanitize
   ├─ Gizlilik (KVKK/GDPR v2): günlük tuzlu HMAC IP özeti (ham IP tutulmaz), misafir verileri 1 saatte,
   │   ücretsiz hesap arşivi 24 saatte otomatik silinir, tek tıkla JSON veri dışa aktarımı (/v1/privacy/export)
   └─ Veritabanı: SQLAlchemy 2 (yerelde SQLite, Docker/prod'da PostgreSQL)
```

Detaylar: [docs/api.md](docs/api.md) · [docs/spec.md](docs/spec.md) · [docs/stage-reports/](docs/stage-reports/)

## Hızlı Kurulum (Yerel — Docker'sız)

### Tek Tıkla Başlatma (Windows)
Çift tıklayarak başlatın: **`start.bat`** (backend + frontend'i ayrı pencerelerde açar ve `http://localhost:3000` adresini tarayıcıda başlatır). Durdurmak için **`stop.bat`**.

### 1. Backend (FastAPI)
```powershell
cd backend
uv sync
copy ..\.env.example .env    # Gerçek kullanım için GEMINI_API_KEY girin; boş bırakırsanız mock çalışır
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend (Next.js 16)
```powershell
cd frontend
npm install
npm run dev                  # http://localhost:3000
```

## Docker Compose (Üretim Benzeri)
```bash
cp .env.example .env
docker compose up --build
```
> **Not:** `docker-compose.yml` ve `Dockerfile`'lar hazırdır; PostgreSQL model uyumluluğu `.github/workflows/ci.yml` içinde otomatik test edilir.

## Test ve Kalite Güvencesi

```powershell
# Backend birim ve entegrasyon testleri (68 test)
cd backend; .\.venv\Scripts\python -m pytest -q

# Altın test setleri (100 metin + 10 negatif + 60 görsel)
cd backend
.\.venv\Scripts\python -m evals.generators.text_set
.\.venv\Scripts\python -m evals.check_answers
.\.venv\Scripts\python -m evals.run_eval --set all --provider mock --out evals/reports/mock_baseline.json
.\.venv\Scripts\python -m evals.run_eval --set all --provider gemini --out evals/reports/gemini.json  # GEMINI_API_KEY gerekir

# Frontend tip kontrolü, birim testleri (11 test) ve build
cd frontend; npx tsc --noEmit; npm run test; npm run build

# Uçtan uca testler (Playwright + axe WCAG AA, 7 test)
cd frontend; npx playwright test

# Yük testi (50 eşzamanlı kullanıcı)
cd backend; .\.venv\Scripts\locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 --headless -u 50 -r 10 -t 30s
```

## Varsayımlar ve Tasarım Kararları

1. **Kimlik doğrulama:** **Better Auth** (e-posta+şifre ve Google OAuth).
2. **BFF proxy mimarisi:** Tarayıcı yalnızca Next.js `/api/*` ile konuşur; `INTERNAL_TOKEN`, `GEMINI_API_KEY`, `IP_HMAC_SECRET` ve Turnstile secret yalnızca sunucudadır.
3. **Bağımsız doğrulama:** `solution.verification` alanı LLM'den gelen değeri yok sayar ve yalnızca AST beyaz listeli Python doğrulayıcısı tarafından atanır.
4. **PDF yükleme & indirme:** Yüklemede `pypdfium2` ile güvenli sayfa rasterizasyonu (`≤10 MB`, maks. 50 sayfa). Çözüm indirme tarafında `/solution/[id]/print` + `window.print()` kullanılır.
5. **Hibrit hız sınırı:** Giriş yapmış kullanıcılar `user_id` bazlı limitlenir; aynı IP arkasında ortak cihaz/ağ koruması için üst güvenlik tavanı uygulanır.
6. **Saklama süreleri & KVKK:** Misafir yükleme ve çözümleri **1 saat** (`UPLOAD_TTL_SECONDS=3600`), ücretsiz hesap arşiv kayıtları **24 saat** (`SAVED_TTL_SECONDS=86400`) sonunda silinir.
7. **Devre doğrulama:** NumPy tabanlı DC MNA çözücüsü + KCL/KVL artık kontrolü kullanılır.
8. **Modeller:** Koda sabitlenmez; ortam değişkenleri (`GEMINI_MODEL_LIGHT`, `GEMINI_MODEL_STRONG`, `GEMINI_FALLBACK_MODELS`, `GEMINI_THINKING_LEVEL`) ile yönetilir.

## Prompt Sürüm Notları
Bakınız: [prompts/CHANGELOG.md](prompts/CHANGELOG.md) ve aktif sürümler [prompts/manifest.yaml](prompts/manifest.yaml).

## Dağıtım
- **Frontend:** Vercel (`frontend/` kök dizini).
- **Backend:** Render ([render.yaml](render.yaml) Blueprint) veya `backend/Dockerfile` destekleyen herhangi bir platform.
- **Veritabanı:** Neon PostgreSQL (ücretsiz kalıcı katman).
- Adım adım kurulum: [DEPLOY.md](DEPLOY.md).

## Güvenlik ve Lisans
- Güvenlik bildirimi ve mimari özet: [SECURITY.md](SECURITY.md)
- Lisans: [MIT](LICENSE)
