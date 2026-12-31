import { describe, expect, it } from "vitest";
import { flowReducer, initialFlowState } from "./flow";
import { createSSEParser, type SSEEvent } from "./sse";
import { formatNumber, formatValueWithUnit, confidenceLevel } from "./format";
import { ExtractionResultSchema, VisualDataSchema } from "./schemas";
import { parseRichMath } from "@/components/RichMathText";
import { difficultyLabel, geomKindLabel, subjectLabel, visualTypeLabel } from "./labels";
import { createPdfPageTicket, verifyPdfPageTicket } from "./security";

describe("flowReducer", () => {
  it("transitions idle -> uploading -> crop -> extracting -> review -> solving -> result", () => {
    let s = flowReducer(initialFlowState, { type: "START_UPLOAD" });
    expect(s.phase).toBe("uploading");

    s = flowReducer(s, {
      type: "UPLOAD_DONE",
      upload: { upload_id: "u1", preview_url: "/api/uploads/u1/preview", width: 800, height: 600, sha256: "abc", faces_detected: 0 },
    });
    expect(s.phase).toBe("crop");

    s = flowReducer(s, { type: "START_EXTRACT" });
    s = flowReducer(s, {
      type: "EXTRACT_DONE",
      extraction: {
        questions: [{ id: "q1", latex: "x=1", plain_text: "x=1", subject: "math", topic: "", difficulty: "easy", confidence: 0.95, warnings: [], parts: [], choices: [] }],
        image_quality: "good", retake_suggested: false, pii: [], injection_suspected: false, exam_context: false,
        safety: { allowed: true, category: "ok", reason: "" }, notices: [],
      },
    });
    expect(s.phase).toBe("review");

    s = flowReducer(s, { type: "START_SOLVE" });
    expect(s.phase).toBe("solving");

    // Final before verification MUST be ignored
    s = flowReducer(s, {
      type: "STREAM_FINAL",
      payload: {
        solution_id: "s1",
        final_answer: { latex: "1", value: 1, unit: "", sig_figs: 1, parts: [] },
        common_mistakes: [], similar_problem: "", constants_used: [], variable_cases: [], topic: "", difficulty: "easy",
      },
    });
    expect(s.finalPayload).toBeNull();

    s = flowReducer(s, { type: "STREAM_VERIFICATION", verification: { method: "SymPy", status: "verified", detail: "ok", checks: [] } });
    s = flowReducer(s, {
      type: "STREAM_FINAL",
      payload: {
        solution_id: "s1",
        final_answer: { latex: "1", value: 1, unit: "", sig_figs: 1, parts: [] },
        common_mistakes: [], similar_problem: "", constants_used: [], variable_cases: [], topic: "", difficulty: "easy",
      },
    });
    s = flowReducer(s, { type: "STREAM_DONE" });
    expect(s.phase).toBe("result");
  });

  it("clears finalPayload and verification on STREAM_ERROR", () => {
    let s = flowReducer(initialFlowState, {
      type: "ENTER_TEXT_QUESTION",
      question: { id: "q1", latex: "x", plain_text: "x", subject: "math", topic: "", difficulty: "easy", confidence: 1, warnings: [], parts: [], choices: [] },
    });
    s = flowReducer(s, { type: "START_SOLVE" });
    s = flowReducer(s, { type: "STREAM_STEP", step: { index: 1, title: "s1", explanation: "e", latex: "x", rule_used: "r", hint: "", is_unit_conversion: false } });
    s = flowReducer(s, { type: "STREAM_ERROR", message: "Mid-stream fail", code: "llm_unavailable" });
    expect(s.phase).toBe("error");
    expect(s.finalPayload).toBeNull();
    expect(s.verification).toBeNull();
    expect(s.steps).toHaveLength(1);
  });

  it("enters pick phase when multiple questions exist", () => {
    const s = flowReducer(initialFlowState, {
      type: "EXTRACT_DONE",
      extraction: {
        questions: [
          { id: "q1", latex: "a", plain_text: "a", subject: "math", topic: "", difficulty: "easy", confidence: 0.9, warnings: [], parts: [], choices: [] },
          { id: "q2", latex: "b", plain_text: "b", subject: "physics", topic: "", difficulty: "easy", confidence: 0.9, warnings: [], parts: [], choices: [] },
        ],
        image_quality: "good", retake_suggested: false, pii: [], injection_suspected: false, exam_context: false,
        safety: { allowed: true, category: "ok", reason: "" }, notices: [],
      },
    });
    expect(s.phase).toBe("pick");
  });
});

describe("createSSEParser", () => {
  it("parses chunked SSE events including multiline data and error events", () => {
    const got: SSEEvent[] = [];
    const p = createSSEParser((e) => got.push(e));
    const raw =
      'event: step\ndata: {"index":1,\ndata: "title":"t"}\n\n' +
      'event: error\ndata: {"code":"llm_unavailable"}\n\n';
    for (let i = 0; i < raw.length; i += 5) p.feed(raw.slice(i, i + 5));
    p.flush();
    expect(got).toHaveLength(2);
    expect(got[0]).toEqual({ event: "step", data: { index: 1, title: "t" } });
    expect(got[1]).toEqual({ event: "error", data: { code: "llm_unavailable" } });
  });
});

