"use client";

import { useReducer, useState } from "react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { authClient } from "@/lib/auth-client";
import { flowReducer, initialFlowState } from "@/lib/flow";
import { consumeSSE } from "@/lib/sse";
import type { ExtractedQuestion, ExtractionResult, FinalPayload, Mode, Step, Verification } from "@/lib/schemas";
import { ChatPanel } from "./ChatPanel";
import { ConsentDialog } from "./ConsentDialog";
import { CropStep } from "./CropStep";
import { ExampleGallery } from "./ExampleGallery";
import { ExtractionReview } from "./ExtractionReview";
import { FeedbackBar } from "./FeedbackBar";
import { MathBlock } from "./MathBlock";
import { ResultView } from "./ResultView";
import { SettingsMenu } from "./SettingsMenu";
import { StepSkeleton } from "./Skeletons";
import { Uploader } from "./Uploader";

function inferSubject(text: string): "math" | "physics" | "chemistry" | "other" {
  const l = text.toLowerCase();
  if (/(tarih|osmanlı|roman|şiir|yemek tarifi|futbol|siyaset|history|literature|recipe)/.test(l)) return "other";
  if (/(mol|ph|poh|tepkime|denkleştir|c3h8|h2o|molarite|asit|baz|co2)/.test(l)) return "chemistry";
  if (/(hız|ivme|kuvvet|km\/h|newton|direnç|ohm|devre|volt|joule|enerji|eylemsizlik)/.test(l)) return "physics";
  return "math";
}

