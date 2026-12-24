"use client";

import { useState } from "react";
import Link from "next/link";
import { useLocale } from "next-intl";
import { ArrowLeft, Download, ShieldCheck, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { authClient } from "@/lib/auth-client";

const CONTACT_EMAIL = process.env.NEXT_PUBLIC_PRIVACY_EMAIL?.trim() || "kvkk@adimadim.app";

export default function PrivacyPage() {
  const locale = useLocale() === "en" ? "en" : "tr";
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";
  const { data: session } = authClient.useSession();
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; msg: string } | null>(null);

  const exportData = async () => {
    setExporting(true);
    setStatus(null);
    try {
      const res = await fetch("/api/privacy");
      if (!res.ok) {
        setStatus({
          ok: false,
          msg: isEn ? "Could not export data. Please sign in and retry." : "Veri dışa aktarma başarısız oldu.",
        });
        return;
      }
      const blob = new Blob([JSON.stringify(await res.json(), null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `adimadim-verilerim-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setStatus({
        ok: true,
        msg: isEn ? "Your personal data export (JSON) has been downloaded." : "Kişisel veri dökümünüz (JSON) indirildi.",
      });
    } catch {
      setStatus({ ok: false, msg: isEn ? "Connection error." : "Bağlantı hatası." });
    } finally {
      setExporting(false);
    }
  };

  const deleteAll = async () => {
    setDeleting(true);
    setStatus(null);
    try {
      const res = await fetch("/api/privacy", { method: "DELETE" });
      if (res.ok) {
        setStatus({
          ok: true,
          msg: isEn ? "Your account and all saved data have been permanently deleted." : "Hesabınız ve tüm kayıtlı verileriniz kalıcı olarak silindi.",
        });
        setConfirming(false);
        await authClient.signOut();
      } else {
        setStatus({
          ok: false,
          msg: isEn ? "Could not delete data. Please try again." : "Silme işlemi sırasında hata oluştu.",
        });
      }
    } catch {
      setStatus({ ok: false, msg: isEn ? "Connection error." : "Bağlantı hatası." });
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="min-h-dvh flex flex-col">
      <PageHeader active="privacy" />

      <main className="mx-auto max-w-3xl w-full flex-1 px-4 sm:px-6 py-8 sm:py-10 space-y-6 text-sm leading-relaxed">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h1 className="font-display text-2xl sm:text-3xl font-medium tracking-tight flex items-start gap-2.5 leading-tight">
              <ShieldCheck className="h-6 w-6 shrink-0 mt-1" strokeWidth={1.6} style={{ color: "var(--accent)" }} />
              <span>
                {isEn
                  ? "KVKK & GDPR Privacy, Cookie & Data Protection Notice"
                  : "6698 Sayılı KVKK ve GDPR Kapsamında Aydınlatma Metni ve Çerez Politikası"}
              </span>
            </h1>
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              {isEn ? "Policy Version 2.0 · Updated December 2026" : "Politika Sürümü 2.0 · Son Güncelleme: Aralık 2026"}
            </p>
          </div>
          <Link href={prefix || "/"} className="btn-secondary text-xs">
            <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.6} />
            <span>{isEn ? "Home" : "Ana Sayfa"}</span>
          </Link>
        </div>

        <section className="card p-5 sm:p-6 space-y-2.5">
          <h2 className="font-medium text-base">
            {isEn ? "1. Data Controller & Contact (KVKK Art. 10/1-a)" : "1. Veri Sorumlusu ve Başvuru Kanalı (KVKK m. 10/1-a)"}
          </h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {isEn ? (
              <>
                <strong>AdimAdim AI</strong> operates as an educational step-by-step problem-solving platform. You can exercise your
                data rights self-service at the bottom of this page or contact the platform administrator at{" "}
                <a href={`mailto:${CONTACT_EMAIL}`} className="underline underline-offset-2">
                  {CONTACT_EMAIL}
                </a>
                .
              </>
            ) : (
              <>
                <strong>AdimAdim AI</strong> eğitim platformu kapsamında kişisel verileriniz, 6698 sayılı Kişisel Verilerin Korunması
                Kanunu (&ldquo;KVKK&rdquo;) ve Avrupa Birliği Genel Veri Koruma Tüzüğü (&ldquo;GDPR&rdquo;) uyarınca aşağıda açıklanan
                sınırlar çerçevesinde işlenmektedir. Haklarınızı bu sayfanın en altındaki çevrimiçi araçlarla anında kullanabilir veya{" "}
                <a href={`mailto:${CONTACT_EMAIL}`} className="underline underline-offset-2">
                  {CONTACT_EMAIL}
                </a>{" "}
                adresi üzerinden yazılı başvuruda bulunabilirsiniz.
              </>
            )}
          </p>
        </section>

        <section className="card p-5 sm:p-6 space-y-3">
          <h2 className="font-medium text-base">
            {isEn
              ? "2. Categories of Data, Purposes & Legal Basis (KVKK Art. 5)"
              : "2. İşlenen Kişisel Veriler, Amaçlar ve Hukuki Sebepler (KVKK m. 5)"}
          </h2>
          <ul className="list-disc pl-5 space-y-2" style={{ color: "var(--text-secondary)" }}>
            <li>
              {isEn ? (
                <>
                  <strong>Uploaded Question Images &amp; Text:</strong> Processed solely to extract question text/diagrams, generate
                  step-by-step educational explanations, and run numerical/symbolic verification. EXIF/GPS metadata is stripped on
                  upload. <em>Legal basis:</em> Performance of service requested by you (KVKK Art. 5/2-c, GDPR Art. 6/1-b) and explicit
                  consent for cloud AI processing / optional history saving (KVKK Art. 5/1 &amp; Art. 9).
                </>
              ) : (
                <>
                  <strong>Yüklenen Soru Görselleri ve Soru Metinleri:</strong> Yalnızca sorunun okunması, grafik/şekil verilerinin
                  çözümlenmesi, adım adım öğretici çözüm üretilmesi ve matematiksel/bilimsel doğrulama yapılması amacıyla elektronik
                  ortamda toplanır. Yükleme anında fotoğraflardaki EXIF/GPS konum verileri otomatik olarak kazınır.{" "}
                  <em>Hukuki sebep:</em> Hizmetin ifası (KVKK m. 5/2-c) ve yurt dışı yapay zekâ işleme / isteğe bağlı geçmişe kaydetme
                  açısından açık rıza (KVKK m. 5/1 ve m. 9).
                </>
              )}
            </li>
            <li>
              {isEn ? (
                <>
                  <strong>Account Data (Optional Sign-in):</strong> Name, email address, hashed password (email login), or Google OAuth
                  profile identifier &amp; avatar URL. Used strictly for authentication, displaying your solved questions, and higher
                  daily usage limits. <em>Legal basis:</em> Contract performance (KVKK Art. 5/2-c).
                </>
              ) : (
                <>
                  <strong>Hesap Bilgileri (İsteğe Bağlı Üyelik):</strong> E-posta ile kayıtta ad, e-posta ve özetlenmiş (hash) parola;
                  Google ile girişte Google hesabınızın sağladığı ad, e-posta ve profil resmi bağlantısı yalnızca kimlik doğrulama,
                  çözdüğünüz sorulara erişim ve kullanıcı kotası tanımlama amacıyla işlenir. <em>Hukuki sebep:</em> Sözleşmenin
                  kurulması ve ifası (KVKK m. 5/2-c).
                </>
              )}
            </li>
            <li>
              {isEn ? (
                <>
                  <strong>Abuse Prevention &amp; Daily Quota Key:</strong> Raw IP addresses are <strong>never stored</strong> in the
                  application database or logs. Only a daily-rotated HMAC-SHA256 digest is computed for fair-use quota enforcement and
                  bot protection. <em>Legal basis:</em> Legitimate interest &amp; system security (KVKK Art. 5/2-f).
                </>
              ) : (
                <>
                  <strong>Kota ve Güvenlik Anahtarı:</strong> Ham IP adresiniz uygulama veritabanında veya loglarda{" "}
                  <strong>kesinlikle kaydedilmez</strong>; yalnızca günlük değişen kriptografik HMAC-SHA256 özeti kota ve kötüye
                  kullanım kontrolü için tutulur. <em>Hukuki sebep:</em> Veri sorumlusunun meşru menfaati ve bilgi güvenliği (KVKK m.
                  5/2-f).
                </>
              )}
            </li>
          </ul>
        </section>

        <section className="card p-5 sm:p-6 space-y-2.5">
          <h2 className="font-medium text-base">
            {isEn
              ? "3. Cross-Border Data Transfers & Subprocessors (KVKK Art. 9 & 10/1-c)"
              : "3. Yurt Dışına Veri Aktarımı ve Alt Veri İşleyenler (KVKK m. 9 ve m. 10/1-c)"}
          </h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {isEn
              ? "To provide multimodal optical recognition, authentication, and global availability, data is processed strictly for service delivery through the following infrastructure providers located in the EU and the United States:"
              : "Görsel soru okuma, adım adım çözüm ve bulut barındırma hizmetinin sunulabilmesi amacıyla verileriniz yalnızca hizmetin gerektirdiği ölçüde Avrupa Birliği (Frankfurt) ve ABD merkezli aşağıdaki altyapı sağlayıcılarına aktarılmaktadır:"}
          </p>
          <ul className="list-disc pl-5 space-y-1.5" style={{ color: "var(--text-secondary)" }}>
            <li>
              <strong>Google Gemini API (Google LLC):</strong>{" "}
              {isEn
                ? "Sanitized question image and question prompt for multimodal OCR and solution generation."
                : "EXIF verisi temizlenmiş soru görseli ve soru metninin okunması ve çözüm adımlarının üretilmesi."}
            </li>
            <li>
              <strong>Google OAuth 2.0 (Google Ireland / Google LLC):</strong>{" "}
              {isEn
                ? "Used only when you click 'Sign in with Google'."
                : "Yalnızca 'Google ile Giriş Yap' seçeneğini kullandığınızda kimlik doğrulama amacıyla."}
            </li>
            <li>
              <strong>Vercel Inc. (AB / Frankfurt `fra1`), Render Services Inc. &amp; Neon PostgreSQL (AWS `eu-central-1` Frankfurt):</strong>{" "}
              {isEn
                ? "TLS-encrypted web hosting, backend compute, and database storage."
                : "TLS şifreli web arayüzü, çözüm sunucusu ve veritabanı barındırma altyapısı."}
            </li>
            <li>
              <strong>Cloudflare Turnstile (Cloudflare Inc.):</strong>{" "}
              {isEn
                ? "Privacy-preserving bot protection on guest uploads without advertising trackers."
                : "Misafir yüklemelerinde izleme çerezi kullanmayan bot ve spam koruması."}
            </li>
          </ul>
        </section>

        <section className="card p-5 sm:p-6 space-y-3">
          <h2 className="font-medium text-base">
            {isEn ? "4. Retention Schedule & Automatic Erasure" : "4. Saklama Süreleri ve Otomatik İmha Takvimi"}
          </h2>
          <div className="overflow-x-auto">
            <table className="min-w-full text-xs border-collapse">
              <thead>
                <tr className="border-b" style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}>
                  <th className="py-2 pr-3 text-left font-medium">{isEn ? "Data Type" : "Veri Türü"}</th>
                  <th className="py-2 text-left font-medium">{isEn ? "Retention Period" : "Saklama ve İmha Süresi"}</th>
                </tr>
              </thead>
              <tbody style={{ color: "var(--text-secondary)" }}>
                <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                  <td className="py-2 pr-3 font-medium">{isEn ? "Guest / Unsaved Images & Solutions" : "Misafir Görselleri ve Kaydedilmemiş Çözümler"}</td>
                  <td className="py-2">{isEn ? "Access blocked at 1 hour; automatically purged from disk & DB." : "1 saat dolduğu anda erişime kapatılır ve arka planda disk + veritabanından otomatik silinir."}</td>
                </tr>
                <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                  <td className="py-2 pr-3 font-medium">{isEn ? "Free Account Archive (max 10 MB / file)" : "Ücretsiz Hesap Arşivi (maks. 10 MB / dosya)"}</td>
                  <td className="py-2">{isEn ? "1 day (24 hours), then automatically deleted from disk & DB (or earlier if deleted manually)." : "1 gün (24 saat) sonunda disk ve veritabanından otomatik silinir (kullanıcı isterse daha önce silebilir)."}</td>
                </tr>
                <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                  <td className="py-2 pr-3 font-medium">{isEn ? "Daily Salted Quota Counters" : "Günlük Tuzlu Kota Sayaçları (IP-HMAC)"}</td>
                  <td className="py-2">{isEn ? "14 days (auto-pruned)." : "14 gün sonunda otomatik silinir."}</td>
                </tr>
                <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                  <td className="py-2 pr-3 font-medium">{isEn ? "Anonymous Content Cache (SHA-256)" : "Kimliksiz İçerik Önbelleği (SHA-256)"}</td>
                  <td className="py-2">{isEn ? "30 days (contains zero user identifiers)." : "30 gün (hiçbir kullanıcı/oturum bilgisi içermez)."}</td>
                </tr>
                <tr>
                  <td className="py-2 pr-3 font-medium">{isEn ? "Operational Metrics & Feedback" : "Anonim Performans Metrikleri"}</td>
                  <td className="py-2">{isEn ? "90 days (no PII, raw IP, or images)." : "90 gün (kişisel veri, ham IP veya görsel içermez)."}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section className="card p-5 sm:p-6 space-y-2.5">
          <h2 className="font-medium text-base">
            {isEn ? "5. Cookies & Browser Storage Policy" : "5. Çerez (Cookie) ve Yerel Depolama Politikası"}
          </h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {isEn
              ? "AdimAdim AI does NOT use advertising, profiling, or third-party analytics cookies. Only strictly necessary technical storage is used: session authentication cookie (better-auth), language route preference, theme preference (light/dark in localStorage), and privacy consent timestamp (adimadim_consent_v1)."
              : "AdimAdim AI üzerinde reklam, pazarlama, profilleme veya üçüncü taraf analitik/izleme çerezi KULLANILMAMAKTADIR. Yalnızca hizmetin çalışması için zorunlu teknik kayıtlar tutulur: oturum doğrulama çerezi (better-auth), dil tercihi, açık/koyu tema tercihi (localStorage) ve aydınlatma/rıza zaman damgası (adimadim_consent_v1)."}
          </p>
        </section>

        <section className="card p-5 sm:p-6 space-y-2.5">
          <h2 className="font-medium text-base">
            {isEn ? "6. Student Privacy & Academic Integrity" : "6. Öğrenci Gizliliği, Fotoğraf Kırpma ve Akademik Dürüstlük"}
          </h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {isEn
              ? "Before submitting exam papers or notebook photos, please use the built-in cropping step to exclude names, student numbers, national ID numbers, and faces. Our system automatically warns you when a face, ID number, or email is detected. Users under 18 should review this notice with a parent or guardian. Solutions are provided for learning and verification, not academic dishonesty."
              : "Sınav kağıdı veya defter fotoğrafı yüklerken ad-soyad, okul numarası, T.C. kimlik numarası ve yüz gibi kişisel verileri yerleşik kırpma ekranında dışarıda bırakmanızı öneririz; sistem yüz, e-posta veya kimlik numarası algıladığında sizi otomatik uyarır. 18 yaşından küçük öğrencilerin üyelik ve açık rıza işlemlerini veli/yasal temsilci bilgisi dahilinde gerçekleştirmesi esastır."}
          </p>
        </section>

        <section className="card p-5 sm:p-6 space-y-3">
          <h2 className="font-medium text-base">
            {isEn
              ? "7. Your Rights under KVKK Art. 11 & GDPR (Export & Erasure)"
              : "7. KVKK Madde 11 ve GDPR Kapsamındaki Haklarınız (Veri İndirme ve Silme)"}
          </h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {isEn
              ? "You have the right to learn whether your data is processed, request information, rectify inaccurate data, export your records in machine-readable format, withdraw consent, and request immediate erasure."
              : "KVKK Madde 11 uyarınca kişisel verilerinizin işlenip işlenmediğini öğrenme, bilgi talep etme, amacına uygun kullanılıp kullanılmadığını öğrenme, yurt içinde/yurt dışında aktarıldığı üçüncü kişileri bilme, düzeltilmesini veya silinmesini isteme ve zararın giderilmesini talep etme haklarına sahipsiniz."}
          </p>

          {session?.user ? (
            <div className="space-y-3 pt-1">
              <div className="flex flex-wrap gap-2.5">
                <button type="button" disabled={exporting} onClick={exportData} className="btn-secondary text-xs">
                  <Download className="h-3.5 w-3.5" strokeWidth={1.6} />
                  <span>{exporting ? "..." : isEn ? "Download My Data (JSON)" : "Verilerimi İndir (JSON)"}</span>
                </button>
                {!confirming && (
                  <button
                    type="button"
                    className="btn-secondary text-xs"
                    onClick={() => setConfirming(true)}
                    style={{ color: "var(--bad)", borderColor: "color-mix(in srgb, var(--bad) 35%, transparent)" }}
                  >
                    <Trash2 className="h-3.5 w-3.5" strokeWidth={1.6} />
                    <span>{isEn ? "Delete My Account & All Data" : "Hesabımı ve Tüm Verilerimi Sil"}</span>
                  </button>
                )}
              </div>

              {confirming && (
                <div
                  className="rounded-xl border p-4 space-y-3"
                  style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)" }}
                >
                  <p className="text-xs font-medium" style={{ color: "var(--bad)" }}>
                    {isEn
                      ? "This permanently deletes your account, uploaded images, saved solutions, and chat history. Are you sure?"
                      : "Bu işlem hesabınızı, yüklediğiniz görselleri, kaydettiğiniz tüm çözümleri ve sohbet geçmişinizi kalıcı olarak siler. Onaylıyor musunuz?"}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={deleting}
                      onClick={deleteAll}
                      className="btn-primary text-xs py-2"
                      style={{ backgroundColor: "var(--bad)", color: "#fff" }}
                    >
                      {deleting ? "..." : isEn ? "Yes, delete permanently" : "Evet, kalıcı olarak sil"}
                    </button>
                    <button type="button" className="btn-secondary text-xs py-2" onClick={() => setConfirming(false)}>
                      {isEn ? "Cancel" : "Vazgeç"}
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              {isEn
                ? "Sign in to export or delete saved account data. Guest uploads and unsaved solutions expire and are deleted automatically after 1 hour."
                : "Kayıtlı hesap verilerinizi JSON olarak indirmek veya hesabınızı silmek için giriş yapabilirsiniz. Misafir görselleri ve kaydedilmemiş çözümler 1 saat sonunda otomatik olarak imha edilir."}
            </p>
          )}

          {status && (
            <p className="text-xs font-medium" style={{ color: status.ok ? "var(--ok)" : "var(--bad)" }}>
              {status.msg}
            </p>
          )}
        </section>
      </main>
    </div>
  );
}
