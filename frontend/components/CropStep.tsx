"use client";

import { useState } from "react";
import Cropper, { type Area } from "react-easy-crop";
import { useLocale, useTranslations } from "next-intl";
import { AlertTriangle, ArrowLeft, RotateCw, ScanText } from "lucide-react";
import type { UploadInfo } from "@/lib/flow";

interface CropStepProps {
  upload: UploadInfo;
  onConfirm: (crop: { x: number; y: number; width: number; height: number } | null, rotation: 0 | 90 | 180 | 270) => void;
  onBack: () => void;
}

type AspectPreset = "photo" | "wide" | "16:9" | "4:3" | "1:1";

export function CropStep({ upload, onConfirm, onBack }: CropStepProps) {
  const t = useTranslations("crop");
  const isEn = useLocale() === "en";
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState<0 | 90 | 180 | 270>(0);
  const [aspectPreset, setAspectPreset] = useState<AspectPreset>("photo");
  const [areaPx, setAreaPx] = useState<Area | null>(null);

  const rotate = () => setRotation((r) => (((r + 90) % 360) as 0 | 90 | 180 | 270));

  const naturalAspect =
    upload.width > 0 && upload.height > 0
      ? rotation % 180 === 0
        ? upload.width / upload.height
        : upload.height / upload.width
      : 4 / 3;

  const activeAspect =
    aspectPreset === "photo"
      ? naturalAspect
      : aspectPreset === "wide"
      ? 3 / 1
      : aspectPreset === "16:9"
      ? 16 / 9
      : aspectPreset === "4:3"
      ? 4 / 3
      : 1;

  const presets: Array<{ id: AspectPreset; label: string }> = [
    { id: "photo", label: isEn ? "Original" : "Fotoğraf Oranı" },
    { id: "wide", label: isEn ? "Single Line (3:1)" : "Tek Satır (3:1)" },
    { id: "16:9", label: "16:9" },
    { id: "4:3", label: "4:3" },
    { id: "1:1", label: isEn ? "Square (1:1)" : "Kare (1:1)" },
  ];

  return (
    <div className="card p-5 sm:p-6 space-y-4 enter-rise">
      <div className="space-y-1">
        <h2 className="font-display text-2xl font-medium tracking-tight">{t("title")}</h2>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          {t("subtitle")}
        </p>
      </div>

      {upload.faces_detected > 0 && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg p-3 text-sm border"
          style={{
            backgroundColor: "var(--warn-soft)",
            color: "var(--warn)",
            borderColor: "color-mix(in srgb, var(--warn) 25%, transparent)",
          }}
        >
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.6} />
          <span>{t("faceWarn")}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={isEn ? "Crop aspect ratio" : "Kırpma çerçevesi oranı"}>
        {presets.map((p) => {
          const active = aspectPreset === p.id;
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => setAspectPreset(p.id)}
              className="rounded-lg px-2.5 py-1 text-xs font-medium border transition-colors"
              style={{
                borderColor: active ? "var(--accent)" : "var(--border)",
                backgroundColor: active ? "var(--accent-soft)" : "transparent",
                color: active ? "var(--accent)" : "var(--text-secondary)",
              }}
            >
              {p.label}
            </button>
          );
        })}
      </div>

      <div
        className="relative w-full h-72 sm:h-[420px] rounded-xl overflow-hidden border touch-none"
        style={{ borderColor: "var(--border)", backgroundColor: "#141413" }}
      >
        <Cropper
          image={upload.preview_url}
          crop={crop}
          zoom={zoom}
          rotation={rotation}
          aspect={activeAspect}
          onCropChange={setCrop}
          onZoomChange={setZoom}
          onCropComplete={(_a, px) => setAreaPx(px)}
        />
      </div>

      <label className="flex items-center gap-3 text-xs" style={{ color: "var(--text-muted)" }}>
        <span className="shrink-0">Zoom</span>
        <input
          type="range"
          min={1}
          max={3}
          step={0.05}
          value={zoom}
          onChange={(e) => setZoom(Number(e.target.value))}
          className="flex-1 accent-[var(--accent)]"
          aria-label="Zoom"
        />
        <span className="font-mono-num w-9 text-right">{zoom.toFixed(1)}×</span>
      </label>

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 pt-1">
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn-secondary text-sm flex-1 sm:flex-none" onClick={rotate}>
            <RotateCw className="h-4 w-4" strokeWidth={1.5} />
            <span className="font-mono-num">{t("rotate")} ({rotation}°)</span>
          </button>
          <button type="button" className="btn-ghost text-sm" onClick={onBack}>
            <ArrowLeft className="h-4 w-4" strokeWidth={1.5} />
            {t("back")}
          </button>
        </div>
        <div className="flex flex-col-reverse sm:flex-row sm:items-center gap-2">
          <button type="button" className="btn-secondary text-sm w-full sm:w-auto" onClick={() => onConfirm(null, rotation)}>
            {t("skipCrop")}
          </button>
          <button
            type="button"
            className="btn-primary text-sm w-full sm:w-auto"
            data-testid="confirm-crop-btn"
            onClick={() =>
              onConfirm(
                areaPx
                  ? {
                      x: Math.max(0, Math.round(areaPx.x)),
                      y: Math.max(0, Math.round(areaPx.y)),
                      width: Math.max(1, Math.round(areaPx.width)),
                      height: Math.max(1, Math.round(areaPx.height)),
                    }
                  : null,
                rotation
              )
            }
          >
            <ScanText className="h-4 w-4" strokeWidth={1.6} />
            {t("confirm")}
          </button>
        </div>
      </div>
    </div>
  );
}
