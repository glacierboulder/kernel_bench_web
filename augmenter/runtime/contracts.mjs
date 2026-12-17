import { assert, id, integer, object, text } from './io.mjs';

export const SCHEMA = 'kernforge.exchange.v1';
export const MAX_TEST_OBSERVATIONS = 12;
export function commandSpec(raw) {
  object(raw, 'command'); id(raw.id);
  assert(Array.isArray(raw.argv) && raw.argv.length > 0 && raw.argv.length <= 100, 'argv required');
  raw.argv.forEach(x => text(x, 'argv item', 8192));
  assert(['source', 'build', 'tests'].includes(raw.cwd), 'command cwd must be source, build or tests');
  integer(raw.timeout_ms, 'command timeout_ms', 100, 3600000);
  return { id: raw.id, argv: raw.argv, cwd: raw.cwd, timeout_ms: raw.timeout_ms };
}
export function testResult(raw, draw = null) {
  object(raw, 'Test Augmenter result'); assert(raw.schema_version === SCHEMA && raw.role === 'test_augmenter', 'invalid Test Augmenter result');
  text(raw.summary, 'Test Augmenter summary');
  assert(['tests_proposed', 'no_counterexample', 'unable_to_assess'].includes(raw.status), 'invalid Test Augmenter status');
  assert(Array.isArray(raw.tests) && raw.tests.length <= 10, 'Test Augmenter tests: at most 10');
  const description = value => Array.isArray(value) ? value.join('\n') : typeof value === 'string' ? value : '';
  const normalizeTestCwd = cwd => ({ '/workspace/source': 'source', '/workspace/build': 'build', '/workspace/tests': 'tests' })[cwd] ?? cwd;
  const tests = [], invalid_tests = Array.isArray(raw.invalid_tests) ? [...raw.invalid_tests] : [];
  for (const [index, t] of raw.tests.entries()) {
    try {
      // Accept only the three exact sandbox mount aliases. In particular,
      // /workspace itself is not a cwd and cannot widen the execution root.
      for(const field of ['card_ids','case_ids']) if(t[field]!==undefined) {
        assert(Array.isArray(t[field])&&t[field].length<=10&&t[field].every(value=>typeof value==='string'&&/^[A-Za-z0-9_-]{1,256}$/.test(value)),
          `invalid ${field} reference`);
      }
      if (t.plan !== undefined) assert(typeof t.plan === 'string' && /^\/workspace\/tests\/[A-Za-z0-9][A-Za-z0-9_.-]*\.json$/.test(t.plan), 'plan must be a JSON file directly under /workspace/tests');
      if (t.strategy !== undefined) assert(!t.plan && typeof t.strategy==='string' &&
        /^\/workspace\/tests\/[A-Za-z0-9][A-Za-z0-9_.-]*\.json$/.test(t.strategy), 'strategy must be a JSON file directly under /workspace/tests');
      if(t.trial_sha256!==undefined){
        assert(draw&&!t.plan&&!t.strategy&&!t.script&&/^[a-f0-9]{64}$/.test(t.trial_sha256),
          'trial_sha256 must reference a measured DRAW trial');
        if(t.selected_sample_ids!==undefined)assert(Array.isArray(t.selected_sample_ids)&&t.selected_sample_ids.length>0&&
          t.selected_sample_ids.length<=10&&t.selected_sample_ids.every(value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value))&&
          new Set(t.selected_sample_ids).size===t.selected_sample_ids.length,'invalid selected_sample_ids');
      }
      if(t.cpp!==undefined){
        assert(draw&&!t.plan&&!t.strategy&&!t.script&&typeof t.cpp==='string'&&
          /^\/workspace\/tests\/[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:cpp|cxx)$/.test(t.cpp),
          'cpp must be a C++ file directly under /workspace/tests');
      }
      if(t.script!==undefined||t.cpp!==undefined||t.trial_sha256&&t.observations!==undefined){
        if(t.script!==undefined)
        assert(draw&&!t.plan&&!t.strategy&&typeof t.script==='string'&&
          /^\/workspace\/tests\/[A-Za-z0-9][A-Za-z0-9_.-]*\.tcl$/.test(t.script),'script must be a Tcl file directly under /workspace/tests');
        assert(Array.isArray(t.observations), 'observation assertions must be an array');
        assert(t.observations.length<=MAX_TEST_OBSERVATIONS,
          `${t.id}: ${t.observations.length} observations exceeds the limit of ${MAX_TEST_OBSERVATIONS} per test; select essential assertions or split by scenario`);
        assert((draw?.exploration||t.observations.length>0)&&
          t.observations.every(row=>row&&typeof row.name==='string'&&/^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(row.name)&&
            (draw?.exploration&&row.expected===undefined||typeof row.expected==='boolean'||Number.isFinite(row.expected))&&
            (row.tolerance===undefined||Number.isFinite(row.expected)&&Number.isFinite(row.tolerance)&&row.tolerance>=0))&&
          new Set(t.observations.map(row=>row.name)).size===t.observations.length,'script needs distinct numeric or boolean observation assertions');
      }
      if(t.performance_checkpoint_id!==undefined)assert(t.script&&typeof t.performance_checkpoint_id==='string'&&
        /^[A-Za-z0-9_.-]{1,96}$/.test(t.performance_checkpoint_id),'performance_checkpoint_id must name a public Tcl checkpoint');
      if (t.retain !== undefined) assert((t.plan||t.script||t.cpp||t.trial_sha256) && typeof t.retain==='boolean', 'retain must be a boolean on a test');
      if (t.replaces !== undefined) assert((t.plan||t.script) && typeof t.replaces==='string' &&
        /^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/.test(t.replaces), 'replaces must name a previous DRAW test ID');
      if (draw) {
        assert(t.plan || t.strategy || t.script || t.cpp || t.trial_sha256, 'deliver a plan, measured script or saved trial reference');
        assert((t.card_ids??[]).every(id=>draw.cardIds.includes(id)), 'card_ids must name selected evidence cards');
        assert((t.case_ids??[]).every(id=>draw.caseIds.includes(id)), 'case_ids must name selected historical tests; cite public originals in the plan seed or assertion basis');
      }
      const command = t.trial_sha256 ? {id:id(t.id),timeout_ms:integer(t.timeout_ms,'test timeout_ms',100,3600000)} : commandSpec({ ...t,
        ...(t.plan || t.strategy ? {argv:['python','/workspace/input/validate-draw.py',t.plan??t.strategy],cwd:'build'} :
          t.script ? {argv:['python','/workspace/input/draw-probe.py',t.script,'--output','/workspace/output'],cwd:'tests'} :
          t.cpp ? {argv:['python','/workspace/input/cpp-probe.py',t.cpp,'--manifest','/workspace/input/assets/public-original/manifest.json'],cwd:'tests'} : {cwd:normalizeTestCwd(t?.cwd)}) });
      if (tests.some(old => old.id === command.id)) throw Error('duplicate test id');
      const oracle = description(t.oracle_rationale);
      const expected = description(t.expected_behavior);
      if((t.script||t.cpp)&&!draw?.exploration)assert(oracle.trim()&&expected.trim(),'script needs expected behavior and an independent oracle rationale');
      tests.push({ ...command, ...(t.plan ? {plan:t.plan} : {}), ...(t.strategy ? {strategy:t.strategy} : {}), ...(t.replaces ? {replaces:t.replaces} : {}), ...(t.retain===false ? {retain:false} : {}),
        ...(t.trial_sha256 ? {trial_sha256:t.trial_sha256,...(t.selected_sample_ids?{selected_sample_ids:t.selected_sample_ids}:{})} : {}),
        ...(t.script?{script:t.script}:{}), ...(t.cpp?{cpp:t.cpp}:{}), ...(t.observations&&(t.script||t.cpp||t.trial_sha256)?{observations:t.observations.map(({name,expected,tolerance})=>({name,expected,...(tolerance===undefined?{}:{tolerance})}))}:{}),
        ...(t.performance_checkpoint_id?{performance_checkpoint_id:t.performance_checkpoint_id}:{}),
        ...(t.card_ids ? {card_ids:t.card_ids} : {}), ...(t.case_ids ? {case_ids:t.case_ids} : {}), expected_behavior: expected, oracle_rationale: oracle,
        ...(t.oracle_id ? { oracle_id: t.oracle_id } : {}),
        ...(t.finding_type ? { finding_type: t.finding_type } : {}),
        ...(t.tolerance !== undefined ? { tolerance: t.tolerance } : {}),
        ...(t.preconditions ? { preconditions: description(t.preconditions) } : {}),
        ...(!t.trial_sha256&&(!oracle.trim() || !expected.trim()) ? { review_pending: 'missing oracle rationale or expected behavior' } : {}) });
    } catch (error) {
      invalid_tests.push({ index, id: t?.id ?? null, reason: error.message, raw: t });
    }
  }
  return { schema_version: SCHEMA, role: 'test_augmenter', status: tests.length ? 'tests_proposed' : invalid_tests.length ? 'unable_to_assess' : raw.status,
    summary: raw.summary, tests, ...(invalid_tests.length ? { invalid_tests } : {}) };
}
