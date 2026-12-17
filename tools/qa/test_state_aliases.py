"""Regression for historical imports and sparse updates in either spelling."""
import unittest

from gentactix import integrity, state


class SparseFields(unittest.TestCase):
    def test_sparse_update_never_restores_an_older_spelling(self):
        for old in ('hp','兵力','HP','兵力值','health'):
            for new in ('hp','兵力','HP','兵力值','health'):
                with self.subTest(old=old, new=new):
                    current = {new:0}
                    filled = integrity._merge_missing_fields({old:100,'node_name':'旧地标'},current)
                    self.assertEqual(current,{new:0})
                    self.assertEqual(filled,[])
                    self.assertEqual(integrity.unit_hp(current),0)

    def test_legacy_coordinates_override_missing_standard_keys(self):
        self.assertEqual(state.extract_lat_lng(dict(lat=None,lng=None,纬度=0,经度=17)),(0,17))
        self.assertEqual(state.extract_lat_lng(dict(lat='',lng='',latitude=8,longitude=0)),(8,0))
        self.assertEqual(state.extract_lat_lng(dict(lat=0,lng=0,纬度=30,经度=17)),(0,0))

    def test_old_english_coordinates_do_not_override_new_localized_values(self):
        record = {'纬度':0,'经度':17}
        self.assertEqual(integrity._merge_missing_fields({'lat':20,'lng':30},record),[])
        self.assertEqual(state.extract_lat_lng(record),(0,17))

    def test_absent_values_are_restored_once_from_canonical_data(self):
        previous = {'纬度':10,'lat':20,'custom':{'a':1}}
        current = {}
        self.assertEqual(set(integrity._merge_missing_fields(previous,current)),{'lat','custom'})
        self.assertEqual(integrity._merge_missing_fields(previous,current),[])
        self.assertEqual(current,{'lat':20,'custom':{'a':1}})
        self.assertIsNot(current['custom'],previous['custom'])

    def test_invalid_integer_cannot_crash_import(self):
        self.assertIsNone(integrity.unit_hp({'hp':10**400}))
