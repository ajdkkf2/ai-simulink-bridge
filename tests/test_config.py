"""Path detection: the package must find its resources without env vars."""
import unittest

from aibridge import config


class ConfigTest(unittest.TestCase):
    def test_repo_root_detected(self):
        self.assertTrue((config.ROOT / "matlab").is_dir(), config.ROOT)
        self.assertTrue((config.ROOT / "skill").is_dir(), config.ROOT)

    def test_default_model_points_into_examples(self):
        self.assertEqual(config.DEFAULT_MODEL.name, "three_phase_bridge.slx")
        self.assertEqual(config.DEFAULT_MODEL.parent.parent.name, "examples")

    def test_matlab_dir_holds_helpers(self):
        helpers = list(config.MATLAB_DIR.glob("aib_*.m"))
        self.assertGreaterEqual(len(helpers), 6, [p.name for p in helpers])

    def test_mode_is_one_of_three(self):
        self.assertIn(config.MATLAB_MODE, ("auto", "start", "attach"))


if __name__ == "__main__":
    unittest.main()
