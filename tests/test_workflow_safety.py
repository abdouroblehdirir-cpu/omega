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

    def test_refresh_chain_is_restricted_to_main(self):
        workflow = Path(".github/workflows/omega.yml").read_text(encoding="utf-8")
        tick_job = workflow.split("  tick:\n", 1)[1]
        self.assertIn("if: always() && github.ref == 'refs/heads/main'", tick_job)
        self.assertIn("dispatches\" -f ref=main", tick_job)


if __name__ == "__main__":
    unittest.main()
