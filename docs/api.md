# AdimAdim AI — API Dokümantasyonu

Tarayıcı tüm çağrıları Next.js BFF (`/api/*`) üzerinden yapar. FastAPI uç noktaları (`/v1/*`) yalnızca `X-Internal-Token` başlığıyla erişilebilir.

## FastAPI Uç Noktaları

| Yöntem | Yol | Açıklama |
|---|---|---|
| `GET` | `/health` | Sağlık kontrolü ve aktif LLM sağlayıcısı |
| `POST` | `/v1/uploads` | Görsel yükleme (multipart, ≤10 MB, magic bytes, EXIF silme, PNG re-encode, yüz tespiti) |
| `GET` | `/v1/uploads/{id}/preview` | Normalize PNG önizleme |
| `POST` | `/v1/extract` | Metin + yapılandırılmış `visual_data` çıkarma (OpenCV kalibrasyon + RDKit + güvenlik + önbellek) |
| `POST` | `/v1/solve` | **SSE Streaming** çözüm + paralel formalize + bağımsız doğrulama |
| `POST` | `/v1/solutions/{id}/chat` | **SSE Streaming** çözüm bağlamlı takip sorusu (son 10 mesaj) |
| `POST` | `/v1/solutions/{id}/feedback` | Geri bildirim (`up` / `down`, kategori, açıklama) |
| `GET` | `/v1/history` | Giriş yapmış kullanıcının kaydettiği çözümler |
| `GET` | `/v1/solutions/{id}` | Tekil çözüm detayı (yazdırma/PDF için de kullanılır) |
| `POST` | `/v1/privacy/consent` | KVKK/GDPR açık rıza kaydı |
| `DELETE` | `/v1/privacy/account` | Kullanıcının tüm verilerinin ve yüklemelerinin silinmesi |
| `GET` | `/v1/admin/overview` | İstatistikler, p95 süre, maliyet, bütçe uyarısı, geri bildirim ve görselsiz inceleme kuyruğu |

## Örnek İstekler

### Sağlık Kontrolü
```bash
curl http://127.0.0.1:8000/health
```

### Görsel Yükleme
```bash
curl -X POST http://127.0.0.1:8000/v1/uploads \
  -H "X-Internal-Token: dev-internal-token-change-me" \
  -F "file=@soru.jpg"
```

### Soru Okuma (Extract)
```bash
curl -X POST http://127.0.0.1:8000/v1/extract \
  -H "X-Internal-Token: dev-internal-token-change-me" \
  -H "Content-Type: application/json" \
  -d '{"upload_id":"<UUID>","crop":null,"rotation":0,"lang":"tr"}'
```

### Streaming Çözüm (SSE)
```bash
curl -N -X POST http://127.0.0.1:8000/v1/solve \
  -H "X-Internal-Token: dev-internal-token-change-me" \
  -H "Content-Type: application/json" \
  -d '{
    "question": {
      "id": "q1",
      "latex": "x^2 - 5x + 6 = 0",
      "plain_text": "x^2 - 5x + 6 = 0",
      "subject": "math",
      "confidence": 0.96
    },
    "settings": {"mode": "detailed", "lang": "tr"}
  }'
```

SSE olay sırası: `meta` → `assumptions` → `step`* → `verification` → `final` → `done` (hata durumunda `error`; kısmi akıştan sonra `final` asla gönderilmez).
