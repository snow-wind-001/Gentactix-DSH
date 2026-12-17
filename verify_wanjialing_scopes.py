"""Wanjialing process scopes are source-bound and fact-preserving."""
import unittest

from gentactix import historical_initial as hi


BATTLE = "抗日战争-万家岭战役-1938.09下旬至1938.10"


class WanjialingScopeTests(unittest.TestCase):
    def test_all_latest_operations_are_scoped_without_promoting_facts(self):
        definition = hi.definition(BATTLE, "2.0.0")
        operations = [op for phase in definition["phases"] for op in phase.get("operations", [])]
        self.assertEqual(len(operations), 35)
        units = {unit["id"]: unit for unit in definition["units"]}
        for operation in operations:
            self.assertEqual(set(operation["unit_scopes"]), set(operation["unit_ids"]))
            for unit_id, scope in operation["unit_scopes"].items():
                self.assertIn(scope["extent"], {"reference", "elements"})
                self.assertTrue(scope["evidence"])
                for field in ("personnel", "equipment", "position"):
                    self.assertIsNone(units[unit_id]["facts"][field]["value"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
