"use client";

import { useState } from "react";
import Link from "next/link";
import { authClient } from "@/lib/auth-client";

export default function PrivacyPage() {
  const { data: session } = authClient.useSession();
  const [status, setStatus] = useState<string | null>(null);

  const deleteAll = async () => {
    if (!confirm("Hesabınız ve kaydedilmiş tüm verileriniz kalıcı olarak silinecek. Onaylıyor musunuz?")) return;
    const res = await fetch("/api/privacy", { method: "DELETE" });
    if (res.ok) {
      setStatus("Verileriniz ve hesabınız silindi.");
      await authClient.signOut();
    } else {
      setStatus("Silme işlemi sırasında hata oluştu.");
    }
  };

  return (
    <main className="mx-auto max-w-3xl p-4 sm:p-8 space-y-6 text-sm leading-relaxed">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">KVKK ve GDPR Aydınlatma Metni</h1>
        <Link href="/" className="btn-secondary text-xs">
          ← Ana Sayfa
        </Link>
      </div>

      <section className="card p-5 space-y-2">
        <h2 className="font-bold">1. İşlenen Veriler ve Amaç</h2>
        <p>
          AdimAdim AI, yüklediğiniz matematik/fizik/kimya sorusu görsellerini yalnızca soruyu okumak, görsel öğeleri
          çıkarmak ve adım adım çözüm üretmek amacıyla işler. Hesap oluşturursanız e-posta adresiniz oturum ve kota
          yönetimi için saklanır. Misafir IP adresleri ham olarak kaydedilmez; yalnızca günlük tuzlu HMAC özeti kota
          kontrolü amacıyla kullanılır.
        </p>
      </section>

      <section className="card p-5 space-y-2">
        <h2 className="font-bold">2. Saklama Süresi ve Otomatik Silme</h2>
        <ul className="list-disc pl-5 space-y-1">
          <li>Misafir görselleri ve kaydedilmemiş çözümler en geç <strong>1 saat</strong> içinde otomatik olarak silinir.</li>
          <li>EXIF/GPS konum verileri yükleme anında yeniden kodlama sırasında kalıcı olarak temizlenir.</li>
          <li>Log kayıtlarında kişisel veri, e-posta, kimlik numarası, soru metni veya görsel bulunmaz.</li>
        </ul>
      </section>

      <section className="card p-5 space-y-2">
        <h2 className="font-bold">3. Haklarınız ve Veri Silme</h2>
        <p>
          KVKK Madde 11 ve GDPR kapsamındaki erişim, düzeltme ve silme haklarınızı aşağıdan doğrudan kullanabilirsiniz.
        </p>
        {session?.user ? (
          <button type="button" className="btn-secondary text-xs mt-2" onClick={deleteAll} style={{ color: "var(--bad)" }}>
            Hesabımı ve Tüm Verilerimi Sil
          </button>
        ) : (
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            Kayıtlı veri silme işlemi için giriş yapmanız gerekir. Misafir verileri 1 saat içinde zaten silinir.
          </p>
        )}
        {status && <p className="text-xs font-semibold pt-1">{status}</p>}
      </section>
    </main>
  );
}
