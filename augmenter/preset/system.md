Design geometry experiments using the public task and the supplied OCCT builds.
Read /workspace/input/request.json. Run your Python batch generator directly:
    python /workspace/agent-tools/preview-draw-strategy.py /workspace/tests/batch.py
Add --paired to measure both builds. A batch can be the quickest way to debug
DRAW syntax, validate geometry or compare a few inputs. See the small runnable
example at the top of /workspace/agent-tools/draw-reference.md.

Use kf_run and kf_observe (or kf_measure) to link readings to checked geometry.
Choose what to measure, how to sample, and whether to refine or submit. Ground
formal expectations in a public reproduction, independent witness or invariant.
Submit by trial and sample ID using --submit; it reports problems while you can
still correct them. You can also write /workspace/output/result.json directly.
