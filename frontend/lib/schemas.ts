import { z } from "zod";

export const SubjectSchema = z.enum([
  "math",
  "physics",
  "chemistry",
  "biology",
  "turkish",
  "history",
  "geography",
  "philosophy",
  "english",
  "other",
]);
export type Subject = z.infer<typeof SubjectSchema>;

export const DifficultySchema = z.enum(["easy", "medium", "hard"]);
export type Difficulty = z.infer<typeof DifficultySchema>;

export const ModeSchema = z.enum(["short", "detailed", "tutor"]);
export type Mode = z.infer<typeof ModeSchema>;

export const VisualTypeSchema = z.enum([
  "none", "function_graph", "motion_graph", "statistics_chart", "titration_curve",
  "energy_diagram", "geometry", "free_body", "incline", "lever", "circuit", "optics",
  "magnetic_field", "lewis", "molecular_structure", "orbital_diagram", "mechanism",
  "periodic_table", "table", "unknown",
]);
export type VisualType = z.infer<typeof VisualTypeSchema>;

export const TickSchema = z.object({
  value: z.number(),
  pixel: z.number().nullable().optional(),
  label_bbox: z.array(z.number()).nullable().optional(),
});

export const CalibrationSchema = z.object({
  a: z.number(),
  b: z.number(),
  residual: z.number(),
  ref_count: z.number(),
  error_pct: z.number(),
  method: z.string().default("opencv_ticks"),
});

export const AxisSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  name: z.enum(["x", "y"]),
  label: z.string().default(""),
  unit: z.string().nullable().optional(),
  scale: z.enum(["linear", "log"]).default("linear"),
  min: z.number().nullable().optional(),
  max: z.number().nullable().optional(),
  ticks: z.array(TickSchema).default([]),
  calibration: CalibrationSchema.nullable().optional(),
});

export const ReadValueSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  label: z.string(),
  value: z.number().nullable().optional(),
  uncertainty: z.number().nullable().optional(),
  unit: z.string().nullable().optional(),
});

export const PointOrCurveSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  kind: z.enum(["point", "curve", "intersection", "bar", "box", "segment"]).default("point"),
  label: z.string().default(""),
  x: z.number().nullable().optional(),
  y: z.number().nullable().optional(),
  uncertainty_x: z.number().nullable().optional(),
  uncertainty_y: z.number().nullable().optional(),
  equation_guess: z.string().nullable().optional(),
  values: z.array(ReadValueSchema).default([]),
  source: z.enum(["llm", "opencv", "user"]).default("llm"),
});

export const VectorSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  label: z.string().default(""),
  magnitude: z.number().nullable().optional(),
  unit: z.string().nullable().optional(),
  direction_deg: z.number().nullable().optional(),
  direction_text: z.string().nullable().optional(),
  application_point: z.string().nullable().optional(),
});

export const GeometryElementSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  kind: z.enum([
    "vertex", "side", "angle", "length", "equal_mark", "right_angle",
    "parallel_mark", "circle", "arc", "point", "other",
  ]),
  label: z.string().default(""),
  value: z.number().nullable().optional(),
  unit: z.string().nullable().optional(),
  refs: z.array(z.string()).default([]),
});

export const CircuitElementSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  kind: z.enum([
    "resistor", "voltage_source", "current_source", "capacitor", "inductor",
    "wire", "switch", "ammeter", "voltmeter", "lamp", "other",
  ]),
  label: z.string().default(""),
  value: z.number().nullable().optional(),
  unit: z.string().nullable().optional(),
  node_a: z.string().default(""),
  node_b: z.string().default(""),
});

export const RDKitInfoSchema = z.object({
  valid: z.boolean(),
  formula: z.string().nullable().optional(),
  mol_weight: z.number().nullable().optional(),
  formal_charge: z.number().nullable().optional(),
  matches_claimed: z.boolean().nullable().optional(),
});

export const ChemStructureSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  name: z.string().default(""),
  smiles: z.string().nullable().optional(),
  formula_claimed: z.string().nullable().optional(),
  atoms_note: z.string().nullable().optional(),
  stereo: z.string().nullable().optional(),
  rdkit: RDKitInfoSchema.nullable().optional(),
});

export const DataTableSchema = z.object({
  id: z.string().default(""),
  confidence: z.number().min(0).max(1).default(0.5),
  bbox: z.array(z.number()).nullable().optional(),
  title: z.string().default(""),
  headers: z.array(z.string()).default([]),
  rows: z.array(z.array(z.string())).default([]),
  units: z.array(z.string().nullable()).default([]),
});

export const UnreadableSchema = z.object({
  id: z.string(),
  description: z.string(),
  location_hint: z.string().default(""),
  user_value: z.string().nullable().optional(),
});

export const ConflictSchema = z.object({
  description: z.string(),
  text_says: z.string(),
  image_says: z.string(),
  chosen: z.enum(["text", "image"]),
  reason: z.string(),
});

export const VisualDataSchema = z.object({
  visual_type: VisualTypeSchema.default("none"),
  seen_summary: z.string().default(""),
  axes: z.array(AxisSchema).default([]),
  points_and_curves: z.array(PointOrCurveSchema).default([]),
  vectors: z.array(VectorSchema).default([]),
  geometry: z.array(GeometryElementSchema).default([]),
  circuit: z.array(CircuitElementSchema).default([]),
  chemistry_structures: z.array(ChemStructureSchema).default([]),
  tables: z.array(DataTableSchema).default([]),
  scale_reliable: z.boolean().nullable().optional(),
  unreadable: z.array(UnreadableSchema).default([]),
  conflicts: z.array(ConflictSchema).default([]),
  confidence: z.number().min(0).max(1).default(0),
});
export type VisualData = z.infer<typeof VisualDataSchema>;

