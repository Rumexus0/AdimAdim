"use client";

import { useCallback, useEffect, useReducer, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { AlertCircle, ArrowLeft, RotateCcw } from "lucide-react";
import { authClient } from "@/lib/auth-client";
import { flowReducer, initialFlowState, type UploadInfo } from "@/lib/flow";
import { subjectLabel, type Locale } from "@/lib/labels";
import { consumeSSE } from "@/lib/sse";
import type { ExtractedQuestion, ExtractionResult, FinalPayload, Mode, Step, Verification } from "@/lib/schemas";
import { ConsentDialog } from "./ConsentDialog";
import { ExampleGallery } from "./ExampleGallery";
import { HeroSpecimen, LandingGuide } from "./LandingSections";
import { PageHeader } from "./PageHeader";
import { RichMathText } from "./RichMathText";
import { StepSkeleton } from "./Skeletons";
import { Uploader } from "./Uploader";

const CropStep = dynamic(() => import("./CropStep").then((m) => m.CropStep), {
  loading: () => <StepSkeleton count={1} />,
});
const ExtractionReview = dynamic(() => import("./ExtractionReview").then((m) => m.ExtractionReview), {
  loading: () => <StepSkeleton count={2} />,
});
const ResultView = dynamic(() => import("./ResultView").then((m) => m.ResultView), {
  loading: () => <StepSkeleton count={2} />,
});
const ChatPanel = dynamic(() => import("./ChatPanel").then((m) => m.ChatPanel));
const FeedbackBar = dynamic(() => import("./FeedbackBar").then((m) => m.FeedbackBar));

function inferSubject(
  text: string
): "math" | "physics" | "chemistry" | "biology" | "turkish" | "history" | "geography" | "philosophy" | "english" | "other" {
  const l = text.toLowerCase();
  if (/(hücre|mitoz|mayoz|dna|rna|enzim|atp|kalıtım|genotip|fenotip|fotosentez|solunum|ekosistem|hormon|organel|dokular|bakteri|virüs|protein sentezi|sinir sistemi)/.test(l)) return "biology";
  if (/(paragraf|ana düşünce|yardımcı düşünce|yazar|anlatım|noktalama|yazım|fiilimsi|özne|yüklem|sözcük türü|edebiyat|şiir|roman|deyim|atasözü|ses olayı)/.test(l)) return "turkish";
  if (/(osmanlı|atatürk|kurtuluş savaşı|tbmm|antlaşma|devlet|imparatorluk|savaş|inkılap|çağ|uygarlık|tarih|lozan|fransız ihtilali)/.test(l)) return "history";
  if (/(iklim|enlem|boylam|ölçek|harita|izohips|nüfus|göç|akarsu|dağ|plato|toprak|muson|rüzgâr|yağış|ekvator|coğrafya)/.test(l)) return "geography";
  if (/(felsefe|ontoloji|epistemoloji|etik|estetik|mantık|argüman|önerme|sokrates|platon|aristoteles|descartes|kant|varlık felsefesi|bilgi felsefesi)/.test(l)) return "philosophy";
  if (/(choose the correct|fill in the blank|passage|according to|underline|grammar|tense|vocabulary|synonym|antonym)/.test(l)) return "english";
  if (/(mol|ph|poh|tepkime|denkleştir|c3h8|h2o|molarite|asit|baz|co2|kimya|elektron|orbital|izomer)/.test(l)) return "chemistry";
  if (/(hız|ivme|kuvvet|km\/h|newton|direnç|ohm|devre|volt|joule|enerji|eylemsizlik|sarkaç|optik|mercek|manyetik)/.test(l)) return "physics";
  if (/(denklem|türev|integral|limit|logaritma|üçgen|çember|olasılık|fonksiyon|polinom|matris|dizi|sin|cos|tan|x\^|\d+\s*[\+\-\*\/]\s*\d+)/.test(l)) return "math";
  return "other";
}

export function SolverApp() {
  const t = useTranslations();
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;
  const prefix = locale === "en" ? "/en" : "";
  const { data: session } = authClient.useSession();

  const [state, dispatch] = useReducer(flowReducer, initialFlowState);
  const [mode, setMode] = useState<Mode>("detailed");
  const [decimals, setDecimals] = useState<number | null>(null);
  const [variableSolve, setVariableSolve] = useState(false);
  const [saveHistory, setSaveHistory] = useState(false);
  const [lastExtract, setLastExtract] = useState<{
    crop: { x: number; y: number; width: number; height: number } | null;
    rotation: 0 | 90 | 180 | 270;
  } | null>(null);
  const [sourceFile, setSourceFile] = useState<File | null>(null);
  const [switchingPage, setSwitchingPage] = useState(false);
  const [pageError, setPageError] = useState<string | null>(null);
  const [slowHint, setSlowHint] = useState(false);
  const handlePickQuestion = useCallback(
    (question: ExtractedQuestion) => dispatch({ type: "ENTER_TEXT_QUESTION", question }),
    []
  );

  const isWaitingBackend =
    state.phase === "uploading" ||
    state.phase === "extracting" ||
    (state.phase === "solving" && state.steps.length === 0);

  useEffect(() => {
    if (!isWaitingBackend) {
      setSlowHint(false);
      return;
    }
    const timer = setTimeout(() => setSlowHint(true), 4000);
    return () => clearTimeout(timer);
  }, [isWaitingBackend]);

  // Pre-warm the backend after initial paint so sleeping free-tier instances wake up without competing with page load
  useEffect(() => {
    const timer = setTimeout(() => {
      fetch("/api/health", { cache: "no-store" }).catch(() => {});
    }, 800);
    return () => clearTimeout(timer);
  }, []);

  const handleFile = async (file: File, turnstileToken?: string) => {
    setLastExtract(null);
    setSourceFile(file);
    dispatch({ type: "START_UPLOAD" });
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("page", "1");
      if (turnstileToken) form.append("turnstile_token", turnstileToken);
      const res = await fetch("/api/uploads", { method: "POST", body: form });
      const raw = await res.text();
      let data: Record<string, unknown> | null = null;
      try {
        data = JSON.parse(raw);
      } catch {
        data = null;
      }
      if (!res.ok || !data) {
        const detail = data?.detail as { message?: string } | string | undefined;
        const msg =
          (typeof detail === "object" ? detail?.message : detail) ||
          (res.status === 503 || res.status === 504
            ? "Sunucu uyanıyor veya yoğun. Lütfen birkaç saniye sonra tekrar deneyin."
            : "Görsel yüklenemedi.");
        dispatch({ type: "FAIL", message: msg, retryable: true });
        return;
      }
      dispatch({ type: "UPLOAD_DONE", upload: data as unknown as UploadInfo });
    } catch {
      dispatch({ type: "FAIL", message: "Yükleme sırasında bağlantı hatası oluştu.", retryable: true });
    }
  };

  const handlePdfPageSelect = async (page: number) => {
    if (!sourceFile || !state.upload || switchingPage) return;
    setSwitchingPage(true);
    setPageError(null);
    setLastExtract(null);
    try {
      const form = new FormData();
      form.append("file", sourceFile);
      form.append("page", String(page));
      if (state.upload.pdf_ticket) {
        form.append("pdf_ticket", state.upload.pdf_ticket);
      }
      const res = await fetch("/api/uploads", { method: "POST", body: form });
      const raw = await res.text();
      let data: Record<string, unknown> | null = null;
      try {
        data = JSON.parse(raw);
      } catch {
        data = null;
      }
      if (!res.ok || !data) {
        const detail = data?.detail as { message?: string } | string | undefined;
        setPageError(
          (typeof detail === "object" ? detail?.message : detail) ||
            (locale === "en"
              ? `Could not switch to page ${page}. Please try again.`
              : `Sayfa ${page} yüklenemedi. Lütfen tekrar deneyin.`)
        );
        return;
      }
      const nextUpload = data as unknown as UploadInfo;
      dispatch({
        type: "UPLOAD_DONE",
        upload: {
          ...nextUpload,
          pdf_ticket: nextUpload.pdf_ticket || state.upload.pdf_ticket,
        },
      });
    } catch {
      setPageError(
        locale === "en"
          ? "Connection error while switching PDF page."
          : "Sayfa değiştirilirken bağlantı hatası oluştu."
      );
    } finally {
      setSwitchingPage(false);
    }
  };

  const handleExtract = async (
    crop: { x: number; y: number; width: number; height: number } | null,
    rotation: 0 | 90 | 180 | 270
  ) => {
    if (!state.upload) return;
    setLastExtract({ crop, rotation });
    dispatch({ type: "START_EXTRACT" });
    try {
      const res = await fetch("/api/extract", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ upload_id: state.upload.upload_id, crop, rotation, lang: locale }),
      });
      const raw = await res.text();
      let data: { detail?: { message?: string } | string; extraction?: ExtractionResult; image_sha256?: string } | null = null;
      try {
        data = JSON.parse(raw);
      } catch {
        data = null;
      }
      if (!res.ok || !data?.extraction) {
        const detail = data?.detail;
        const msg =
          (typeof detail === "object" ? detail?.message : detail) ||
          (res.status === 502 || res.status === 503 || res.status === 504
            ? "Sunucu şu an uyanıyor veya yoğun. Lütfen birkaç saniye sonra 'Tekrar Dene' düğmesine basın."
            : `Soru okunamadı (HTTP ${res.status}).`);
        dispatch({ type: "FAIL", message: msg, retryable: true });
        return;
      }
      dispatch({
        type: "EXTRACT_DONE",
        extraction: data.extraction,
        imageSha256: data.image_sha256,
      });
    } catch {
      dispatch({ type: "FAIL", message: "Okuma sırasında bağlantı hatası oluştu.", retryable: true });
    }
  };

  const handleTextQuestion = (text: string) => {
    setLastExtract(null);
    const q: ExtractedQuestion = {
      id: "typed-1",
      latex: text,
      plain_text: text,
      subject: inferSubject(text),
      topic: "",
      difficulty: "medium",
      confidence: 1.0,
      warnings: [],
      parts: [],
      choices: [],
      visual_data: null,
    };
    dispatch({ type: "ENTER_TEXT_QUESTION", question: q });
  };

  const handleSolve = async (summaryConfirmed: boolean) => {
    if (!state.selectedQuestion) return;
    dispatch({ type: "START_SOLVE" });
    try {
      await consumeSSE(
        "/api/solve",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: state.selectedQuestion,
            upload_id: state.upload?.upload_id ?? null,
            image_sha256: state.upload?.sha256 ?? null,
            crop: state.upload ? (lastExtract?.crop ?? null) : null,
            rotation: state.upload ? (lastExtract?.rotation ?? 0) : 0,
            summary_confirmed: summaryConfirmed,
            settings: {
              mode,
              lang: locale,
              decimals,
              variable_solve: variableSolve,
              save_history: Boolean(saveHistory && session?.user),
            },
          }),
        },
        (ev) => {
          if (ev.event === "meta") {
            dispatch({ type: "STREAM_META", solutionId: (ev.data as { solution_id: string }).solution_id });
          } else if (ev.event === "reset") {
            dispatch({ type: "STREAM_RESET" });
          } else if (ev.event === "assumptions") {
            dispatch({ type: "STREAM_ASSUMPTIONS", assumptions: ev.data as string[] });
          } else if (ev.event === "step") {
            dispatch({ type: "STREAM_STEP", step: ev.data as Step });
          } else if (ev.event === "verification") {
            dispatch({ type: "STREAM_VERIFICATION", verification: ev.data as Verification });
          } else if (ev.event === "final") {
            dispatch({ type: "STREAM_FINAL", payload: ev.data as FinalPayload });
          } else if (ev.event === "done") {
            dispatch({ type: "STREAM_DONE" });
          } else if (ev.event === "error") {
            const err = ev.data as { code?: string; message_tr?: string; message_en?: string; retryable?: boolean };
            dispatch({
              type: "STREAM_ERROR",
              code: err.code,
              message: (locale === "en" ? err.message_en : err.message_tr) || "Hata oluştu.",
              retryable: err.retryable,
            });
          }
        }
      );
    } catch (e) {
      dispatch({
        type: "STREAM_ERROR",
        message: e instanceof Error ? e.message : "Çözüm akışı kesildi.",
        retryable: true,
      });
    }
  };

  return (
    <div className="min-h-dvh flex flex-col">
      <PageHeader
        active="solve"
        onBrandClick={() => dispatch({ type: "RESET" })}
        decimals={decimals}
        onDecimalsChange={setDecimals}
      />

      <main className="mx-auto max-w-5xl w-full flex-1 px-4 sm:px-6 py-8 sm:py-10 space-y-8">
        {slowHint && (
          <div
            role="status"
            aria-live="polite"
            className="rounded-xl border px-4 py-2.5 text-xs enter-rise"
            style={{
              borderColor: "var(--border)",
              backgroundColor: "var(--surface-muted)",
              color: "var(--text-secondary)",
            }}
          >
            {locale === "en"
              ? "Waking up the solver server — the first request after inactivity can take ~30 seconds..."
              : "Çözüm sunucusu hazırlanıyor — hareketsizlik sonrası ilk işlem ~30 saniye sürebilir, lütfen bekleyin..."}
          </div>
        )}

        {(state.phase === "idle" || state.phase === "uploading") && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-7 items-start">
              <div className="lg:col-span-7">
                <Uploader
                  onFileSelected={handleFile}
                  onTextSubmit={handleTextQuestion}
                  uploading={state.phase === "uploading"}
                  error={state.error?.message ?? null}
                  isGuest={!session?.user}
                />
              </div>
              <div className="lg:col-span-5">
                <HeroSpecimen onPick={handlePickQuestion} />
              </div>
            </div>
            <ExampleGallery onPick={handlePickQuestion} />
            <LandingGuide isSignedIn={Boolean(session?.user)} />
          </>
        )}

        {state.phase === "crop" && state.upload && (
          <div className="space-y-3">
            {pageError && (
              <div
                role="alert"
                className="rounded-xl border px-4 py-2.5 text-xs font-medium"
                style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)", color: "var(--bad)" }}
              >
                {pageError}
              </div>
            )}
            <CropStep
              key={state.upload.upload_id}
              upload={state.upload}
              onConfirm={handleExtract}
              onBack={() => {
                setSourceFile(null);
                setPageError(null);
                dispatch({ type: "RESET" });
              }}
              onSelectPage={handlePdfPageSelect}
              switchingPage={switchingPage}
            />
          </div>
        )}

        {state.phase === "extracting" && (
          <div className="space-y-4">
            <p className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>
              {t("upload.uploading")}
            </p>
            <StepSkeleton count={2} />
          </div>
        )}

        {state.phase === "pick" && state.extraction && (
          <div className="card p-6 space-y-4 enter-rise">
            <div className="space-y-1">
              <h2 className="font-display text-2xl font-medium tracking-tight">{t("pick.title")}</h2>
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                {t("pick.subtitle")}
              </p>
            </div>
            <div className="grid gap-3">
              {state.extraction.questions.map((q) => (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => dispatch({ type: "PICK_QUESTION", question: q })}
                  className="card p-4 text-left hover:border-[var(--accent)] transition-colors space-y-1.5"
                >
                  <div className="font-mono-num text-xs font-medium" style={{ color: "var(--accent)" }}>
                    {subjectLabel(q.subject, locale)} · %{Math.round(q.confidence * 100)}
                  </div>
                  <div className="text-sm">
                    <RichMathText text={q.latex || q.plain_text} />
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {state.phase === "review" && state.extraction && state.selectedQuestion && (
          <ExtractionReview
            extraction={state.extraction}
            question={state.selectedQuestion}
            previewUrl={(() => {
              if (!state.upload) return null;
              const params = new URLSearchParams();
              if (lastExtract?.rotation) params.set("rotation", String(lastExtract.rotation));
              if (lastExtract?.crop) {
                const c = lastExtract.crop;
                params.set("crop", `${c.x},${c.y},${c.width},${c.height}`);
              }
              const qs = params.toString();
              return qs ? `${state.upload.preview_url}?${qs}` : state.upload.preview_url;
            })()}
            mode={mode}
            onModeChange={setMode}
            variableSolve={variableSolve}
            onVariableSolveChange={setVariableSolve}
            saveHistory={saveHistory}
            onSaveHistoryChange={setSaveHistory}
            canSaveHistory={Boolean(session?.user)}
            onQuestionChange={(q) => dispatch({ type: "UPDATE_QUESTION", question: q })}
            onSolve={handleSolve}
            onBack={() => (state.upload ? dispatch({ type: "BACK_TO_CROP" }) : dispatch({ type: "RESET" }))}
          />
        )}

        {(state.phase === "solving" || state.phase === "result") && state.selectedQuestion && (
          <div className="space-y-6">
            <div className="flex items-start justify-between gap-4 pb-3 border-b" style={{ borderColor: "var(--border)" }}>
              <div className="min-w-0 flex-1 space-y-1">
                <div className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  {(() => {
                    const subj = subjectLabel(state.selectedQuestion.subject, locale);
                    const topic = (state.selectedQuestion.topic || "").trim();
                    if (!topic) return subj;
                    return topic.toLowerCase().startsWith(subj.toLowerCase()) ? topic : `${subj} · ${topic}`;
                  })()}
                </div>
                <div className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  <RichMathText text={state.selectedQuestion.latex || state.selectedQuestion.plain_text} />
                </div>
              </div>
              <button
                type="button"
                className="btn-ghost text-xs shrink-0 no-print"
                onClick={() => dispatch({ type: "RESET" })}
              >
                <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span className="hidden sm:inline">{t("solution.newQuestion")}</span>
              </button>
            </div>

            <ResultView
              questionLatex={state.selectedQuestion.latex}
              choices={state.selectedQuestion.choices}
              assumptions={state.assumptions}
              steps={state.steps}
              verification={state.verification}
              finalPayload={state.finalPayload}
              mode={mode}
              decimals={decimals}
              streaming={state.phase === "solving"}
              onSolveSimilar={handleTextQuestion}
              onNew={() => dispatch({ type: "RESET" })}
            />
            {state.phase === "result" && state.solutionId && (
              <>
                <ChatPanel key={state.solutionId} solutionId={state.solutionId} />
                <FeedbackBar solutionId={state.solutionId} />
              </>
            )}
          </div>
        )}

        {state.phase === "error" && (
          <div className="space-y-4 enter-rise">
            {state.steps.length > 0 && (
              <div className="space-y-2 opacity-80">
                <ResultView
                  questionLatex={state.selectedQuestion?.latex || ""}
                  choices={state.selectedQuestion?.choices}
                  assumptions={state.assumptions}
                  steps={state.steps}
                  verification={null}
                  finalPayload={null}
                  mode={mode}
                  decimals={decimals}
                  streaming={false}
                  onSolveSimilar={handleTextQuestion}
                  onNew={() => dispatch({ type: "RESET" })}
                />
              </div>
            )}
            <div
              role="alert"
              data-testid="error-banner"
              className="card p-5 space-y-3 border"
              style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)" }}
            >
              <div className="flex items-start gap-2.5">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" style={{ color: "var(--bad)" }} strokeWidth={1.7} />
                <p className="font-medium text-sm" style={{ color: "var(--bad)" }}>
                  {state.error?.message || "Beklenmeyen bir hata oluştu."}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {state.error?.retryable !== false && state.selectedQuestion && (
                  <button type="button" className="btn-primary text-sm" onClick={() => handleSolve(true)}>
                    <RotateCcw className="h-4 w-4" strokeWidth={1.6} />
                    {t("solution.retry")}
                  </button>
                )}
                {state.error?.retryable !== false && !state.selectedQuestion && state.upload && lastExtract && (
                  <button
                    type="button"
                    className="btn-primary text-sm"
                    onClick={() => handleExtract(lastExtract.crop, lastExtract.rotation)}
                  >
                    <RotateCcw className="h-4 w-4" strokeWidth={1.6} />
                    {t("solution.retry")}
                  </button>
                )}
                {state.upload && !state.selectedQuestion && (
                  <button type="button" className="btn-secondary text-sm" onClick={() => dispatch({ type: "BACK_TO_CROP" })}>
                    <ArrowLeft className="h-4 w-4" strokeWidth={1.5} />
                    {t("review.backCrop")}
                  </button>
                )}
                <button type="button" className="btn-secondary text-sm" onClick={() => dispatch({ type: "RESET" })}>
                  {t("solution.newQuestion")}
                </button>
              </div>
            </div>
          </div>
        )}
      </main>

      <footer
        className="border-t px-4 py-5 text-center text-xs no-print"
        style={{
          borderColor: "var(--border)",
          color: "var(--text-muted)",
          paddingBottom: "max(1.25rem, env(safe-area-inset-bottom))",
        }}
      >
        {t("brand")} — {t("tagline")} ·{" "}
        <Link href={`${prefix}/privacy`} className="underline underline-offset-2 hover:text-[var(--text)]">
          {t("nav.privacy")}
        </Link>
      </footer>

      <ConsentDialog />
    </div>
  );
}
