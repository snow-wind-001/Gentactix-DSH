"""Release and QA subprocesses must ignore an activated ROS installation."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parent
ROS_KEYS = (
    "PYTHONPATH", "AMENT_PREFIX_PATH", "COLCON_PREFIX_PATH", "ROS_DISTRO",
    "ROS_VERSION", "ROS_PYTHON_VERSION", "ROS_LOCALHOST_ONLY",
)


class EnvironmentIsolationTests(unittest.TestCase):
    def test_offline_gate_removes_ros_package_discovery_variables(self):
        source = (ROOT / "verify_all.py").read_text(encoding="utf-8")
        for key in ROS_KEYS:
            self.assertIn(repr(key), source)

    def test_frozen_builders_remove_the_same_ros_variables(self):
        for path in (ROOT / "tools/build_linux.py", ROOT / "tools/qa/afsim_frozen.py"):
            source = path.read_text(encoding="utf-8")
            for key in ROS_KEYS:
                self.assertIn(repr(key), source, str(path))


if __name__ == "__main__":
    unittest.main()
