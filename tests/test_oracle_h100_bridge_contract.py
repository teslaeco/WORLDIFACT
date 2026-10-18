"""Synthetic-only oracle-H100 envelope/state-contract regressions. Zero provider calls."""
import unittest
from tools.oracle_h100_bridge import contract as b

JOB_ID = "b1b1b1b1-1234-4abc-89ab-123456789abc"
SCOPE = "d" * 64


def job():
    return {
        "schemaVersion": 1,
        "revision": "worldifact-oracle-h100-bridge-v1",
        "jobId": JOB_ID,
        "scope": SCOPE,
        "oracleReceiptSha256": "e" * 64,
        "references": dict(b.EXPECTED),
        "mode": "TRUE_MULTIVIEW_4",
        "paidDispatchAuthorized": False,
        "automaticRetryAllowed": False,
    }


def checkpoint(stage):
    return {"jobId": JOB_ID, "scope": SCOPE, "stage": stage,
            "sha256": "a" * 64, "verifiedBy": "TRUSTED_SERVER"}


def assets(make=False):
    names = b.REQUIRED_GAME | (b.REQUIRED_MAKE if make else set())
    return [{"key": f"jobs/{SCOPE}/{JOB_ID}/{name}", "bytes": 1234, "sha256": "c" * 64}
            for name in sorted(names)]


class BridgeTests(unittest.TestCase):
    def test_exact_three_references(self):
        self.assertEqual(b.validate_job(job())["references"], b.EXPECTED)

    def test_no_wrong_canonical_source(self):
        x = job()
        x["references"]["orthographic"] = "0" * 64
        with self.assertRaisesRegex(b.ContractRejected, "REFERENCE_SOURCE_IDENTITY_CHANGED"):
            b.validate_job(x)

    def test_requires_all_reference_roles(self):
        x = job()
        del x["references"]["cinematic"]
        with self.assertRaisesRegex(b.ContractRejected, "REFERENCE_ROLES_INVALID"):
            b.validate_job(x)

    def test_rejects_front_only_reconstruction(self):
        x = job()
        x["mode"] = "FRONTAL_IMAGE"
        with self.assertRaisesRegex(b.ContractRejected, "SINGLE_FRONT_VIEW_UNSUPPORTED"):
            b.validate_job(x)

    def test_no_paid_dispatch_from_metadata(self):
        x = job()
        x["paidDispatchAuthorized"] = True
        with self.assertRaisesRegex(b.ContractRejected, "PAID_ACTIVATION_MUST_BE_SEPARATE"):
            b.validate_job(x)

    def test_no_automatic_cost_retry(self):
        x = job()
        x["automaticRetryAllowed"] = True
        with self.assertRaisesRegex(b.ContractRejected, "PAID_ACTIVATION_MUST_BE_SEPARATE"):
            b.validate_job(x)

    def test_require_original_oracle_receipt(self):
        x = job()
        x["oracleReceiptSha256"] = ""
        with self.assertRaisesRegex(b.ContractRejected, "ORACLE_DURABLE_RECEIPT_MISSING"):
            b.validate_job(x)

    def test_rejects_v1_job_and_scope(self):
        for field, value, error in (("jobId", b.V1_ID, "JOB_ID_INVALID_OR_REUSED"),
                                    ("scope", b.V1_SCOPE, "SCOPE_INVALID_OR_REUSED")):
            x = job()
            x[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(b.ContractRejected, error):
                b.validate_job(x)

    def test_complete_game_references(self):
        j = b.validate_job(job())
        self.assertEqual(set(b.validate_assets(assets(), j)), b.REQUIRED_GAME)
        self.assertEqual(set(b.validate_assets(assets(True), j, make=True)),
                         b.REQUIRED_GAME | b.REQUIRED_MAKE)

    def test_mismatched_cross_job_path(self):
        records = assets()
        records[0]["key"] = records[0]["key"].replace(SCOPE, "b" * 64)
        with self.assertRaisesRegex(b.ContractRejected, "CROSS_JOB_ARTIFACT"):
            b.validate_assets(records, b.validate_job(job()))

    def test_absent_blend(self):
        records = [a for a in assets() if not a["key"].endswith("source.blend")]
        with self.assertRaisesRegex(b.ContractRejected, "INCOMPLETE_ASSET_LIST"):
            b.validate_assets(records, b.validate_job(job()))

    def test_partial_make_is_not_valid(self):
        records = [a for a in assets(True) if not a["key"].endswith("make.3mf")]
        with self.assertRaisesRegex(b.ContractRejected, "INCOMPLETE_ASSET_LIST"):
            b.validate_assets(records, b.validate_job(job()), make=True)

    def test_bad_asset_hash(self):
        records = assets()
        records[0]["sha256"] = "broken"
        with self.assertRaisesRegex(b.ContractRejected, "UNVERIFIED_ASSET_METADATA"):
            b.validate_assets(records, b.validate_job(job()))

    def test_no_skip_from_prepared_to_publication(self):
        with self.assertRaisesRegex(b.ContractRejected, "INVALID_STATE_TRANSITION"):
            b.next_state(b.validate_job(job()), "DRAFT", "GAME_ACCEPTED",
                         evidence=checkpoint("GAME_ACCEPTED"))

    def test_exact_sequence_requires_stage_evidence(self):
        j = b.validate_job(job())
        current = "DRAFT"
        for state in b.STATES[1:-1]:
            if state == "FAILED_RECOVERABLE":
                continue
            if state == "GAME_ACCEPTED" or state in b.NEXT.get(current, set()):
                current = b.next_state(j, current, state, evidence=checkpoint(state))
        self.assertEqual(current, "GAME_ACCEPTED")
        self.assertTrue(b.safe_status(j, current)["gameAvailable"])
        self.assertFalse(b.safe_status(j, current)["makeAvailable"])

    def test_forbid_untrusted_checkpoint(self):
        j = b.validate_job(job())
        e = checkpoint("SOURCE_DURABLE")
        e["verifiedBy"] = "BROWSER"
        with self.assertRaisesRegex(b.ContractRejected, "CHECKPOINT_IDENTITY_OR_ORIGIN_INVALID"):
            b.next_state(j, "DRAFT", "SOURCE_DURABLE", evidence=e)

    def test_failed_result_does_not_trigger_paid_retry(self):
        j = b.validate_job(job())
        self.assertEqual(b.next_state(j, "PROVIDER_SUBMITTED", "FAILED_RECOVERABLE"),
                         "FAILED_RECOVERABLE")
        self.assertFalse(b.safe_status(j, "FAILED_RECOVERABLE")["newPaidRequestAllowed"])
        with self.assertRaisesRegex(b.ContractRejected, "INVALID_STATE_TRANSITION"):
            b.next_state(j, "FAILED_RECOVERABLE", "PROVIDER_SUBMITTED", evidence=checkpoint("PROVIDER_SUBMITTED"))


if __name__ == "__main__":
    unittest.main()
