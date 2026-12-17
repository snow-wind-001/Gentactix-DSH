"""Maogong transfer operations keep collective-source scope explicit."""
import unittest

from gentactix import historical_initial as hi


BATTLE = "红军长征-懋功会师与雪山草地转移-1935.06.12至1935.09.12"


class MaogongScopeTests(unittest.TestCase):
    def test_all_three_operations_are_scoped_without_filling_facts(self):
        definition = hi.definition(BATTLE, "1.2.0")
        operations = [op for phase in definition["phases"] for op in phase.get("operations", [])]
        self.assertEqual(len(operations), 3)
        units = {unit["id"]: unit for unit in definition["units"]}
        for operation in operations:
            self.assertEqual(set(operation["unit_scopes"]), set(operation["unit_ids"]))
            for unit_id, scope in operation["unit_scopes"].items():
                self.assertIn(scope["extent"], {"reference", "elements"})
                self.assertTrue(scope["evidence"])
                self.assertIsNone(units[unit_id]["facts"]["personnel"]["value"])
                self.assertIsNone(units[unit_id]["facts"]["equipment"]["value"])
                self.assertIsNone(units[unit_id]["facts"]["position"]["value"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
