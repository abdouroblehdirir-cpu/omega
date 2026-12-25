import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega.update import source_audit_fields


class SourceFreshnessAuditTests(unittest.TestCase):
    def test_direct_request_is_marked_fresh_with_explicit_basis(self):
        result = source_audit_fields()
        self.assertEqual(result["freshness"], "fresh")
        self.assertEqual(result["freshness_basis"], "network_request")
        self.assertTrue(result["checked_at"].endswith("Z"))
        self.assertNotIn("max_cache_age_hours", result)

    def test_cached_source_exposes_its_maximum_cache_age(self):
        result = source_audit_fields(12)
        self.assertEqual(result["freshness"], "fresh")
        self.assertEqual(result["freshness_basis"], "cache_policy")
        self.assertEqual(result["max_cache_age_hours"], 12)

    def test_failed_provider_is_not_mislabeled_fresh(self):
        result = source_audit_fields(available=False)
        self.assertEqual(result["freshness"], "unavailable")
        self.assertEqual(result["freshness_basis"], "request_failed")
        self.assertTrue(result["checked_at"].endswith("Z"))


if __name__ == "__main__":
    unittest.main()
