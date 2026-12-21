# AdimAdim AI — Ücretsiz ve Sabit Adresle Yayınlama Rehberi

Önerilen 0 TL kurulum: **Vercel (Frontend)** + **Render (Backend)** + **Neon (PostgreSQL)**.

## 1. Neon PostgreSQL (Ücretsiz & Kalıcı)
1. https://neon.tech adresinden ücretsiz proje oluştur.
2. Verilen bağlantı adresini kopyala (`postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`).
3. Bu tek adresi hem **Render** (`DATABASE_URL`) hem **Vercel** (`AUTH_DATABASE_URL`) tarafında kullanabilirsin.

## 2. Render (Backend — FastAPI + Docker)
1. Depoyu GitHub'a gönder.
2. https://dashboard.render.com → **New → Blueprint** ile depoyu seç (`render.yaml` otomatik okunur).
3. Şu ortam değişkenlerini doldur:
   - `GEMINI_API_KEY`: Google AI Studio'dan **yenilenmiş** anahtar.
   - `DATABASE_URL`: Neon bağlantı adresi (`postgres://` / `postgresql://` otomatik `postgresql+psycopg://` biçimine çevrilir).
   - `ADMIN_EMAILS`: Kendi yönetici e-posta adresin.
4. Oluşan `INTERNAL_TOKEN` ve `IP_HMAC_SECRET` değerlerini kopyala (Vercel'e birebir aynısı girilecek).
5. Render URL'ini not al: örn. `https://adimadim-backend.onrender.com`.

## 3. Vercel (Frontend — Next.js)
1. https://vercel.com → **Add New Project** → depoyu seç, **Root Directory:** `frontend`.
2. Sabit adresin örn. `https://adimadim-ai.vercel.app` olur.
3. Ortam değişkenleri (Environment Variables):
   - `BACKEND_URL`: `https://adimadim-backend.onrender.com`
   - `INTERNAL_TOKEN`: Render'daki ile **birebir aynı**
   - `IP_HMAC_SECRET`: Render'daki ile **birebir aynı**
   - `AUTH_DATABASE_URL`: Neon bağlantı adresi
   - `BETTER_AUTH_SECRET`: Güçlü rastgele en az 32 karakter metin (`openssl rand -hex 32`)
   - `BETTER_AUTH_URL`: `https://adimadim-ai.vercel.app`
   - `GOOGLE_CLIENT_ID`: Google Cloud OAuth Client ID
   - `GOOGLE_CLIENT_SECRET`: **Yenilenmiş** Google OAuth Client Secret
   - *(Opsiyonel ama önerilen)* `NEXT_PUBLIC_TURNSTILE_SITE_KEY` ve `TURNSTILE_SECRET_KEY`: https://dash.cloudflare.com → Turnstile. (Girilmezse misafir yükleme açık kalır ve uyarı loglanır.)
4. Deploy et.

## 4. Google OAuth Güncelleme
1. https://console.cloud.google.com/apis/credentials → OAuth Client ID düzenle:
   - **Authorized JavaScript origins:** `https://adimadim-ai.vercel.app`
   - **Authorized redirect URIs:** `https://adimadim-ai.vercel.app/api/auth/callback/google`
2. OAuth onay ekranını **Testing → In production** durumuna al (aksi halde yalnızca test kullanıcıları giriş yapabilir).

## 5. Yayın Sonrası Güvenlik Kontrolü
- Sohbette paylaşılan eski `GEMINI_API_KEY` ve `GOOGLE_CLIENT_SECRET` anahtarlarını yenile.
- `ADMIN_EMAILS` dışında kimsenin `/admin` sayfasını açamadığını doğrula.
- Google ile giriş, fotoğraf yükleme (masaüstü + telefon), Türkçe/Matematik çözümü ve `/account` geçmiş listesini canlı URL üzerinde dene.
