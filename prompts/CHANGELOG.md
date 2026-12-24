# Prompt Changelog

## v2 (precision OCR & explanatory pedagogy upgrade)
- `extraction/v2.md`: Added student pencil-scribble / circled-choice ignore protocol on printed exam questions, zoomed-tile cross-checking rules for tiny exponents/subscripts/signs, and ÖSYM/MEB Roman-numeral & negative-stem fidelity rules.
- `solve/v2.md`: Added mandatory step-level `why` ("Neden bu adımı yapıyoruz?" intuition), intermediate substitution requirement (no multi-step algebraic jumps), concrete distractor trap explanations in `option_analyses`, and `key_takeaway` ("Bu Sorudan Aklında Kalsın") exam insight.
- `chat/v2.md`: Added visual-diagram follow-up guidance, intermediate sub-step breakdown, and concrete analogy/mini-example tutoring style.

## v1 (initial release)
- `extraction/v1.md`: Multilingual TR/EN text + visual data extraction, prompt-injection defense, multi-question split, unreadable marking (no guessing), text/image conflict reporting, PII and exam-context detection, dangerous chemistry safety classification.
- `solve/v1.md`: Step-by-step pedagogical solver (short/detailed/tutor modes), physical constants table injection, unit conversions as explicit steps, sign conventions & optional simple FBD SVG, variable-case solving for unreadable values, single optional alternative method.
- `formalize/v1.md`: Independent question-only formalization into `FormalProblem` for Python SymPy/pint/RDKit/MNA verification.
- `chat/v1.md`: Solution-contextual follow-up Q&A with STEM scope enforcement and prompt-injection defense.
- `refusal/v1.md`: Polite STEM-redirecting refusals for out-of-scope and unsafe requests.
- `combined/v1.md`: Experimental single-call extraction + solve prompt for latency/cost benchmarking (`PIPELINE_COMBINED=true`).
