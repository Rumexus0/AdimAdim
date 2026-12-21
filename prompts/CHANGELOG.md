# Prompt Changelog

## v1 (initial release)
- `extraction/v1.md`: Multilingual TR/EN text + visual data extraction, prompt-injection defense, multi-question split, unreadable marking (no guessing), text/image conflict reporting, PII and exam-context detection, dangerous chemistry safety classification.
- `solve/v1.md`: Step-by-step pedagogical solver (short/detailed/tutor modes), physical constants table injection, unit conversions as explicit steps, sign conventions & optional simple FBD SVG, variable-case solving for unreadable values, single optional alternative method.
- `formalize/v1.md`: Independent question-only formalization into `FormalProblem` for Python SymPy/pint/RDKit/MNA verification.
- `chat/v1.md`: Solution-contextual follow-up Q&A with STEM scope enforcement and prompt-injection defense.
- `refusal/v1.md`: Polite STEM-redirecting refusals for out-of-scope and unsafe requests.
- `combined/v1.md`: Experimental single-call extraction + solve prompt for latency/cost benchmarking (`PIPELINE_COMBINED=true`).