describe("format", () => {
  it("formats Turkish decimals with comma and supports units", () => {
    expect(formatNumber(3.14159, "tr", { decimals: 2 })).toBe("3,14");
    expect(formatNumber(3.14159, "en", { decimals: 2 })).toBe("3.14");
    expect(formatValueWithUnit(20.5, "m/s", "tr", { decimals: 1 })).toBe("20,5 m/s");
    expect(confidenceLevel(0.85)).toBe("high");
    expect(confidenceLevel(0.65)).toBe("medium");
    expect(confidenceLevel(0.3)).toBe("low");
  });
});

describe("schemas", () => {
  it("validates shared extraction and visual_data contracts", () => {
    const ext = ExtractionResultSchema.parse({
      questions: [{ id: "q1", latex: "x^2=4", plain_text: "x^2=4", subject: "math", confidence: 0.9 }],
    });
    expect(ext.questions[0].subject).toBe("math");
    const vd = VisualDataSchema.parse({
      visual_type: "circuit",
      seen_summary: "Basit devre",
      circuit: [{ id: "R1", kind: "resistor", label: "R1", value: 4, unit: "ohm", node_a: "n1", node_b: "0", confidence: 0.9 }],
      confidence: 0.9,
    });
    expect(vd.circuit[0].value).toBe(4);
  });
});

describe("parseRichMath and labels", () => {
  it("keeps plain Turkish sentences as wrapping prose", () => {
    const segs = parseRichMath("Basit sarkaçta genlik noktasından serbest bırakılan cismin ivmesi en büyüktür.");
    expect(segs).toEqual([
      { kind: "text", value: "Basit sarkaçta genlik noktasından serbest bırakılan cismin ivmesi en büyüktür." },
    ]);
  });

  it("splits mixed prose and inline LaTeX delimiters cleanly", () => {
    const segs = parseRichMath("Sürat sırasıyla $v_K, v_L$ ve $v_M$ arasındadır.");
    expect(segs.filter((s) => s.kind === "inline")).toHaveLength(2);
    expect(segs[0].kind).toBe("text");
    expect(segs[segs.length - 1].kind).toBe("text");
  });

  it("unwraps accidental \\text{...} prose blocks into wrappable segments", () => {
    const segs = parseRichMath("\\text{Şekilde grafiği verilen doğrusal } f(x) \\text{ fonksiyonunun eğimini bulunuz.}");
    expect(segs.some((s) => s.kind === "text")).toBe(true);
    expect(parseRichMath("\\text{Yalnız I}")).toEqual([{ kind: "text", value: "Yalnız I" }]);
    expect(parseRichMath("\\text{I ve II}")).toEqual([{ kind: "text", value: "I ve II" }]);
    expect(parseRichMath("\\text{I, II ve III}")).toEqual([{ kind: "text", value: "I, II ve III" }]);
    expect(parseRichMath("\\text{12 cm}")).toEqual([{ kind: "text", value: "12 cm" }]);
  });

  it("parses bare LaTeX formulas embedded in Turkish prose without $ delimiters", () => {
    const segs = parseRichMath(
      "y = x\\sqrt{x} ve y = 4\\sqrt{x} denklemlerini birbirine eşitleriz: x\\sqrt{x} = 4\\sqrt{x} \\implies x\\sqrt{x} - 4\\sqrt{x} = 0."
    );
    const inlines = segs.filter((s) => s.kind === "inline").map((s) => s.value);
    expect(inlines.some((v) => v.includes("\\sqrt{x}"))).toBe(true);
    expect(inlines.some((v) => v.includes("\\implies"))).toBe(true);
    const textAll = segs.filter((s) => s.kind === "text").map((s) => s.value).join("");
    expect(textAll).toContain("denklemlerini birbirine eşitleriz");
    expect(textAll).not.toContain("\\sqrt");
    expect(textAll).not.toContain("\\implies");

    const segs2 = parseRichMath(
      "M = \\left[ \\frac{8}{3}x^{3/2} - \\frac{2}{5}x^{5/2} \\right]_0^4 = \\frac{64}{3} - \\frac{64}{5} = \\frac{128}{15} \\approx 8.53."
    );
    expect(segs2.filter((s) => s.kind === "inline").length).toBeGreaterThanOrEqual(1);
    expect(segs2.filter((s) => s.kind === "text").map((s) => s.value).join("")).not.toContain("\\frac");
  });

  it("localizes subject, difficulty, and visual enums in Turkish", () => {
    expect(subjectLabel("physics", "tr")).toBe("Fizik");
    expect(difficultyLabel("easy", "tr")).toBe("Kolay");
    expect(visualTypeLabel("geometry", "tr")).toBe("Geometri şekli");
    expect(geomKindLabel("point", "tr")).toBe("Nokta");
  });
});

describe("security pdf_ticket binding", () => {
  it("binds ticket strictly to both caller IP and exact PDF SHA-256", () => {
    const shaA = "a".repeat(64);
    const shaB = "b".repeat(64);
    const ticket = createPdfPageTicket("203.0.113.10", shaA);
    expect(verifyPdfPageTicket(ticket, "203.0.113.10", shaA)).toBe(true);
    expect(verifyPdfPageTicket(ticket, "203.0.113.10", shaB)).toBe(false);
    expect(verifyPdfPageTicket(ticket, "203.0.113.99", shaA)).toBe(false);
    expect(verifyPdfPageTicket("invalid", "203.0.113.10", shaA)).toBe(false);
  });
});
