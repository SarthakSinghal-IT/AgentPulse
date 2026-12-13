from datetime import datetime, timedelta, timezone
from unittest import TestCase
from backend.agentpulse.read import summarize


class StatisticsTests(TestCase):
    def test_percentiles_thresholds_and_empty(self):
        end = datetime.now(timezone.utc)
        def report(spans):
            return summarize(spans, [], [], [], [], end-timedelta(hours=1), end)
        self.assertIsNone(report([])["p95"])
        spans = [dict(duration_ms=i*100, estimated_cost=i/100, agent_id="a",
                      workflow_id="w", input_tokens=i, output_tokens=0,
                      end_at=end.isoformat(), status="success") for i in range(1,21)]
        data = report(spans)
        self.assertEqual((data["p50"], data["p95"]), (1000, 1900))
        self.assertEqual((data["slow"], data["over_budget"]), (1, 9))
        self.assertEqual(data["expensive"][0]["estimated_cost"], .2)
