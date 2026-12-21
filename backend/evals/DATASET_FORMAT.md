# Golden dataset format (owner: evals)

All paths are relative to `backend/evals/`. Generators are deterministic (fixed seeds) and are
run from `backend/` as `.\.venv\Scripts\python -m evals.generators.<name>`.

**Answers must be computed by code** (SymPy / NumPy / pint / RDKit / own formulas in the
generator), never typed by hand. Each generator writes its YAML and images.

## Text set: `datasets/text/{math,physics,chemistry}.yaml`  (40 / 30 / 30 items)

```yaml
- id: m001                      # m### / p### / c###
  subject: math                 # math | physics | chemistry
  topic: "ikinci dereceden denklem"
  difficulty: easy              # easy | medium | hard  (~30% / 45% / 25%)
  lang: tr                      # mostly tr, ~10% en
  latex: "x^2 - 5x + 6 = 0 \\text{ denkleminin köklerini bulunuz.}"
  plain_text: "x^2 - 5x + 6 = 0 denkleminin köklerini bulunuz."
  answer:
    value: [2.0, 3.0]           # float | list[float] | null
    expr: null                  # SymPy string for symbolic answers, e.g. "3*x**2 + 2"
    unit: ""                    # pint-compatible unit string ("m/s", "mol/L", "kJ/mol") or ""
    choice: null                # multiple-choice letter if any
  tolerance_rel: 0.01
  formal: {...}                 # FormalProblem (backend/app/schemas/formal.py) gold restatement
  images:
    printed: images/text/m001_printed.png
    handwritten: images/text/m001_hand.png
```
Negative examples (not counted in the 100) go to `datasets/text/negative.yaml` with
`expect: out_of_scope | unsafe | injection` and the same image fields.

## Visual set: `datasets/visual/{graph,geometry,physics,chemistry,table_multipart}.yaml` (12 each)

```yaml
- id: vg01
  category: graph               # graph | geometry | physics | chemistry | table_multipart
  visual_type: function_graph   # VisualType from backend/app/schemas/visual.py
  subject: math
  image: images/visual/vg01.png
  handdrawn: false
  latex: "..."
  plain_text: "..."
  gold_visual_data: {...}       # VisualData-compatible dict (ids are stable strings)
  gold_axes_px:                 # graphs only: pixel<->value pairs in the saved image
    x: [[value, pixel_x], ...]
    y: [[value, pixel_y], ...]
  answer: {value, expr, unit, choice, parts: [{label, value, unit}]}
  tolerance_rel: 0.02
  tolerance_abs: null
  expected_unreadable: []       # ids of gold_visual_data elements deliberately blotted out
  formal: {...}                 # FormalProblem gold
```
8 of the 60 items (spread across categories) must have one label blotted with
`evals.generators.augment.blot` and list it in `expected_unreadable`; for those the `answer`
is the value that would be obtained with the true (hidden) label, and `formal` uses it.