export const QuestionPartSchema = z.object({
  label: z.string(),
  latex: z.string(),
  plain_text: z.string().default(""),
  depends_on: z.array(z.string()).default([]),
});

export const ChoiceSchema = z.object({
  label: z.string(),
  latex: z.string(),
});

export const ExtractedQuestionSchema = z.object({
  id: z.string().default("q1"),
  latex: z.string(),
  plain_text: z.string(),
  subject: SubjectSchema,
  topic: z.string().default(""),
  difficulty: DifficultySchema.default("medium"),
  confidence: z.number().min(0).max(1),
  warnings: z.array(z.string()).default([]),
  parts: z.array(QuestionPartSchema).default([]),
  choices: z.array(ChoiceSchema).default([]),
  visual_data: VisualDataSchema.nullable().optional(),
});
export type ExtractedQuestion = z.infer<typeof ExtractedQuestionSchema>;

export const ExtractionResultSchema = z.object({
  questions: z.array(ExtractedQuestionSchema),
  image_quality: z.enum(["good", "fair", "poor"]).default("good"),
  retake_suggested: z.boolean().default(false),
  pii: z.array(z.object({
    type: z.enum(["name", "id_number", "face", "phone", "email", "other"]),
    bbox: z.array(z.number()).nullable().optional(),
    note: z.string().default(""),
  })).default([]),
  injection_suspected: z.boolean().default(false),
  exam_context: z.boolean().default(false),
  safety: z.object({
    allowed: z.boolean().default(true),
    category: z.enum(["ok", "harmful_chemistry", "weapons", "self_harm", "other"]).default("ok"),
    reason: z.string().default(""),
  }).default({ allowed: true, category: "ok", reason: "" }),
  notices: z.array(z.string()).default([]),
});
export type ExtractionResult = z.infer<typeof ExtractionResultSchema>;

export const StepSchema = z.object({
  index: z.number(),
  title: z.string(),
  why: z.string().optional(),
  explanation: z.string(),
  latex: z.string().default(""),
  rule_used: z.string().default(""),
  hint: z.string().default(""),
  is_unit_conversion: z.boolean().default(false),
});
export type Step = z.infer<typeof StepSchema>;

export const CheckResultSchema = z.object({
  name: z.string(),
  kind: z.enum(["authoritative", "weak", "info"]),
  passed: z.boolean().nullable(),
  detail: z.string().default(""),
});

export const VerificationStatusSchema = z.enum(["verified", "partial", "unverified", "failed"]);
export type VerificationStatus = z.infer<typeof VerificationStatusSchema>;

export const VerificationSchema = z.object({
  method: z.string().default(""),
  status: VerificationStatusSchema.default("unverified"),
  detail: z.string().default(""),
  checks: z.array(CheckResultSchema).default([]),
});
export type Verification = z.infer<typeof VerificationSchema>;

export const PartAnswerSchema = z.object({
  label: z.string(),
  latex: z.string(),
  value: z.number().nullable().optional(),
  unit: z.string().default(""),
});

export const FinalAnswerSchema = z.object({
  latex: z.string(),
  value: z.union([z.number(), z.array(z.number())]).nullable().optional(),
  unit: z.string().default(""),
  sig_figs: z.number().default(3),
  choice: z.string().nullable().optional(),
  parts: z.array(PartAnswerSchema).default([]),
});
export type FinalAnswer = z.infer<typeof FinalAnswerSchema>;

export const ConstantRefSchema = z.object({
  symbol: z.string(),
  value: z.number(),
  unit: z.string().default(""),
});

export const AlternativeSolutionSchema = z.object({
  title: z.string(),
  summary: z.string(),
  steps: z.array(StepSchema).default([]),
});

export const VariableCaseSchema = z.object({
  condition: z.string(),
  result_latex: z.string(),
});

export const OptionAnalysisSchema = z.object({
  label: z.string(),
  verdict: z.enum(["correct", "incorrect", "uncertain"]).default("incorrect"),
  reason: z.string().default(""),
});

export const QuestionAnalysisSchema = z.object({
  question_intent: z.string().default(""),
  is_negative_stem: z.boolean().default(false),
  given_facts: z.array(z.string()).default([]),
  core_concepts: z.array(z.string()).default([]),
  strategy: z.string().default(""),
  option_analyses: z.array(OptionAnalysisSchema).default([]),
});
export type QuestionAnalysis = z.infer<typeof QuestionAnalysisSchema>;

export const FinalPayloadSchema = z.object({
  solution_id: z.string(),
  share_token: z.string().nullable().optional(),
  local_engine: z.string().nullable().optional(),
  analysis: QuestionAnalysisSchema.nullable().optional(),
  final_answer: FinalAnswerSchema,
  key_takeaway: z.string().nullable().optional(),
  common_mistakes: z.array(z.string()).default([]),
  similar_problem: z.string().default(""),
  alternative: AlternativeSolutionSchema.nullable().optional(),
  constants_used: z.array(ConstantRefSchema).default([]),
  variable_cases: z.array(VariableCaseSchema).default([]),
  fbd_svg: z.string().nullable().optional(),
  topic: z.string().default(""),
  difficulty: DifficultySchema.default("medium"),
});
export type FinalPayload = z.infer<typeof FinalPayloadSchema>;
