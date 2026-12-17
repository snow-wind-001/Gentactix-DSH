"""Reject partial, repeated or invalid records from the campus QA route."""
import unittest

from tools.qa.campus_shuttle import samples


class ShuttleEvidence(unittest.TestCase):
    def setUp(self):
        self.steps = [f'CAMPUS|{t}|0|{t/10000}' for t in range(5,31,5)]
        self.end = ['GTXCLOCK|30','GTXPOS|bus|0|0|0|300000','Simulation complete']

    def test_only_complete_run_has_one_terminal_receipt(self):
        data = '\n'.join(self.steps+self.end)
        self.assertEqual(len(samples(data,True)),6)
        for item in self.end:
            with self.subTest(item=item), self.assertRaises(RuntimeError):
                samples(data+'\n'+item,True)

    def test_incomplete_or_repeated_samples_are_rejected(self):
        for steps in [self.steps[:-1], self.steps[1:], self.steps[::-1], self.steps*2]:
            with self.subTest(steps=steps), self.assertRaises(RuntimeError):
                samples('\n'.join(steps+self.end),True)

    def test_interrupted_case_cannot_have_terminal_records(self):
        self.assertEqual(len(samples('\n'.join(self.steps[:2]),False)),2)
        for item in self.end:
            with self.subTest(item=item), self.assertRaises(RuntimeError):
                samples('\n'.join(self.steps[:2]+[item]),False)

    def test_bad_values_are_never_credited(self):
        for invalid in ['nan','inf','-inf','0.003']:
            with self.subTest(invalid=invalid), self.assertRaises(RuntimeError):
                samples('\n'.join([f'CAMPUS|5|0|{invalid}']+self.steps[1:]+self.end),True)
