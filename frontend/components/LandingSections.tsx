"use client";

import { memo, useState } from "react";
import Link from "next/link";
import { useLocale } from "next-intl";
import { ArrowRight, CheckCircle2, Compass, ShieldCheck } from "lucide-react";
import type { ExtractedQuestion } from "@/lib/schemas";
import { MathBlock } from "./MathBlock";
import { RichMathText } from "./RichMathText";

type SpecimenKey = "geometry" | "physics" | "turkish";

function GeometryDiagram() {
  return (
    <svg
      viewBox="0 0 240 120"
      className="w-full h-28"
      aria-hidden="true"
      fill="none"
    >
      <polygon
        points="36,98 196,98 36,24"
        stroke="currentColor"
        strokeWidth="1.6"
        fill="color-mix(in srgb, var(--accent) 7%, transparent)"
      />
      <polyline points="36,84 50,84 50,98" stroke="currentColor" strokeWidth="1.3" />
      <text x="22" y="24" fill="currentColor" fontSize="12" fontFamily="serif">A</text>
      <text x="22" y="104" fill="currentColor" fontSize="12" fontFamily="serif">B</text>
      <text x="203" y="104" fill="currentColor" fontSize="12" fontFamily="serif">C</text>
      <text x="29" y="64" textAnchor="end" fill="currentColor" fontSize="11" fontFamily="monospace">6 cm</text>
      <text x="106" y="114" fill="currentColor" fontSize="11" fontFamily="monospace">8 cm</text>
      <text x="118" y="54" fill="var(--accent)" fontSize="12" fontWeight="600" fontFamily="monospace">x = ?</text>
    </svg>
  );
}

function VelocityGraphDiagram() {
  return (
    <svg
      viewBox="0 0 240 120"
      className="w-full h-28"
      aria-hidden="true"
      fill="none"
    >
      <polygon
        points="38,96 38,48 138,32 138,96"
        fill="color-mix(in srgb, var(--ok) 11%, transparent)"
      />
      <line x1="38" y1="16" x2="38" y2="100" stroke="currentColor" strokeWidth="1.4" />
      <line x1="34" y1="96" x2="214" y2="96" stroke="currentColor" strokeWidth="1.4" />
      <polyline points="38,48 138,32 192,32" stroke="var(--accent)" strokeWidth="2" />
      <line x1="138" y1="32" x2="138" y2="96" stroke="currentColor" strokeDasharray="3 3" strokeWidth="1.1" />
      <text x="12" y="22" fill="currentColor" fontSize="10" fontFamily="monospace">v(m/s)</text>
      <text x="18" y="51" fill="currentColor" fontSize="10" fontFamily="monospace">10</text>
      <text x="18" y="35" fill="currentColor" fontSize="10" fontFamily="monospace">20</text>
      <text x="133" y="111" fill="currentColor" fontSize="10" fontFamily="monospace">4</text>
      <text x="198" y="111" fill="currentColor" fontSize="10" fontFamily="monospace">t(s)</text>
    </svg>
  );
}

