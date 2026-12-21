"use client";

import { useState } from "react";
import Link from "next/link";
import { useLocale } from "next-intl";
import { ArrowLeft, ShieldCheck, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { authClient } from "@/lib/auth-client";

export default function PrivacyPage() {
  const locale = useLocale() === "en" ? "en" : "tr";
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";
  const { data: session } = authClient.useSession();
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [status, setStatus] = useState<{ ok: boolean; msg: string } | null>(null);

  const deleteAll = async () => {
    setDeleting(true);
    try {
      const res = await fetch("/api/privacy", { method: "DELETE" });
      if (res.ok) {
        setStatus({
          ok: true,
          msg: isEn ? "Your account and saved data have been deleted." : "Verileriniz ve hesabınız kalıcı olarak silindi.",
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
              <span>{isEn ? "Privacy & GDPR/KVKK Notice" : "KVKK ve GDPR Aydınlatma Metni"}</span>
            </h1>
          </div>
          <Link href={prefix || "/"} className="btn-secondary text-xs">
            <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.6} />
            <span>{isEn ? "Home" : "Ana Sayfa"}</span>
          </Link>
        </div>

        <section className="card p-5 sm:p-6 space-y-2.5">
          <h2 className="font-medium text-base">{isEn ? "1. Data Processed & Purpose" : "1. İşlenen Veriler ve Amaç"}</h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {isEn
              ? "AdimAdim AI processes uploaded question images strictly to read the text/visuals and generate step-by-step educational solutions across all school subjects. If you sign in (with email or Google), your name and email address are stored solely for session and quota management. Guest IP addresses are never stored raw; only a daily salted HMAC hash is used for rate limiting."
              : "AdimAdim AI, yüklediğiniz ders sorusu görsellerini yalnızca soruyu okumak, görsel öğeleri çıkarmak ve tüm derslerde adım adım çözüm üretmek amacıyla işler. E-posta veya Google ile giriş yaptığınızda adınız ve e-posta adresiniz yalnızca oturum ve kota yönetimi için saklanır. Misafir IP adresleri ham olarak kaydedilmez; yalnızca günlük tuzlu HMAC özeti kota kontrolü amacıyla kullanılır."}
          </p>
        </section>

        <section className="card p-5 sm:p-6 space-y-2.5">
          <h2 className="font-medium text-base">{isEn ? "2. Retention & Automatic Deletion" : "2. Saklama Süresi ve Otomatik Silme"}</h2>
          <ul className="list-disc pl-5 space-y-1.5" style={{ color: "var(--text-secondary)" }}>
            <li>
              {isEn
                ? "Guest images and unsaved solutions are automatically deleted within 1 hour."
                : "Misafir görselleri ve kaydedilmemiş çözümler en geç 1 saat içinde otomatik olarak silinir."}
            </li>
            <li>
              {isEn
                ? "EXIF/GPS location metadata is permanently stripped during re-encoding on upload."
                : "EXIF/GPS konum verileri yükleme anında yeniden kodlama sırasında kalıcı olarak temizlenir."}
            </li>
            <li>
              {isEn
                ? "Application logs never contain personal data, emails, ID numbers, question text, or images."
                : "Log kayıtlarında kişisel veri, e-posta, kimlik numarası, soru metni veya görsel bulunmaz."}
            </li>
          </ul>
        </section>

        <section className="card p-5 sm:p-6 space-y-3">
          <h2 className="font-medium text-base">{isEn ? "3. Your Rights & Data Deletion" : "3. Haklarınız ve Veri Silme"}</h2>
          <p style={{ color: "var(--text-secondary)" }}>
            {isEn
              ? "You can exercise your GDPR/KVKK access and erasure rights directly below."
              : "KVKK Madde 11 ve GDPR kapsamındaki erişim, düzeltme ve silme haklarınızı aşağıdan doğrudan kullanabilirsiniz."}
          </p>

          {session?.user ? (
            !confirming ? (
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={() => setConfirming(true)}
                style={{ color: "var(--bad)", borderColor: "color-mix(in srgb, var(--bad) 35%, transparent)" }}
              >
                <Trash2 className="h-3.5 w-3.5" strokeWidth={1.6} />
                <span>{isEn ? "Delete my account & all data" : "Hesabımı ve Tüm Verilerimi Sil"}</span>
              </button>
            ) : (
              <div
                className="rounded-xl border p-4 space-y-3"
                style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)" }}
              >
                <p className="text-xs font-medium" style={{ color: "var(--bad)" }}>
                  {isEn
                    ? "This permanently deletes your account and all saved solutions. Are you sure?"
                    : "Bu işlem hesabınızı ve kaydettiğiniz tüm çözümleri kalıcı olarak siler. Onaylıyor musunuz?"}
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
            )
          ) : (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              {isEn
                ? "Sign in to delete saved account data. Guest uploads are automatically deleted within 1 hour."
                : "Kayıtlı veri silme işlemi için giriş yapmanız gerekir. Misafir verileri 1 saat içinde zaten silinir."}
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
