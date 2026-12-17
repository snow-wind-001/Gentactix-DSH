"""Validate public map coordinates, including malformed values from JSON."""
import unittest
from unittest.mock import patch

from gentactix import config, geo


class CoordinateInputs(unittest.TestCase):
    def test_large_json_integer_is_rejected(self):
        value = 10 ** 400
        self.assertIsNone(config.to_float(value))
        self.assertFalse(geo.is_water_precise(0,value))
        self.assertEqual(geo.force_into_water(value,0),(value,0))

    def test_outside_world_is_not_silently_wrapped_or_clamped(self):
        with patch.object(geo,'is_water_precise',return_value=True) as water:
            for pair in [(91,3),(-91,3),(30,181),(30,-181),(112.9,35.7)]:
                self.assertEqual(geo.force_into_water(*pair),pair)
            water.assert_not_called()

    def test_no_search_for_nonpositive_or_nonfinite_steps(self):
        for radius,step in [(1,0),(1,-1),(1,True),(1,None),(1,float('nan')),
                            (float('inf'),.1),(1,1e-320)]:
            with self.subTest(radius=radius, step=step):
                with patch.object(geo,'is_water_precise',side_effect=[False,True]) as water:
                    self.assertEqual(geo.force_into_water(10,30,radius,step),(10,30))
                    water.assert_not_called()

    def test_four_public_coastal_examples_remain_local(self):
        # Use the installed land mask with no terrain downloads.
        with patch.object(geo,'elevation_data',None):
            for lat,lng in [(1.35,103.82),(35.15,129.05),(37.46,126.70),(21.35,-157.94)]:
                with self.subTest(lat=lat, lng=lng):
                    a,b = geo.force_into_water(lat,lng)
                    self.assertLessEqual((a-lat)**2+(b-lng)**2,.20001**2)
                    self.assertTrue(geo.is_water_precise(a,b))
                    self.assertEqual(geo.force_into_water(a,b),(a,b))