export const HeroSpecimen = memo(function HeroSpecimen({ onPick }: { onPick: (q: ExtractedQuestion) => void }) {
  const isEn = useLocale() === "en";
  const [tab, setTab] = useState<SpecimenKey>("geometry");

  const tabs: Array<{ id: SpecimenKey; label: string }> = isEn
    ? [
        { id: "geometry", label: "Geometry" },
        { id: "physics", label: "Physics Graph" },
        { id: "turkish", label: "Reading" },
      ]
    : [
        { id: "geometry", label: "Geometri" },
        { id: "physics", label: "Fizik Grafiği" },
        { id: "turkish", label: "Türkçe Paragraf" },
      ];

  const specimens: Record<
    SpecimenKey,
    {
      subjectMeta: string;
      questionText: string;
      stepTitle: string;
      whyText: string;
      stepExplanation: string;
      latex: string;
      badge: string;
      verified: boolean;
      questionObj: ExtractedQuestion;
    }
  > = {
    geometry: {
      subjectMeta: isEn ? "Geometry · Right triangle" : "Matematik · Dik üçgende uzunluk",
      questionText: isEn
        ? "In right triangle $ABC$ with $\\angle B = 90^\\circ$, $|AB| = 6\\text{ cm}$ and $|BC| = 8\\text{ cm}$. Find $|AC| = x$."
        : "$\\angle B = 90^\\circ$ olan $ABC$ dik üçgeninde $|AB| = 6\\text{ cm}$ ve $|BC| = 8\\text{ cm}$ ise $|AC| = x$ kaç cm'dir?",
      stepTitle: isEn ? "Apply the Pythagorean theorem" : "Hipotenüsü Pisagor bağıntısıyla kurma",
      whyText: isEn
        ? "Two perpendicular legs are known, so their squares sum directly to the hypotenuse squared."
        : "Dik kenarların ikisi de bilindiği için kareleri toplamı doğrudan $90^\\circ$ karşısındaki hipotenüsün karesini verir.",
      stepExplanation: isEn
        ? "Substitute $6$ and $8$ for the legs: $x^2 = 36 + 64 = 100$, and since length is positive, $x = 10\\text{ cm}$."
        : "Dik kenarları yerine koyduğumuzda $x^2 = 36 + 64 = 100$ olur; uzunluk pozitif olduğundan $x = 10\\text{ cm}$ bulunur.",
      latex: "x^2 = 6^2 + 8^2 = 100 \\implies x = 10\\text{ cm}",
      badge: isEn ? "Verified · SymPy" : "Doğrulandı · SymPy",
      verified: true,
      questionObj: {
        id: "spec-geo",
        latex: "$\\angle B = 90^\\circ$ olan $ABC$ dik üçgeninde $|AB| = 6\\text{ cm}$ ve $|BC| = 8\\text{ cm}$ ise $|AC|$ kaç cm'dir?",
        plain_text: "B açısı 90 derece olan ABC dik üçgeninde |AB| = 6 cm ve |BC| = 8 cm ise |AC| kaç cm'dir?",
        subject: "math",
        topic: "Dik Üçgen ve Pisagor Bağıntısı",
        difficulty: "easy",
        confidence: 0.98,
        warnings: [],
        parts: [],
        choices: [],
        visual_data: null,
      },
    },
    physics: {
      subjectMeta: isEn ? "Physics · Velocity-time graph" : "Fizik · Hız-zaman grafiği okuma",
      questionText: isEn
        ? "A car accelerates linearly from $v_0 = 10\\text{ m/s}$ to $20\\text{ m/s}$ in $4\\text{ s}$. Find its displacement."
        : "Doğrusal yolda hızı $4\\text{ s}$ içinde $10\\text{ m/s}$'den $20\\text{ m/s}$'ye düzgün artan aracın aldığı yol kaç metredir?",
      stepTitle: isEn ? "Compute the trapezoid area under v-t" : "Grafiğin altındaki yamuk alanını hesaplama",
      whyText: isEn
        ? "The area between a velocity-time curve and the time axis equals displacement."
        : "Hız-zaman grafiğinin zaman ekseniyle arasında kalan alan doğrudan yer değiştirmeyi verir.",
      stepExplanation: isEn
        ? "Average the parallel bases $(10 + 20)/2 = 15\\text{ m/s}$ and multiply by $\\Delta t = 4\\text{ s}$ to get $60\\text{ m}$."
        : "Alt ve üst taban hızlarının ortalamasını $(10 + 20)/2 = 15\\text{ m/s}$ bulup $\\Delta t = 4\\text{ s}$ ile çarptığımızda $\\Delta x = 60\\text{ m}$ elde edilir.",
      latex: "\\Delta x = \\frac{10 + 20}{2} \\cdot 4 = 60\\text{ m}",
      badge: isEn ? "Verified · pint units" : "Doğrulandı · pint birim kontrolü",
      verified: true,
      questionObj: {
        id: "spec-phys",
        latex: "Doğrusal bir yolda ilk hızı $v_0 = 10\\text{ m/s}$ olan bir aracın hızı $4\\text{ s}$ sonunda düzgün artarak $20\\text{ m/s}$ oluyor. Aracın bu sürede aldığı yol kaç metredir?",
        plain_text: "Doğrusal bir yolda ilk hızı 10 m/s olan bir aracın hızı 4 s sonunda düzgün artarak 20 m/s oluyor. Aracın bu sürede aldığı yol kaç metredir?",
        subject: "physics",
        topic: "Bir Boyutta Sabit İvmeli Hareket",
        difficulty: "easy",
        confidence: 0.97,
        warnings: [],
        parts: [],
        choices: [],
        visual_data: null,
      },
    },
    turkish: {
      subjectMeta: isEn ? "Turkish · Negative question stem" : "Türkçe · Olumsuz soru kökü analizi",
      questionText: isEn
        ? "“True criticism illuminates blind spots without breaking the author's courage.” Which inference CANNOT be made?"
        : "“Gerçek eleştiri, yazarın cesaretini kırmadan metnin kör noktalarını görünür kılar.” cümlesinden hangisi çıkarılamaz?",
      stepTitle: isEn ? "Anchor each claim against text boundaries" : "Metindeki kesin yargı sınırlarını belirleme",
      whyText: isEn
        ? "Negative stems ('cannot be inferred') test statements that go beyond what the sentence actually states."
        : "Olumsuz soru köklerinde ('çıkarılamaz') metinde hiç değinilmeyen veya aşırı genelleme içeren seçenek aranır.",
      stepExplanation: isEn
        ? "Constructive guidance and revealing flaws are explicitly stated; any claim comparing sales or popularity lies outside the text."
        : "Cümlede yapıcı tutum ('cesaretini kırmadan') ve eksikleri gösterme ('kör noktaları görünür kılma') vardır; okur sayısı veya popülerlik yargısı metinden çıkarılamaz.",
      latex: "",
      badge: isEn ? "Textual proof · Honest unverified badge" : "Kanıt eşleşmesi · Sayısal olmayan soruda dürüst rozet",
      verified: false,
      questionObj: {
        id: "spec-tr",
        latex: "“Gerçek eleştiri, yazarın cesaretini kırmadan metnin kör noktalarını görünür kılar.” Bu cümleden aşağıdakilerden hangisi kesin olarak çıkarılabilir?",
        plain_text: "“Gerçek eleştiri, yazarın cesaretini kırmadan metnin kör noktalarını görünür kılar.” Bu cümleden ne çıkarılabilir?",
        subject: "turkish",
        topic: "Cümlede Anlam ve Kesin Yargı",
        difficulty: "medium",
        confidence: 0.97,
        warnings: [],
        parts: [],
        choices: [],
        visual_data: null,
      },
    },
  };

  const active = specimens[tab];

  return (
    <aside
      className="card p-5 sm:p-6 space-y-4"
      aria-label={isEn ? "Worked solution preview" : "Örnek çözüm yaprağı"}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b" style={{ borderColor: "var(--border)" }}>
        <h2 className="text-sm font-medium" style={{ color: "var(--text)" }}>
          {isEn ? "Inside a solved worksheet" : "Çözüm yaprağı önizlemesi"}
        </h2>
        <div className="flex flex-wrap max-w-full rounded-lg p-0.5 border gap-0.5" style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}>
          {tabs.map((t) => {
            const selected = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className="rounded-md px-2.5 py-1 text-xs font-medium transition-colors"
                style={{
                  backgroundColor: selected ? "var(--surface)" : "transparent",
                  color: selected ? "var(--text)" : "var(--text-secondary)",
                }}
              >
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
            {active.subjectMeta}
          </span>
          <span
            className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium border"
            style={{
              backgroundColor: active.verified ? "var(--ok-soft)" : "var(--surface-muted)",
              color: active.verified ? "var(--ok)" : "var(--text-secondary)",
              borderColor: "color-mix(in srgb, currentColor 24%, transparent)",
            }}
          >
            {active.verified && <CheckCircle2 className="h-3 w-3 shrink-0" strokeWidth={1.7} aria-hidden="true" />}
            <span>{active.badge}</span>
          </span>
        </div>

        {(tab === "geometry" || tab === "physics") && (
          <div
            className="rounded-xl border px-3 py-2"
            style={{
              borderColor: "var(--border)",
              backgroundColor: "var(--surface-muted)",
              color: "var(--text-secondary)",
            }}
          >
            {tab === "geometry" ? <GeometryDiagram /> : <VelocityGraphDiagram />}
          </div>
        )}

        <div className="text-sm leading-relaxed" style={{ color: "var(--text)" }}>
          <RichMathText text={active.questionText} />
        </div>

        <div
          className="rounded-xl border p-3.5 space-y-2.5"
          style={{ borderColor: "var(--border)", backgroundColor: "var(--surface-muted)" }}
        >
          <div className="flex items-center gap-2 text-xs font-semibold" style={{ color: "var(--text)" }}>
            <span
              className="font-mono-num inline-flex h-5 w-5 items-center justify-center rounded-full border text-[11px]"
              style={{ borderColor: "var(--border-strong)", backgroundColor: "var(--surface)", color: "var(--accent)" }}
            >
              1
            </span>
            <span>{active.stepTitle}</span>
          </div>

          <div className="flex items-start gap-2 text-xs leading-relaxed" style={{ color: "var(--text)" }}>
            <Compass className="h-3.5 w-3.5 shrink-0 mt-0.5" strokeWidth={1.7} style={{ color: "var(--accent)" }} aria-hidden="true" />
            <p>
              <strong className="font-semibold mr-1" style={{ color: "var(--accent)" }}>
                {isEn ? "Why this step:" : "Neden bu adım:"}
              </strong>
              <RichMathText text={active.whyText} />
            </p>
          </div>

          <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            <RichMathText text={active.stepExplanation} />
          </p>

          {active.latex && (
            <div
              className="rounded-lg px-3 py-2 text-sm overflow-x-auto border"
              style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
            >
              <MathBlock latex={active.latex} display={false} />
            </div>
          )}
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 pt-1">
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {isEn ? "Short · Detailed · Socratic Tutor modes" : "Kısa · Detaylı · Sokratik Öğretici mod"}
        </span>
        <button
          type="button"
          onClick={() => onPick(active.questionObj)}
          className="btn-ghost text-xs py-1.5 px-2.5"
          style={{ color: "var(--accent)" }}
        >
          <span>{isEn ? "Open in solver" : "Çözücüde dene"}</span>
          <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
        </button>
      </div>
    </aside>
  );
});

export const LandingGuide = memo(function LandingGuide({ isSignedIn }: { isSignedIn: boolean }) {
  const locale = useLocale() === "en" ? "en" : "tr";
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";

  const pipelineRows = isEn
    ? [
        {
          step: "1",
          title: "Optical cleanup & scribble separation",
          detail:
            "Tilted notebook pages are deskewed, phone shadows are leveled, EXIF GPS metadata is stripped, and student pencil markings on printed test booklets are ignored.",
        },
        {
          step: "2",
          title: "Editable visual & text review before solving",
          detail:
            "Graph axes (calibrated with OpenCV), geometry marks, DC circuit nodes, and chemical structures (checked via RDKit) appear in an editable panel so misread symbols never ruin a solution.",
        },
        {
          step: "3",
          title: "Step-by-step reasoning, not answer dumping",
          detail:
            "Every step states why that move is chosen, shows intermediate substitutions, eliminates A–E distractors one by one, and offers a Socratic Tutor mode that reveals hints before answers.",
        },
        {
          step: "4",
          title: "Independent symbolic & unit verification",
          detail:
            "AI never grades itself. Equations are re-solved in SymPy, units in pint, circuits with Kirchhoff MNA, and reactions by atom conservation. Non-computable verbal items stay honestly labeled Unverified.",
        },
      ]
    : [
        {
          step: "1",
          title: "Görüntü düzeltme ve kalem karalamalarını ayıklama",
          detail:
            "Eğik çekilen sayfa satırları otomatik düzeltilir, telefon gölgesi dengelenir, EXIF konum verisi kazınır ve basılı test üzerindeki öğrenci kalem işlemleri ayrıştırılır.",
        },
        {
          step: "2",
          title: "Çözümden önce düzenlenebilir okuma ve şekil kontrolü",
          detail:
            "OpenCV ile kalibre edilen grafik eksenleri, geometri diklik/eşitlik işaretleri, devre düğümleri ve RDKit molekül formülleri onay ekranında açılır; hatalı okunan tek bir üs bile düzeltilebilir.",
        },
        {
          step: "3",
          title: "Ezber cevap değil, her adımda 'neden' açıklaması",
          detail:
            "Ara cebirsel geçişler atlanmaz; A–E şıklarının her biri hangi çeldiriciye düştüğüyle açıklanır. İstersen Öğretici modda cevabı gizleyip ipucuyla kendin ilerlersin.",
        },
        {
          step: "4",
          title: "Bağımsız matematiksel ve fiziksel doğrulama kuralı",
          detail:
            "Dil modelinin kendi cevabına 'doğru' demesine güvenilmez; SymPy, pint birim kontrolü, Kirchhoff devre çözücü ve atom korunumu bağımsız çalışır. Sayısal doğrulanamayan sözel sorular dürüstçe işaretlenir.",
        },
      ];

  const subjectGroups = isEn
    ? [
        {
          heading: "Quantitative & Science",
          items: "Mathematics, Geometry, Physics, Chemistry, Biology — equations, derivatives/integrals, kinematics, free-body & DC circuits, stoichiometry, genetics.",
        },
        {
          heading: "Verbal, Humanities & Languages",
          items: "Turkish & Literature, History, Geography, Philosophy/Logic, English — paragraph inference, negative stems, grammar morphology, map/table reading.",
        },
        {
          heading: "Supported Visual Diagrams",
          items: "Coordinate & motion graphs (v-t, x-t), titration & energy curves, geometric figures, circuit schematics, Lewis/organic structures, multi-part (a)(b)(c) & I-II-III items.",
        },
      ]
    : [
        {
          heading: "Sayısal ve Fen Bilimleri",
          items: "Matematik, Geometri, Fizik, Kimya, Biyoloji — cebir, türev-integral, olasılık, kinematik, kuvvet ve DC elektrik devreleri, stokiyometri, pH, kalıtım.",
        },
        {
          heading: "Sözel, Eşit Ağırlık ve Yabancı Dil",
          items: "Türkçe ve Edebiyat, Tarih, Coğrafya, Felsefe/Mantık, İngilizce — paragraf ana/yardımcı düşünce, olumsuz soru kökleri, ses ve ek bilgisi, harita ve tablo yorumu.",
        },
        {
          heading: "Okunabilen Görsel ve Şekil Türleri",
          items: "Fonksiyon, hız-zaman ve titrasyon grafikleri, üçgen/çember çizimleri, serbest cisim ve devre şemaları, organik molekül yapıları, (a)-(b)-(c) ve I-II-III öncüllü sorular.",
        },
      ];

  return (
    <div className="space-y-10 pt-4">
      <section
        aria-labelledby="how-it-works-heading"
        className="card below-fold-section p-6 sm:p-8 space-y-6"
      >
        <div className="max-w-2xl space-y-1.5">
          <h2 id="how-it-works-heading" className="font-display text-2xl sm:text-[1.65rem] font-medium tracking-tight">
            {isEn ? "How a question moves from photo to verified proof" : "Fotoğraftan doğrulanmış çözüme çalışma sırası"}
          </h2>
          <p className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
            {isEn
              ? "Designed as a transparent study workbench so you can inspect both how the photo was read and how the final answer was checked."
              : "Sistem kapalı bir kutu gibi çalışmaz; sorunun nasıl okunduğunu ve sonucun hangi araçla kontrol edildiğini her aşamada açıkça gösterir."}
          </p>
        </div>

        <dl className="divide-y border-t" style={{ borderColor: "var(--border)" }}>
          {pipelineRows.map((row) => (
            <div
              key={row.step}
              className="py-4 first:pt-4 last:pb-0 grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-6 items-baseline"
              style={{ borderColor: "var(--border)" }}
            >
              <dt className="md:col-span-4 flex items-baseline gap-3 font-medium text-sm" style={{ color: "var(--text)" }}>
                <span className="font-mono-num text-xs font-semibold w-5 shrink-0" style={{ color: "var(--accent)" }}>
                  {row.step}.
                </span>
                <span>{row.title}</span>
              </dt>
              <dd className="md:col-span-8 text-sm leading-relaxed pl-8 md:pl-0" style={{ color: "var(--text-secondary)" }}>
                {row.detail}
              </dd>
            </div>
          ))}
        </dl>
      </section>

      <section
        aria-labelledby="coverage-and-access-heading"
        className="below-fold-section grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch"
      >
        <div className="lg:col-span-7 card p-6 sm:p-7 space-y-5">
          <div className="space-y-1">
            <h2 id="coverage-and-access-heading" className="font-display text-xl sm:text-2xl font-medium tracking-tight">
              {isEn ? "Covered subjects & visual formats" : "Kapsanan dersler ve görsel türleri"}
            </h2>
            <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
              {isEn
                ? "Built for Turkish school curricula and TYT, AYT, LGS coursework, with full English support."
                : "Lise ve ortaokul müfredatı ile TYT, AYT ve LGS soru kalıplarına uyumlu; Türkçe ve İngilizce yanıt desteğiyle."}
            </p>
          </div>

          <div className="space-y-4">
            {subjectGroups.map((g) => (
              <div key={g.heading} className="space-y-1 pt-3 border-t first:border-t-0 first:pt-0" style={{ borderColor: "var(--border)" }}>
                <h3 className="text-sm font-medium" style={{ color: "var(--text)" }}>
                  {g.heading}
                </h3>
                <p className="text-xs sm:text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {g.items}
                </p>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-5 card p-6 sm:p-7 flex flex-col justify-between space-y-5">
          <div className="space-y-4">
            <div className="space-y-1">
              <h2 className="font-display text-xl sm:text-2xl font-medium tracking-tight">
                {isEn ? "Usage limits & privacy" : "Kullanım sınırları ve gizlilik"}
              </h2>
              <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
                {isEn
                  ? "No credit card, no ad trackers, and automatic 1-hour erasure for guest photos."
                  : "Reklam veya izleme çerezi kullanılmaz; kayıt olmadan doğrudan soru çözebilirsin."}
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}>
                    <th className="py-2 pr-2 text-left font-medium">{isEn ? "Feature" : "Özellik"}</th>
                    <th className="py-2 px-2 text-right font-medium">{isEn ? "Guest" : "Misafir"}</th>
                    <th className="py-2 pl-2 text-right font-medium" style={{ color: "var(--accent)" }}>
                      {isEn ? "Free Account" : "Ücretsiz Hesap"}
                    </th>
                  </tr>
                </thead>
                <tbody className="font-mono-num" style={{ color: "var(--text-secondary)" }}>
                  <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                    <td className="py-2.5 pr-2 font-sans">{isEn ? "Daily step-by-step solves" : "Günlük soru çözümü"}</td>
                    <td className="py-2.5 px-2 text-right">5</td>
                    <td className="py-2.5 pl-2 text-right font-semibold" style={{ color: "var(--text)" }}>50</td>
                  </tr>
                  <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                    <td className="py-2.5 pr-2 font-sans">{isEn ? "Simple math/unit local solve" : "Basit işlem yerel motor"}</td>
                    <td className="py-2.5 px-2 text-right">0 token</td>
                    <td className="py-2.5 pl-2 text-right font-semibold" style={{ color: "var(--text)" }}>0 token</td>
                  </tr>
                  <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                    <td className="py-2.5 pr-2 font-sans">{isEn ? "Max file size (Photo / PDF)" : "Maksimum dosya boyutu"}</td>
                    <td className="py-2.5 px-2 text-right">10 MB</td>
                    <td className="py-2.5 pl-2 text-right font-semibold" style={{ color: "var(--text)" }}>10 MB</td>
                  </tr>
                  <tr className="border-b" style={{ borderColor: "var(--border)" }}>
                    <td className="py-2.5 pr-2 font-sans">{isEn ? "Archive & image retention" : "Arşiv ve görsel saklama"}</td>
                    <td className="py-2.5 px-2 text-right font-sans">{isEn ? "1h auto-delete" : "1 saatte imha"}</td>
                    <td className="py-2.5 pl-2 text-right font-sans" style={{ color: "var(--text)" }}>
                      {isEn ? "1 day (24h)" : "1 gün (24 sa)"}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-2 font-sans">{isEn ? "Saved chat & JSON export" : "Sohbet geçmişi & veri indirme"}</td>
                    <td className="py-2.5 px-2 text-right">—</td>
                    <td className="py-2.5 pl-2 text-right font-sans" style={{ color: "var(--text)" }}>
                      {isEn ? "Included" : "Dahil"}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t" style={{ borderColor: "var(--border)" }}>
            <Link href={`${prefix}/privacy`} className="inline-flex items-center gap-1.5 text-xs underline underline-offset-2" style={{ color: "var(--text-secondary)" }}>
              <ShieldCheck className="h-3.5 w-3.5 shrink-0" strokeWidth={1.6} aria-hidden="true" />
              <span>{isEn ? "KVKK & GDPR Notice" : "KVKK Aydınlatma Metni"}</span>
            </Link>
            {isSignedIn ? (
              <Link href={`${prefix}/account`} className="btn-secondary text-xs py-2 px-3">
                <span>{isEn ? "My Solved Questions" : "Çözdüğüm Sorular"}</span>
                <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
              </Link>
            ) : (
              <Link href={`${prefix}/login`} className="btn-secondary text-xs py-2 px-3">
                <span>{isEn ? "Sign in / Create account" : "Giriş Yap / Hesap Aç"}</span>
                <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
              </Link>
            )}
          </div>
        </div>
      </section>
    </div>
  );
});
