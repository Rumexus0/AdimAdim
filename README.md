# AdimAdim AI

Fotoğraftan adım adım **Matematik, Fizik ve Kimya** çözücü — öğretme odaklı, çok modlu (metin + grafik + geometri + devre + kimya yapısı + tablo), bağımsız Python doğrulama katmanlı ve KVKK/GDPR duyarlı web uygulaması.

## Mimari

```
Tarayıcı (Next.js 16 App Router, TR/EN, açık/koyu tema, KaTeX, react-easy-crop)
   │  same-origin /api/*  (CORS yok, API anahtarları istemciye hiç gitmez)
   ▼
Next.js BFF (Better Auth + Turnstile + X-Internal-Token / X-User-Id / X-Client-Key proxy)
   │
   ▼
Python FastAPI (backend/)
   ├─ Yükleme güvenliği: magic bytes, ≤10 MB, 40 MP limiti, EXIF/GPS silme, PNG re-encode, 2048 px, yüz tespiti
   ├─ Ön işleme & tiling: LLM'e renkli CLAHE, OpenCV'ye gri tonlama; >2500 px'te 4 örtüşen tile
   ├─ LLM Adapter (google-genai / mock) + model yönlendirme (light/strong) + sürüm takipli prompts/
   ├─ Sayısal görsel araçlar: OpenCV eksen kalibrasyonu, RDKit SMILES/formül/MW, NumPy DC MNA/Kirchhoff
   ├─ Paralel bağımsız formalize çağrısı (yalnızca soru metni) → SymPy / pint / kimya / MNA / kuvvet doğrulama
   ├─ Doğrulayıcı (durumu tek atayan yer): verified | partial | unverified | failed
   ├─ SSE Streaming: meta → assumptions → step* → verification → final → done
   ├─ Güvenlik: prompt injection savunması, TCKN/e-posta/yüz PII tespiti, zararlı kimya reddi, SVG sanitize
   ├─ Gizlilik: SHA-256 içerik önbelleği (kullanıcısız), misafir görselleri 1 saatte otomatik silinir, PII'sız JSON log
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
> **Not:** Bu depo geliştirilirken makinede Docker ve yerel PostgreSQL kurulu değildi. `docker-compose.yml` ve `Dockerfile`'lar hazırdır; Postgres model uyumluluğu `.github/workflows/ci.yml` içinde test edilir.

## Test ve Kalite Güvencesi

```powershell
# Backend birim ve entegrasyon testleri (34 test)
cd backend; .\.venv\Scripts\python -m pytest -q

# Altın test setleri (100 metin + 10 negatif + 60 görsel)
cd backend
.\.venv\Scripts\python -m evals.generators.text_set
.\.venv\Scripts\python -m evals.check_answers
.\.venv\Scripts\python -m evals.run_eval --set all --provider mock --out evals/reports/mock_baseline.json
.\.venv\Scripts\python -m evals.run_eval --set all --provider gemini --out evals/reports/gemini.json  # GEMINI_API_KEY gerekir

# Frontend birim testleri ve build
cd frontend; npm run test; npm run build

# Uçtan uca testler (Playwright + axe WCAG AA)
cd frontend; npx playwright test

# Yük testi (50 eşzamanlı kullanıcı)
cd backend; .\.venv\Scripts\locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 --headless -u 50 -r 10 -t 30s
```

## Kabul Hedefleri (Gerçek Gemini ile Ölçülür)

| Metrik | Hedef |
|---|---|
| Nihai cevap doğruluğu — metin, basılı | ≥ %90 |
| Nihai cevap doğruluğu — metin, sentetik el yazısı | ≥ %80 |
| Okuma doğruluğu (LaTeX eşdeğerliği) | ≥ %90 |
| Nihai cevap doğruluğu — görsel set | ≥ %80 |
| Görsel öğe tespiti F1 | ≥ 0.85 |
| Eksen kalibrasyonu hatası | ≤ eksen aralığının %2'si |
| "Okunamadı" precision / recall | ≥ 0.80 / ≥ 0.80 |
| Yanlış cevabın "Doğrulandı" işaretlenme oranı | ≤ %1 (hedef 0) |
| p95 uçtan uca yanıt süresi | < 30 s |
| Çözüm başına ortalama maliyet | ≤ $0.02 |

> `GEMINI_API_KEY` tanımlı olmadığı için yukarıdaki gerçek LLM doğruluk ve maliyet metrikleri **henüz ölçülmemiştir**; uydurma sayı yazılmamıştır. Offline OpenCV eksen kalibrasyonu ve güvenlik testleri gerçek veride doğrulanmıştır.

## Varsayımlar ve Tasarım Kararları

1. **Kimlik doğrulama:** Auth.js bakım moduna geçtiği için güncel standart olan **Better Auth** (e-posta+şifre ve Google OAuth) seçildi.
2. **BFF proxy mimarisi:** Tarayıcı yalnızca Next.js `/api/*` ile konuşur; `INTERNAL_TOKEN`, `GEMINI_API_KEY` ve Turnstile secret yalnızca sunucudadır.
3. **Bağımsız doğrulama:** Çözümle paralel ayrı bir `formalize` çağrısı yalnızca soru metnini görür. `solution.verification` alanı LLM'den gelen değeri yok sayar ve yalnızca Python doğrulayıcısı tarafından atanır. `final` olayı `verification` olayından önce gönderilmez.
4. **PDF indirme:** Sunucu tarafında ağır GTK/WeasyPrint bağımlılığı yerine yazdırmaya özel `/solution/[id]/print` sayfası + `window.print()` kullanılır (KaTeX vektörel ve seçilebilir kalır).
5. **Öğretici mod:** Çözüm tam üretilir, her adımda `hint` bulunur ve arayüzde kademeli açılır.
6. **Görüntü ön işleme:** LLM'e renkli (CLAHE kontrast artırılmış) görüntü gider; gri tonlama yalnızca OpenCV sayısal araçlarında kullanılır.
7. **Hız sınırı & KVKK:** Misafir limiti IP'nin günlük tuzlu HMAC özetine bağlıdır (ham IP tutulmaz). Sunucu hatalarında kota iade edilir.
8. **Önbellek:** İlk sürümde içerik önbelleği veritabanında (`cache_entries`) tutulur; Redis kuyruğu opsiyoneldir.
9. **Devre doğrulama:** Ngspice yerine NumPy tabanlı kendi DC MNA çözücümüz + KCL/KVL artık kontrolü kullanılır.
10. **Altın set el yazısı:** El yazısı fotoğraflar OFL `Caveat` fontu + `augment()` ile sentetik üretilmiştir; gerçek el yazısı fotoğraflarla değiştirilmeleri açık iyileştirmedir.
11. **Modeller:** Koda sabitlenmez; `.env` içindeki `GEMINI_MODEL_LIGHT` / `GEMINI_MODEL_STRONG` ile değiştirilir.

## Prompt Sürüm Notları
Bakınız: [prompts/CHANGELOG.md](prompts/CHANGELOG.md) ve aktif sürümler [prompts/manifest.yaml](prompts/manifest.yaml).

## Dağıtım Önerisi
- **Frontend:** Vercel (`frontend/` kök dizini; `BACKEND_URL`, `INTERNAL_TOKEN`, `IP_HMAC_SECRET`, `BETTER_AUTH_SECRET`, `BETTER_AUTH_URL`, Google OAuth ve Turnstile anahtarlarını tanımlayın).
- **Backend + PostgreSQL:** **Render** ([render.yaml](render.yaml) Blueprint). Alternatif olarak Railway veya Fly.io üzerinde `backend/Dockerfile` ile aynı şekilde çalışır.
