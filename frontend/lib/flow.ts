import type { ExtractedQuestion, ExtractionResult, FinalPayload, Step, Verification } from "./schemas";

export type FlowPhase =
  | "idle"
  | "uploading"
  | "crop"
  | "extracting"
  | "pick"
  | "review"
  | "solving"
  | "result"
  | "error";

export interface UploadInfo {
  upload_id: string;
  preview_url: string;
  width: number;
  height: number;
  sha256: string;
  faces_detected: number;
  original_kind?: string;
  page_count?: number;
  current_page?: number;
  pdf_ticket?: string;
}

export interface FlowState {
  phase: FlowPhase;
  upload: UploadInfo | null;
  extraction: ExtractionResult | null;
  selectedQuestion: ExtractedQuestion | null;
  solutionId: string | null;
  assumptions: string[];
  steps: Step[];
  verification: Verification | null;
  finalPayload: FinalPayload | null;
  error: { code?: string; message: string; retryable?: boolean } | null;
}

export const initialFlowState: FlowState = {
  phase: "idle",
  upload: null,
  extraction: null,
  selectedQuestion: null,
  solutionId: null,
  assumptions: [],
  steps: [],
  verification: null,
  finalPayload: null,
  error: null,
};

export type FlowAction =
  | { type: "START_UPLOAD" }
  | { type: "UPLOAD_DONE"; upload: UploadInfo }
  | { type: "START_EXTRACT" }
  | { type: "EXTRACT_DONE"; extraction: ExtractionResult; imageSha256?: string }
  | { type: "PICK_QUESTION"; question: ExtractedQuestion }
  | { type: "ENTER_TEXT_QUESTION"; question: ExtractedQuestion }
  | { type: "UPDATE_QUESTION"; question: ExtractedQuestion }
  | { type: "BACK_TO_CROP" }
  | { type: "START_SOLVE" }
  | { type: "STREAM_META"; solutionId: string }
  | { type: "STREAM_RESET" }
  | { type: "STREAM_ASSUMPTIONS"; assumptions: string[] }
  | { type: "STREAM_STEP"; step: Step }
  | { type: "STREAM_VERIFICATION"; verification: Verification }
  | { type: "STREAM_FINAL"; payload: FinalPayload }
  | { type: "STREAM_DONE" }
  | { type: "STREAM_ERROR"; message: string; code?: string; retryable?: boolean }
  | { type: "FAIL"; message: string; code?: string; retryable?: boolean }
  | { type: "RESET" };

export function flowReducer(state: FlowState, action: FlowAction): FlowState {
  switch (action.type) {
    case "RESET":
      return initialFlowState;
    case "START_UPLOAD":
      return { ...initialFlowState, phase: "uploading" };
    case "UPLOAD_DONE":
      return { ...state, phase: "crop", upload: action.upload, error: null };
    case "BACK_TO_CROP":
      if (!state.upload) return { ...initialFlowState };
      return { ...state, phase: "crop", error: null };
    case "START_EXTRACT":
      return { ...state, phase: "extracting", error: null };
    case "EXTRACT_DONE": {
      const qs = action.extraction.questions;
      if (qs.length === 0) {
        return {
          ...state,
          phase: "error",
          extraction: action.extraction,
          error: { message: "Görselde okunabilir bir soru bulunamadı.", retryable: true },
        };
      }
      if (qs.length > 1) {
        return { ...state, phase: "pick", extraction: action.extraction, selectedQuestion: null, error: null };
      }
      return { ...state, phase: "review", extraction: action.extraction, selectedQuestion: qs[0], error: null };
    }
    case "PICK_QUESTION":
      return { ...state, phase: "review", selectedQuestion: action.question, error: null };
    case "ENTER_TEXT_QUESTION":
      return {
        ...initialFlowState,
        phase: "review",
        selectedQuestion: action.question,
        extraction: {
          questions: [action.question],
          image_quality: "good",
          retake_suggested: false,
          pii: [],
          injection_suspected: false,
          exam_context: false,
          safety: { allowed: true, category: "ok", reason: "" },
          notices: [],
        },
      };
    case "UPDATE_QUESTION":
      return { ...state, selectedQuestion: action.question };
    case "START_SOLVE":
      if (!state.selectedQuestion) return state;
      return {
        ...state,
        phase: "solving",
        solutionId: null,
        assumptions: [],
        steps: [],
        verification: null,
        finalPayload: null,
        error: null,
      };
    case "STREAM_META":
      return { ...state, solutionId: action.solutionId };
    case "STREAM_RESET":
      return { ...state, assumptions: [], steps: [], verification: null, finalPayload: null };
    case "STREAM_ASSUMPTIONS":
      return { ...state, assumptions: action.assumptions };
    case "STREAM_STEP":
      return { ...state, steps: [...state.steps, action.step] };
    case "STREAM_VERIFICATION":
      return { ...state, verification: action.verification };
    case "STREAM_FINAL":
      // Spec rule: final answer is only shown after verification is present.
      if (!state.verification) return state;
      return { ...state, finalPayload: action.payload };
    case "STREAM_DONE":
      if (!state.finalPayload || !state.verification) {
        return {
          ...state,
          phase: "error",
          error: { message: "Çözüm tamamlanmadan sonlandı.", retryable: true },
        };
      }
      return { ...state, phase: "result" };
    case "STREAM_ERROR":
      // Never show final answer or verified badge on mid-stream error.
      return {
        ...state,
        phase: "error",
        finalPayload: null,
        verification: null,
        error: { code: action.code, message: action.message, retryable: action.retryable ?? true },
      };
    case "FAIL":
      return {
        ...state,
        phase: "error",
        error: { code: action.code, message: action.message, retryable: action.retryable ?? true },
      };
    default:
      return state;
  }
}
