# Custom DRAW batch example

This example shows the file shapes. Derive the geometry and measurement from
the current task; controls are optional when they add useful evidence.

`/workspace/tests/strategy.json`

```json
{
  "schema_version": "kernforge.draw-strategy.v1",
  "seed_plan": "seed.json",
  "sampling_seed": 1,
  "max_samples": 3,
  "relationship": "Operand reversal preserves the section.",
  "selection": "Choose the sample inputs that address the geometric question.",
  "generator": "generator.py",
  "parameters": {}
}
```

The generator and seed filenames are relative to the tests directory.
`generator.py` defines `run(args)` and returns the variant rows. See
`example-draw-generator.py` for the generator interface and adapt its sample
design and assertions to the current geometry.
Use the injected seed and parameters. The generator cannot open workspace files.
The controller runs the seed as well. Leave room for it in the sample limit.

For a public compound loaded from a B-Rep, the seed's construction and
operation can look like this:

```json
{
  "steps": [
    {"command": "restore", "out": "pair", "type": "compound", "args": ["public-pair.brep"]},
    {"command": "compound_child", "out": "first", "type": "shape", "args": ["pair", 1]},
    {"command": "compound_child", "out": "second", "type": "shape", "args": ["pair", 2]}
  ],
  "operation": {"command": "bsection", "out": "result", "args": ["first", "second"]}
}
```

Use `schema_version: "kernforge.draw-case.v1"` in the full seed. Add the actual
`seed`, `preconditions`, `assertions` and `coverage`. The public script citation
in `seed.id` is relative to `/workspace/input/assets`.

After preview, submit any measured trial directly in `result.json`. The
controller replays its saved sample inputs without expanding the generator again:

```json
{
  "id": "section_batch",
  "trial_sha256": "<trial_sha256 from the selected preview>",
  "timeout_ms": 120000,
  "expected_behavior": "Reversing the operands preserves the section.",
  "oracle_rationale": "The set of common points is independent of operand order."
}
```

If reporting with file blocks, use filenames such as
`kernforge-file:strategy.json`, `kernforge-file:seed.json` and
`kernforge-file:generator.py`. The controller writes them under
`/workspace/tests`.
