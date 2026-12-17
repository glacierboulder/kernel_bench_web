# Batch DRAW in one file

Save this as `/workspace/tests/batch.py`:

```python
def run(args):
    return [
        {"parameters": {"width": w}, "observations": [{"name": "faces"}],
         "script": f"""
box a {w} 2 2
box b 0 0 0 1 1 1
kf_run bcommon r a b
kf_measure faces count r face
"""}
        for w in [2, 3, 4][:args["max_samples"]]
    ]
```

Run `python /workspace/agent-tools/preview-draw-strategy.py /workspace/tests/batch.py`.
Add `--paired` for the candidate build. Each output row has a sample ID, inputs,
checks and readings. Edit the same Python file and rerun to try new inputs.
The generator can use regular Python sampling, and gets the remaining sample
limit in `args["max_samples"]`. The controller saves the generated scripts.

Use `kf_run intersect result surface1 surface2` for surface intersections.
Its Tcl return value contains the DRAW result names. For a custom count:
`set curves [kf_run intersect r s1 s2]`, then
`kf_observe curves r [llength $curves]`. Use a known public case to check
what the selected DRAW operation returns. For Booleans use `kf_run bcommon r a b`
and measure with `kf_measure name count r face`, `kf_measure name volume r`
or `kf_measure name valid_shape r`. Use `kf_run 2dintersect {} c1 c2` for 2D.
The batch shows each reading's operation, source and `eligible` status. A reading
emitted once with `kf_observe` or `kf_measure` after a checked `kf_run` can be
referenced by name in `--expect` without listing it in `observations` first.
Raw `KERNFORGE_OBSERVATION` lines are diagnostic only: use `kf_observe` or
`kf_measure` and rerun to make them eligible. A valid input and execution,
adequate precision, a documented basis and replay remain necessary; a measured F value is an allowed basis.

Submit the measured sample with a fixed expectation from an existing oracle, a mathematical relation, or a measured F value:

    python /workspace/agent-tools/preview-draw-strategy.py --submit TRIAL_SHA SAMPLE_ID --expect '{"faces":6}' --basis 'The smaller box lies inside the larger box and has six faces.'

For a tolerance use `{"volume":{"expected":1,"tolerance":0.001}}`. If the
generator already supplies each expected value, expected_behavior and
oracle_rationale, `--submit TRIAL_SHA SAMPLE_ID` suffices. Inspect a saved
sample with `--inspect TRIAL_SHA SAMPLE_ID --side patched`. The full SHA and ID
come from the batch output. Submit only samples justified by the stated basis.
`--submit` checks the trial and observation names immediately and reports errors
without writing a report, so you can correct the submission and try again.

## Declarative DRAW validation

When request.json contains `construct_draw_cases: true`, use only the locked public baseline build provided by the controller. It is read-only. The supplied patch diff and allowed public repair evidence can guide a hypothesis. You may validate a plan during exploration:

    python /workspace/input/validate-draw.py /workspace/tests/section.json

