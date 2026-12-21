"use client";

import { useRef, useState } from "react";
import { useTranslations } from "next-intl";

interface UploaderProps {
  onFileSelected: (file: File) => void;
  onTextSubmit: (text: string) => void;
  uploading: boolean;
  error: string | null;
}

const MAX_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXT = /\.(jpe?g|png|webp|heic|heif)$/i;

export function Uploader({ onFileSelected, onTextSubmit, uploading, error }: UploaderProps) {
  const t = useTranslations("upload");
  const fileRef = useRef<HTMLInputElement>(null);
  const camRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [typed, setTyped] = useState("");

  const handleFile = (file: File | undefined) => {
    setLocalError(null);
    if (!file) return;
    if (file.size > MAX_BYTES) {
      setLocalError(t("tooLarge"));
      return;
    }
    const okType = file.type.startsWith("image/") || ALLOWED_EXT.test(file.name);
    if (!okType) {
      setLocalError(t("badType"));
      return;
    }
    onFileSelected(file);
  };

  const shownErr = localError || error;

  return (
    <div className="space-y-6">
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
        className="card border-2 border-dashed p-6 sm:p-10 text-center space-y-4 transition-colors"
        style={{
          borderColor: dragging ? "var(--accent)" : "var(--border)",
          backgroundColor: dragging ? "var(--accent-soft)" : "var(--surface)",
        }}
      >
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl text-2xl" style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent)" }} aria-hidden="true">
          ∑
        </div>
        <div className="space-y-1">
          <h1 className="text-xl sm:text-2xl font-bold">{t("title")}</h1>
          <p className="text-sm max-w-xl mx-auto" style={{ color: "var(--text-muted)" }}>
            {t("subtitle")}
          </p>
        </div>

        <p className="text-sm font-medium">{t("drop")}</p>

        <div className="flex flex-wrap items-center justify-center gap-3">
          <input
            ref={fileRef}
            type="file"
            accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif"
            className="hidden"
            data-testid="file-input"
            onChange={(e) => handleFile(e.target.files?.[0])}
          />
          <input
            ref={camRef}
            type="file"
            accept="image/*"
            capture="environment"
            className="hidden"
            onChange={(e) => handleFile(e.target.files?.[0])}
          />
          <button type="button" className="btn-primary" disabled={uploading} onClick={() => fileRef.current?.click()}>
            {uploading ? t("uploading") : t("choose")}
          </button>
          <button type="button" className="btn-secondary" disabled={uploading} onClick={() => camRef.current?.click()}>
            {t("camera")}
          </button>
        </div>

        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          {t("formats")}
        </p>

        {shownErr && (
          <div
            role="alert"
            className="mx-auto max-w-lg rounded-lg p-3 text-sm font-medium"
            style={{ backgroundColor: "var(--bad-soft)", color: "var(--bad)" }}
          >
            {shownErr}
          </div>
        )}
      </div>

      <form
        className="card p-4 sm:p-5 space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (typed.trim()) onTextSubmit(typed.trim());
        }}
      >
        <label htmlFor="direct-question" className="text-sm font-semibold block">
          {t("orText")}
        </label>
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            id="direct-question"
            data-testid="direct-question-input"
            type="text"
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={t("textPlaceholder")}
            className="flex-1 rounded-lg border px-3 py-2 text-sm bg-transparent"
            style={{ borderColor: "var(--border)" }}
          />
          <button type="submit" className="btn-secondary whitespace-nowrap" disabled={!typed.trim()}>
            {t("textSubmit")}
          </button>
        </div>
      </form>
    </div>
  );
}
