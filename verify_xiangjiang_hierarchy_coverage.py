"""Parent coverage is explicit and partial where only child identities are sourced."""
import unittest

from gentactix import historical_initial as hi

BATTLE = '红军长征-湘江战役-1934.11.25至1934.12.01'


class XiangjiangHierarchyCoverageTests(unittest.TestCase):
    def test_previous_version_is_unchanged(self):
        old = hi.definition(BATTLE, '1.3.0')
        self.assertTrue(any(u['parent_id'] and 'children_coverage' not in u for u in old['units']))

    def test_new_version_marks_only_existing_parents_partial(self):
        old = hi.definition(BATTLE, '1.3.0')
        new = hi.definition(BATTLE, '1.4.0')
        self.assertEqual(len(old['units']), len(new['units']))
        ids = {u['id'] for u in new['units']}
        parents = {u['parent_id'] for u in new['units'] if u.get('parent_id') in ids}
        old_coverage = {u['id'] for u in old['units'] if u.get('children_coverage')}
        rows = [u for u in new['units'] if u.get('children_coverage')]
        added = [u for u in rows if u['id'] not in old_coverage]
        self.assertEqual(len(added), 7)
        self.assertTrue(all(u['id'] in parents and u['children_coverage']['status'] == 'partial' for u in added))
        self.assertTrue(all('未核' in u['children_coverage']['scope'] for u in added))
        self.assertTrue(all(u['children_coverage']['evidence'] for u in added))

    def test_no_fact_or_command_fields_are_promoted(self):
        new = hi.definition(BATTLE, '1.4.0')
        self.assertTrue(all(u['facts']['personnel']['value'] is None
                            and u['facts']['equipment']['value'] is None
                            and u['facts']['position']['value'] is None
                            for u in new['units']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