export function SolverApp() {
  const t = useTranslations();
  const locale = (useLocale() === "en" ? "en" : "tr") as "tr" | "en";
  const prefix = locale === "en" ? "/en" : "";
  const { data: session } = authClient.useSession();

  const [state, dispatch] = useReducer(flowReducer, initialFlowState);
  const [mode, setMode] = useState<Mode>("detailed");
  const [decimals, setDecimals] = useState<number | null>(null);
  const [variableSolve, setVariableSolve] = useState(false);
  const [saveHistory, setSaveHistory] = useState(false);

  const handleFile = async (file: File) => {
    dispatch({ type: "START_UPLOAD" });
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch("/api/uploads", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) {
        const msg = data?.detail?.message || data?.detail || "Görsel yüklenemedi.";
        dispatch({ type: "FAIL", message: msg, retryable: true });
        return;
      }
      dispatch({ type: "UPLOAD_DONE", upload: data });
    } catch {
      dispatch({ type: "FAIL", message: "Yükleme sırasında bağlantı hatası oluştu.", retryable: true });
    }
  };

  const handleExtract = async (
    crop: { x: number; y: number; width: number; height: number } | null,
    rotation: 0 | 90 | 180 | 270
  ) => {
    if (!state.upload) return;
    dispatch({ type: "START_EXTRACT" });
    try {
      const res = await fetch("/api/extract", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ upload_id: state.upload.upload_id, crop, rotation, lang: locale }),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg = data?.detail?.message || data?.detail || "Soru okunamadı.";
        dispatch({ type: "FAIL", message: msg, retryable: true });
        return;
      }
      dispatch({
        type: "EXTRACT_DONE",
        extraction: data.extraction as ExtractionResult,
        imageSha256: data.image_sha256,
      });
    } catch {
      dispatch({ type: "FAIL", message: "Okuma sırasında bağlantı hatası oluştu.", retryable: true });
    }
  };

  const handleTextQuestion = (text: string) => {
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
    <div className="min-h-screen flex flex-col">
      <header className="border-b sticky top-0 z-30 backdrop-blur bg-[var(--surface)]/90" style={{ borderColor: "var(--border)" }}>
        <div className="mx-auto max-w-4xl px-4 h-14 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => dispatch({ type: "RESET" })}
            className="font-extrabold text-base sm:text-lg tracking-tight flex items-center gap-2"
          >
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-sm font-black" style={{ backgroundColor: "var(--accent)", color: "#fff" }}>
              A
            </span>
            <span>{t("brand")}</span>
          </button>

          <nav className="flex items-center gap-2 text-sm" aria-label="Main navigation">
            <Link href={`${prefix}/history`} className="hidden sm:inline px-2 py-1 hover:underline">
              {t("nav.history")}
            </Link>
            <Link href={`${prefix}/privacy`} className="hidden sm:inline px-2 py-1 hover:underline">
              {t("nav.privacy")}
            </Link>
            <Link href={`${prefix}/admin`} className="hidden md:inline px-2 py-1 hover:underline">
              {t("nav.admin")}
            </Link>
            {session?.user ? (
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={() => authClient.signOut()}
              >
                {t("nav.logout")}
              </button>
            ) : (
              <Link href={`${prefix}/login`} className="btn-secondary text-xs">
                {t("nav.login")}
              </Link>
            )}
            <SettingsMenu decimals={decimals} onDecimalsChange={setDecimals} />
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-4xl w-full flex-1 px-4 py-6 sm:py-8 space-y-8">
        {(state.phase === "idle" || state.phase === "uploading") && (
          <>
            <Uploader
              onFileSelected={handleFile}
              onTextSubmit={handleTextQuestion}
              uploading={state.phase === "uploading"}
              error={state.error?.message ?? null}
            />
            <ExampleGallery onPick={(q) => dispatch({ type: "ENTER_TEXT_QUESTION", question: q })} />
          </>
        )}

        {state.phase === "crop" && state.upload && (
          <CropStep
            upload={state.upload}
            onConfirm={handleExtract}
            onBack={() => dispatch({ type: "RESET" })}
          />
        )}

        {state.phase === "extracting" && (
          <div className="space-y-3">
            <p className="text-sm font-medium animate-pulse">{t("upload.uploading")}</p>
            <StepSkeleton count={2} />
          </div>
        )}

        {state.phase === "pick" && state.extraction && (
          <div className="card p-5 space-y-4">
            <div>
              <h2 className="text-lg font-bold">{t("pick.title")}</h2>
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
                  className="card p-4 text-left hover:border-blue-500 space-y-1"
                >
                  <div className="text-xs font-semibold" style={{ color: "var(--accent)" }}>
                    {q.subject} · %{Math.round(q.confidence * 100)}
                  </div>
                  <MathBlock latex={q.latex} display={false} />
                </button>
              ))}
            </div>
          </div>
        )}

        {state.phase === "review" && state.extraction && state.selectedQuestion && (
          <ExtractionReview
            extraction={state.extraction}
            question={state.selectedQuestion}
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
          <div className="space-y-4">
            <ResultView
              questionLatex={state.selectedQuestion.latex}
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
                <ChatPanel solutionId={state.solutionId} />
                <FeedbackBar solutionId={state.solutionId} />
              </>
            )}
          </div>
        )}

        {state.phase === "error" && (
          <div className="space-y-4">
            {state.steps.length > 0 && (
              <div className="space-y-2 opacity-80">
                <ResultView
                  questionLatex={state.selectedQuestion?.latex || ""}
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
              className="card p-5 space-y-3"
              style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)" }}
            >
              <p className="font-semibold text-sm" style={{ color: "var(--bad)" }}>
                {state.error?.message || "Beklenmeyen bir hata oluştu."}
              </p>
              <div className="flex flex-wrap gap-2">
                {state.error?.retryable !== false && state.selectedQuestion && (
                  <button type="button" className="btn-primary text-sm" onClick={() => handleSolve(true)}>
                    {t("solution.retry")}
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

      <footer className="border-t py-4 text-center text-xs no-print" style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}>
        {t("brand")} — {t("tagline")} ·{" "}
        <Link href={`${prefix}/privacy`} className="underline">
          {t("nav.privacy")}
        </Link>
      </footer>

      <ConsentDialog />
    </div>
  );
}
