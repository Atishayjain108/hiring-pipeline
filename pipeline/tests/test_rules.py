from django.test import SimpleTestCase

from pipeline.rules import STAGES, Refusal, decide


class DecideRulesTests(SimpleTestCase):
    def test_move_to_next_stage_succeeds_for_every_adjacent_pair(self):
        for idx in range(len(STAGES) - 1):
            current = STAGES[idx]
            nxt = STAGES[idx + 1]
            self.assertEqual(decide(current, None, "move", target=nxt), nxt)

    def test_skip_is_refused_and_names_next_stage(self):
        result = decide("screening", None, "move", target="offer")
        self.assertIsInstance(result, Refusal)
        self.assertEqual(result.code, "skip_not_allowed")
        self.assertIn("interview", result.message)

    def test_backward_and_same_stage_moves_are_refused(self):
        same = decide("screening", None, "move", target="screening")
        self.assertIsInstance(same, Refusal)
        self.assertEqual(same.code, "backward_not_allowed")

        earlier = decide("offer", None, "move", target="applied")
        self.assertIsInstance(earlier, Refusal)
        self.assertEqual(earlier.code, "backward_not_allowed")

    def test_unknown_stage_is_refused(self):
        for bad_target in ("bogus", "", None, "rejected"):
            result = decide("applied", None, "move", target=bad_target)
            self.assertIsInstance(result, Refusal)
            self.assertEqual(result.code, "unknown_stage")

    def test_move_from_hired_is_refused(self):
        result = decide("hired", None, "move", target="offer")
        self.assertIsInstance(result, Refusal)
        self.assertEqual(result.code, "terminal_stage")

    def test_move_from_rejected_is_refused(self):
        result = decide("rejected", "screening", "move", target="interview")
        self.assertIsInstance(result, Refusal)
        self.assertEqual(result.code, "application_rejected")

    def test_reject_from_every_stage_including_hired(self):
        for stage in STAGES:
            self.assertEqual(decide(stage, None, "reject"), "rejected")

    def test_reject_when_already_rejected_is_refused(self):
        result = decide("rejected", "applied", "reject")
        self.assertIsInstance(result, Refusal)
        self.assertEqual(result.code, "already_rejected")

    def test_reinstate_when_not_rejected_is_refused(self):
        for stage in STAGES:
            result = decide(stage, None, "reinstate")
            self.assertIsInstance(result, Refusal)
            self.assertEqual(result.code, "not_rejected")

    def test_reinstate_returns_rejected_from_stage(self):
        for stage in STAGES:
            self.assertEqual(decide("rejected", stage, "reinstate"), stage)
