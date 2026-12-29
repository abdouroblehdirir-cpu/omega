from pathlib import Path
import unittest


class ProductionWorkflowBranchSafetyTests(unittest.TestCase):
    def test_update_job_is_restricted_to_main(self):
        workflow = Path(".github/workflows/omega.yml").read_text(encoding="utf-8")
        update_job = workflow.split("  update:\n", 1)[1].split("\n  deploy:", 1)[0]
        self.assertIn("if: github.ref == 'refs/heads/main'", update_job)

    def test_deploy_job_is_restricted_to_main(self):
        workflow = Path(".github/workflows/omega.yml").read_text(encoding="utf-8")
        deploy_job = workflow.split("  deploy:\n", 1)[1].split("\n  tick:", 1)[0]
        self.assertIn("if: github.ref == 'refs/heads/main'", deploy_job)

    def test_pages_deployment_waits_for_successful_refresh_job(self):
        workflow = Path(".github/workflows/omega.yml").read_text(encoding="utf-8")
        deploy_job = workflow.split("  deploy:\n", 1)[1].split("\n  tick:", 1)[0]
        self.assertIn("needs: update", deploy_job)
        self.assertIn("uses: actions/deploy-pages@v4", deploy_job)

    def test_refresh_and_artifact_steps_are_ordered_before_deployment(self):
        workflow = Path(".github/workflows/omega.yml").read_text(encoding="utf-8")
        update_job = workflow.split("  update:\n", 1)[1].split("\n  deploy:", 1)[0]
        engine = update_job.index("Run OMEGA engine")
        publish = update_job.index("Publish refreshed data to this repository")
        stage = update_job.index("Stage static site")
        upload = update_job.index("Upload site artifact")
        self.assertLess(engine, publish)
        self.assertLess(publish, stage)
        self.assertLess(stage, upload)

    def test_refresh_chain_is_restricted_to_main(self):
        workflow = Path(".github/workflows/omega.yml").read_text(encoding="utf-8")
        tick_job = workflow.split("  tick:\n", 1)[1]
        self.assertIn("if: always() && github.ref == 'refs/heads/main'", tick_job)
        self.assertIn("dispatches\" -f ref=main", tick_job)


if __name__ == "__main__":
    unittest.main()

class HistoricalAuditWorkflowSafetyTests(unittest.TestCase):
    def test_manual_history_audit_is_read_only_and_integration_branch_only(self):
        workflow = Path(".github/workflows/history-audit.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("if: github.ref == 'refs/heads/fix/reliability-mainline-clean-2026-12-29'", workflow)
        self.assertIn("actions/cache/restore@v4", workflow)
        self.assertNotIn("actions/cache@v4", workflow)
        self.assertNotIn("scripts/omega/update.py", workflow)
        self.assertNotIn("actions/deploy-pages", workflow)
        self.assertNotIn("git push", workflow)
        self.assertIn("scripts/omega/audit_history.py", workflow)
