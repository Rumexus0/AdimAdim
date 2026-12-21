"use client";

import { useState } from "react";
import Cropper, { type Area } from "react-easy-crop";
import { useTranslations } from "next-intl";
import { AlertTriangle, ArrowLeft, RotateCw, ScanText } from "lucide-react";
import type { UploadInfo } from "@/lib/flow";

interface CropStepProps {
  upload: UploadInfo;
  onConfirm: (crop: { x: number; y: number; width: number; height: number } | null, rotation: 0 | 90 | 180 | 270) => void;
  onBack: () => void;
}

export function CropStep({ upload, onConfirm, onBack }: CropStepProps) {
  const t = useTranslations("crop");
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState<0 | 90 | 180 | 270>(0);
  const [areaPx, setAreaPx] = useState<Area | null>(null);

  const rotate = () => setRotation((r) => (((r + 90) % 360) as 0 | 90 | 180 | 270));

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

      <div className="relative w-full h-72 sm:h-[420px] rounded-xl overflow-hidden border" style={{ borderColor: "var(--border)", backgroundColor: "#141413" }}>
        <Cropper
          image={upload.preview_url}
          crop={crop}
          zoom={zoom}
          rotation={rotation}
          aspect={undefined}
          onCropChange={setCrop}
          onZoomChange={setZoom}
          onCropComplete={(_a, px) => setAreaPx(px)}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div className="flex items-center gap-2">
          <button type="button" className="btn-secondary text-sm" onClick={rotate}>
            <RotateCw className="h-4 w-4" strokeWidth={1.5} />
            <span className="font-mono-num">{t("rotate")} ({rotation}°)</span>
          </button>
          <button type="button" className="btn-ghost text-sm" onClick={onBack}>
            <ArrowLeft className="h-4 w-4" strokeWidth={1.5} />
            {t("back")}
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn-secondary text-sm" onClick={() => onConfirm(null, rotation)}>
            {t("skipCrop")}
          </button>
          <button
            type="button"
            className="btn-primary text-sm"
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