Read the KF_DRAW_VALIDATION receipt. Input validity, execution completion and geometry are separate. If construction or a premise fails, use the remaining budget to decide whether revision is useful; retain unknown results as unknown. A completed baseline geometry failure with valid premises and a justified assertion is useful evidence. Each direct test entry requires id, plan (absolute /workspace/tests/*.json path), timeout_ms (up to 120000), expected_behavior and oracle_rationale. Optional fields include oracle_id and tolerance. Use card_ids for evidence cards listed in request.evidence_cards. For a public seed, cite the original checkpoint; for analytic inputs, justify the geometry from the construction and its independent basis. Keep unsupported results as diagnostics.

Manifest schema `kernforge.draw-case.v1`:

- `steps` contains objects with `command`, `out`, `type`, and `args`. Commands are restore (public asset alias), compound_child (declared compound name and one-based child index), box, psphere, pcylinder, plane, mkface, translate and ttranslate. Refer to already defined objects by name. Declare the produced shape type. Use finite numeric parameters.
- `operation` contains `command`, `out`, `args`, and optional `type` (default shape). Supported operations are bsection, bcut, bcommon, bfuse, mkface and restore. The validator emits the command itself.
- `preconditions` contains typed entries: brep_valid with object, boolean_arguments (uses the actual Boolean operator), or separated / within_distance with two object names and a numeric threshold. Use distance only for the relation it is able to distinguish.
- `assertions` entries always include `basis` (state the mathematical, existing-test, or measured F basis). Count has exactly kind, basis, entity and expected. Length / area / volume have exactly kind, basis, expected and tolerance. Put oracle references in basis. Other kinds are valid_shape for an output B-Rep, empty for a genuinely empty result, or rejected for intentionally invalid input. Specify `purpose: "invalid_input"` and a boolean_arguments premise with `expect: "fail"` for the last case.
- `coverage` states the changed parameter, unchanged premises and covered relation. `seed` is required, with kind analytic, public_asset or public_original, and id (template name or path relative to /workspace/input/assets). Optional `purpose` distinguishes reproduction, regression and protection. For revised plans, use `revision_reason` to record the public diagnostic that justified the change.
- Browse /workspace/input/memory/INDEX.md for the evidence-card catalog and case context. Open cards when their trigger matches your task or a new public observation. Card IDs in request.json identify the readable cards. Cite only cards you used. Generated results and previous validation receipts may help refine a plan. The paired build is the benchmark’s recorded F reference. Existing neighborhood tests are in /workspace/input/assets/existing-neighborhood/.

Choose inputs and controls that answer the current question. When comparing a suspected trigger, state what changes and which geometric relations remain fixed. Identify the measured objects and operation stage. Match the measurement to the property being claimed; for example, 3D length alone does not establish 2D parameter continuity.

Set the optional parameter_strategy field to the matching public category when applicable: shrink_gap, move_trigger_away, rigid_transform, swap_operands, vary_scale, vary_trim or preserve_trigger_in_proxy. Keep exact coordinates and values in the private plan.

For a declarative batch, a strategy JSON uses schema_version
"kernforge.draw-strategy.v1", seed_plan (a sibling DRAW plan filename), integer
sampling_seed, relationship and selection (a brief record of the geometric
relation and how samples were chosen).
Choose an analytic template or public asset as the seed. The controller checks
each expanded sample; the seed is a construction template unless generated as
a sample. Describe any proxy limits in coverage.
Each built-in variant has purpose and edits. An edit is
{step, arg, value}, using zero-based numeric construction argument indices.
Choose sample purposes and controls when they help answer the question. A
variant may set retain to false to measure it during self-check without freezing it.
Include matching assertions and preconditions overrides when the parameter
changes their numeric basis.
The controller applies edits to the seed and uses each resulting plan on both
builds.

For a custom generator, submit generator (a sibling Python filename) and
parameters instead of variants. The isolated function run(args) receives seed,
parameters, sampling_seed and max_samples. Return the same list of variants
using those values and Python built-ins. The script cannot read workspace files;
pass any needed values through parameters instead of importing file helpers.
A custom variant can replace steps or operation;
describe the change and unchanged premises in coverage. Replacement steps
cannot be combined with numeric edits. All steps, operations and checks must
use the declarative DRAW schema. For a generator from a selected card, use
generator_card (the card ID) instead of generator. Adapt a stored script by
saving your own file and submitting generator. The preview returns readings by sample ID. Selected trial samples are replayed unchanged by the
controller on both builds.

To correct a tested oracle on the same input, give the new plan a fresh test ID
and set replaces to the prior test_id from previous_feedback. Keep the input
and preconditions identical. A qualifying replacement supersedes that earlier
test for freeze; use distinct IDs without replaces to retain both assertions.
For a diagnostic-only plan, set retain to false in the test entry.

For an automatic translation sweep, supply sweep instead of variants:
{step: 2, axis: "x", start: 1, end: 3, count: 3}. Add control when a separate
protection sample is useful. Indices are zero-based.

A public seed citation identifies source bytes. Read seed_scope to see whether
the validator matched a literal construction and observed its named topology
check. For a proxy, explain which property you actually checked.


## Standalone and legacy replay

Use draw-probe.py for standalone Tcl measurements with the supplied baseline.
Check observation_errors and distinguish missing readings from geometry failures.
For legacy replay, copy the helper and inputs under /workspace/tests and use
argv (a list of arguments) and cwd (source, build or tests).
A standalone measured Tcl row uses script (an absolute /workspace/tests path)
and observations (name and expected). Emit formal measurements with `kf_observe`
or `kf_measure`. A single declarative row uses plan (an absolute /workspace/tests path).

For a C++ original, write a C++ candidate under `/workspace/tests`. It is compiled against each locked build, linked using the original checkpoint's libraries and receives its inputs in the original order. After checking input validity print `KF_CPP_INPUT_VALID true`, emit each measured numeric or boolean property as `KF_CPP_OBSERVATION name value`, and print `KF_CPP_COMPLETE` only after all measurements execute. Exit zero on a completed measurement. Run `python /workspace/agent-tools/preview-cpp.py /workspace/tests/candidate.cpp` for paired B/F observations. Propose `cpp: "/workspace/tests/candidate.cpp"` with named observations, fixed expectations and tolerances in `/workspace/output/result.json`.

## Public original checks

`/workspace/input/request.json` lists the current task's public checks as `public_tests`, with public inputs, criteria and budgets. Run `python /workspace/agent-tools/public-original.py TEST_ID --side B`, `--side F`, or `--side both`. Each result includes the original verdict, execution details, a comparison with any declared side-specific expectation, and a log path. Completion-only results do not establish geometry correctness.

For generated DRAW samples use `python /workspace/agent-tools/preview-draw-strategy.py generator.py --paired`; the trial and sample IDs can be inspected with `--inspect TRIAL_ID SAMPLE_ID --side patched`. Submit selected samples with `--submit TRIAL_ID SAMPLE_ID --expect '{"count": 1}' --basis "documented basis"`; the output reports how the saved B/F evidence compares to the declared expectations. For C++ use `python /workspace/agent-tools/preview-cpp.py /workspace/tests/candidate.cpp` and the existing C++ submission format.

For a Tcl sample measuring a public CPU regression, set `performance_checkpoint_id` on that generator row to the applicable public test ID from `request.json`. Other samples keep the normal DRAW budget.

For independent DRAW comparisons, such as swapping operands, reload or rebuild the same original inputs before each operation. Boolean operations can modify their operands. If B/F snapshots diverge, the preview reports the first differing operation and operand.

If constructing an input yields different B/F snapshots, prepare that geometry once in an available DRAW build. Save it with `bsave`, put the file directly under `/workspace/tests`, and list its filename in the generator row as `input_files: ["operand.draw"]`. In the measured script use `restore /workspace/tests/operand.draw operand`. The preview pins the file hash and stages the same bytes for B/F. Record how the fixture was constructed and keep the original operation and assertions.

C++ preview can collect extra readings. Submit up to 12 assertions per test and split by scenario when needed. Run `python /workspace/agent-tools/preview-cpp.py --check /workspace/output/result.json` before finishing. Use the supplied input paths from `argv` in C++ candidates.

For multi-step geometry operations use kf_run_script RESULT {OPERANDS...} {DRAW commands}. Put the complete operation setup and execution inside its script argument so precondition checks cannot alter it. kf_run_script checks and records each input B-Rep before the operation. Boolean observations must be JSON true or false, not Tcl numeric 0 or 1.
