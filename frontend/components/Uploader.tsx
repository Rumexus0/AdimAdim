"use client";

import { useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { ArrowRight, Camera, Upload } from "lucide-react";
import { TurnstileWidget } from "./TurnstileWidget";

const DEV_TEST_SITE_KEY = "1x00000000000000000000AA";
const TURNSTILE_SITE_KEY = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY?.trim() || "";
const SHOW_TURNSTILE = Boolean(TURNSTILE_SITE_KEY && TURNSTILE_SITE_KEY !== DEV_TEST_SITE_KEY);

interface UploaderProps {
  onFileSelected: (file: File, turnstileToken?: string) => void;
  onTextSubmit: (text: string) => void;
  uploading: boolean;
  error: string | null;
  isGuest?: boolean;
}

const MAX_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXT = /\.(jpe?g|png|webp|heic|heif|pdf)$/i;

export function Uploader({ onFileSelected, onTextSubmit, uploading, error, isGuest = true }: UploaderProps) {
  const t = useTranslations("upload");
  const fileRef = useRef<HTMLInputElement>(null);
  const camRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [turnstileToken, setTurnstileToken] = useState("");

  const needsTurnstile = isGuest && SHOW_TURNSTILE;

  const handleFile = (file: File | undefined) => {
    setLocalError(null);
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setLocalError(t("tooLarge"));
      return;
    }
    const okType = file.type.startsWith("image/") || file.type === "application/pdf" || ALLOWED_EXT.test(file.name);
    if (!okType) {
      setLocalError(t("badType"));
      return;
    }
    if (needsTurnstile && !turnstileToken) {
      setLocalError("Lütfen güvenlik doğrulamasını tamamlayın.");
      return;
    }
    onFileSelected(file, turnstileToken || undefined);
    setTurnstileToken("");
  };

  const shownErr = localError || error;

  return (
    <div className="space-y-5 enter-rise">
      <div className="space-y-2.5">
        <h1 className="font-display text-3xl sm:text-[2.65rem] font-medium tracking-tight leading-[1.12]">
          {t("title")}
        </h1>
        <p className="text-sm sm:text-[15px] leading-relaxed max-w-[62ch]" style={{ color: "var(--text-secondary)" }}>
          {t("subtitle")}
        </p>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFile(e.dataTransfer.files?.[0]);
        }}
        className="card border border-dashed p-6 sm:p-9 text-center space-y-4 transition-colors"
        style={{
          borderColor: dragging ? "var(--accent)" : "var(--border-strong)",
          backgroundColor: dragging ? "var(--accent-soft)" : "var(--surface)",
        }}
      >
        <div
          className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border"
          style={{
            backgroundColor: "var(--surface-muted)",
            borderColor: "var(--border)",
            color: "var(--accent)",
          }}
          aria-hidden="true"
        >
          <Upload className="h-5 w-5" strokeWidth={1.6} />
        </div>

        <p className="text-sm font-medium">{t("drop")}</p>

        <div className="flex flex-wrap items-center justify-center gap-2.5">
          <input
            ref={fileRef}
            type="file"
            accept="image/jpeg,image/png,image/webp,image/heic,image/heif,application/pdf,.heic,.heif,.pdf"
            className="hidden"
            data-testid="file-input"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              handleFile(f);
            }}
          />
          <input
            ref={camRef}
            type="file"
            accept="image/*"
            capture="environment"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              handleFile(f);
            }}
          />
          <button type="button" className="btn-primary" disabled={uploading} onClick={() => fileRef.current?.click()}>
            <Upload className="h-4 w-4" strokeWidth={1.6} />
            {uploading ? t("uploading") : t("choose")}
          </button>
          <button type="button" className="btn-secondary" disabled={uploading} onClick={() => camRef.current?.click()}>
            <Camera className="h-4 w-4" strokeWidth={1.6} />
            {t("camera")}
          </button>
        </div>

        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          {t("formats")}
        </p>

        {needsTurnstile && (
          <TurnstileWidget
            siteKey={TURNSTILE_SITE_KEY}
            onToken={(tok) => setTurnstileToken(tok)}
            onExpire={() => setTurnstileToken("")}
          />
        )}

        {shownErr && (
          <div
            role="alert"
            className="mx-auto max-w-lg rounded-lg p-3 text-sm font-medium border"
            style={{ backgroundColor: "var(--bad-soft)", color: "var(--bad)", borderColor: "var(--bad)" }}
          >
            {shownErr}
          </div>
        )}
      </div>

      <form
        className="card p-4 sm:p-5 space-y-2.5"
        onSubmit={(e) => {
          e.preventDefault();
          if (typed.trim()) onTextSubmit(typed.trim());
        }}
      >
        <label htmlFor="direct-question" className="text-xs font-medium block" style={{ color: "var(--text-muted)" }}>
          {t("orText")}
        </label>
        <div className="flex flex-col sm:flex-row gap-2.5">
          <input
            id="direct-question"
            data-testid="direct-question-input"
            type="text"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={t("textPlaceholder")}
            className="input-field flex-1 px-3.5 py-2.5 text-sm"
          />
          <button type="submit" className="btn-secondary whitespace-nowrap" disabled={!typed.trim()}>
            <span>{t("textSubmit")}</span>
            <ArrowRight className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </div>
      </form>
    </div>
  );
}
