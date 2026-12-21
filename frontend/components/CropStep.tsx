"use client";

import { useState } from "react";
import Cropper, { type Area } from "react-easy-crop";
import { useTranslations } from "next-intl";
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
    <div className="card p-4 sm:p-6 space-y-4">
      <div className="space-y-1">
        <h2 className="text-lg font-bold">{t("title")}</h2>
        <p className="text-sm" style={{ color: "var(--text-muted)" }}>
          {t("subtitle")}
        </p>
      </div>

      {upload.faces_detected > 0 && (
        <div
          role="alert"
          className="rounded-lg p-3 text-sm font-medium"
          style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)" }}
        >
          {t("faceWarn")}
        </div>
      )}

      <div className="relative w-full h-72 sm:h-96 rounded-xl overflow-hidden bg-slate-900">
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

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button type="button" className="btn-secondary text-sm" onClick={rotate}>
            ↻ {t("rotate")} ({rotation}°)
          </button>
          <button type="button" className="btn-secondary text-sm" onClick={onBack}>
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
            {t("confirm")}
          </button>
        </div>
      </div>
    </div>
  );
}
