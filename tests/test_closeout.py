import copy
import json
import math
from pathlib import Path
import signal
import unittest
from unittest.mock import patch

from backend import d308
from backend.checkpoints import evaluation_run_status
from backend.suite_driver import candidate_timeout, checkpoint_status

FIXTURE = Path(__file__).parent / "fixtures/d308"
ROOT = Path(__file__).parents[1] / "benchmarks/occt"


class Coverage(unittest.TestCase):
    def setUp(self):
        self.text = (FIXTURE / "Official.txt").read_text()
        self.tol, self.branches = d308.parse(self.text)

    def test_cover_is_geometric(self):
        south, north = self.branches
        left, right = d308.bisect(south[0])
        reverse = [seg[::-1] for seg in south[::-1]]
        periodic = [
            [[p[:5] + (p[5] + 2 * math.pi, p[6]) for p in seg] for seg in b]
            for b in self.branches
        ]
        for branches in (
            self.branches,
            [north, reverse],
            [reverse + north],
            [[left], [right], north],
            periodic,
        ):
            self.assertLessEqual(
                d308.certify(self.tol, branches)["coverage_upper"], d308.TUBE
            )

    def test_missing_overlap_gap_and_bad_mapping(self):
        south, north = self.branches
        left, right = d308.bisect(south[0])
        middle, end = d308.bisect(right)
        cases = [
            [south],
            [south, north, south],
            [[left], north],
            [[left], [end], north],
            [[left], [right], [middle], north],
        ]
        for index in (1, 3):
            changed = copy.deepcopy(self.branches)
            p = list(changed[0][0][2])
            p[index] += 0.03
            changed[0][0][2] = tuple(p)
            cases.append(changed)
        for branches in cases:
            with self.assertRaises(d308.Reject):
                d308.certify(self.tol, branches)
        with self.assertRaises(d308.Reject):
            d308.certify(*d308.parse((FIXTURE / "B.txt").read_text()))
        with self.assertRaises(d308.Reject):
            d308.certify(float("nan"), self.branches)

    def test_requires_matching_draw_receipt(self):
        lines = [f"D308_REPORTED_TOLERANCE={self.tol}"]
        for i, branch in enumerate(self.branches, 1):
            start, end = (
                " ".join(map(str, p[:3])) for p in (branch[0][0], branch[-1][-1])
            )
            lines.append(f"D308_BRANCH={i} range=0,1 start={start} end={end}")
        data = dict(
            protocol="occt-checkpoint-v1",
            checkpoint_id="M27310_2_d308",
            case_sha256=d308.CASE,
            status="inconclusive",
            pending_requirements=d308.PENDING,
            driver_process_return_code=1,
            return_code=1,
            runner_process_return_code=0,
            timed_out=False,
            passed=False,
            oracle_ran=False,
            raw_result=dict(
                status="inconclusive",
                pending_requirements=d308.PENDING,
                observed_assertion_events=[
                    dict(id=k, status="PASS") for k in d308.ASSERTIONS
                ],
                base_runner=dict(stdout_tail="\n".join(lines)),
            ),
        )
        with patch.object(d308, "measure", return_value=self.text) as measure:
            for changes in (
                dict(case_sha256=""),
                dict(timed_out=True),
                dict(status="geometry_fail"),
            ):
                item = {**data, **changes}
                self.assertIs(d308.resolve(item, None, None, None, None), item)
            measure.assert_not_called()
            result = d308.resolve(data, None, None, None, None)
            self.assertEqual(result["pending_requirements"], [])
            self.assertEqual(
                checkpoint_status(dict(passed=True, result=result)), "passed"
            )
            measure.return_value = self.text + "malformed"
            self.assertEqual(
                d308.resolve(data, None, None, None, None)["status"], "inconclusive"
            )


class CloseoutTests(unittest.TestCase):
    def test_confirmed_timeouts_only(self):
        raw = dict(
            protocol="occt-checkpoint-v1",
            status="timeout",
            timed_out=True,
            passed=False,
            oracle_ran=False,
            reason="cpu_limit",
            return_code=-signal.SIGXCPU,
        )
        run = dict(phase="run", result=raw, passed=False)
        self.assertTrue(candidate_timeout(run))
        self.assertFalse(candidate_timeout({**run, "phase": "compile"}))
        self.assertFalse(candidate_timeout(dict(result=raw, passed=False)))
        self.assertFalse(candidate_timeout(dict(run, result=dict(raw, return_code=-9))))
        draw = dict(result=dict(raw, raw_result=dict(base_runner=raw)), passed=False)
        self.assertTrue(candidate_timeout(draw))
        for verified, status in [(True, "failed"), (False, "inconclusive")]:
            self.assertEqual(
                evaluation_run_status(
                    dict(tests=[dict(status="timeout", candidate_timeout=verified)]), 1
                ),
                status,
            )

    def test_excluded_candidates_cannot_be_scored(self):
        rows = json.loads((ROOT / "evaluation/augmentations.json").read_text())[
            "issues"
        ]
        exclusions = []
        for row in rows:
            for candidate in row.get("candidates", []):
                if candidate.get("admission") == "excluded":
                    excluded = candidate["excluded_checkpoint_id"]
                    suite = ROOT / "issues" / row["issue_id"] / "1/suite.json"
                    self.assertNotIn(
                        excluded,
                        [c["id"] for c in json.loads(suite.read_text())["checkpoints"]],
                    )
                    if excluded.startswith("augment-coons"):
                        exclusions.append(excluded)
        self.assertEqual(len(exclusions), 12)
