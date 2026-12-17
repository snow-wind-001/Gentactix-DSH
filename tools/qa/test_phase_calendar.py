"""Compare calendar labels without creating a simulation, account or session."""
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import unittest

from gentactix.historical_operations import _validate_phase_date
from gentactix.history_replay import archival_day_bounds


# Independent endpoints for every explicit cross-year label in the public snapshot.
CROSS_YEAR = {
    '1934年11月16日至1935年9月16日': ('1934-11-16', '1935-09-16'),
    '1934年12月下旬至1935年1月中旬': ('1934-12-21', '1935-01-20'),
    '1939.11至1940.01': ('1939-11-01', '1940-01-31'),
    '1939年11月至1940年1月': ('1939-11-01', '1940-01-31'),
    '1940.08.20至1941.01.24': ('1940-08-20', '1941-01-24'),
    '1940年7月至1941年1月': ('1940-07-01', '1941-01-31'),
    '1941-12-24至1942-02-16': ('1941-12-24', '1942-02-16'),
    '1941.12.24至1942.01.16': ('1941-12-24', '1942-01-16'),
    '1943.10至1945.03': ('1943-10-01', '1945-03-31'),
    '1950年12月31日至1951年1月8日': ('1950-12-31', '1951-01-08'),
    '1953-07-27至1954-06-15': ('1953-07-27', '1954-06-15'),
}


class PhaseCalendarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]/'data/historical_initial'
        files = sorted(root.glob('*/*.json'))
        cls.labels = {}
        inputs = sha256()
        for path in files:
            data = path.read_bytes()
            inputs.update(sha256(data).digest())
            for phase in json.loads(data)['phases']:
                row = phase['date']
                cls.labels.setdefault(row['label'], set()).add(row['precision'])
        print('versions', len(files), 'labels', len(cls.labels), 'ordered content digest', inputs.hexdigest())

    def check_days(self, intervals):
        wrong = []
        total = 0
        cases = [(label, precision, lo, hi) for label, (lo, hi) in intervals.items()
                 for precision in sorted(self.labels[label])]
        for label, precision, lo, hi in cases:
            spec = {'label':label, 'precision':precision}
            first, last = datetime.fromisoformat(lo), datetime.fromisoformat(hi)
            for offset in range(-1, (last-first).days+2):
                day = first+timedelta(days=offset)
                total += 1
                try:
                    _validate_phase_date(spec, day.replace(hour=23, minute=59, second=59))
                    accepted = True
                except ValueError:
                    accepted = False
                if accepted != (first <= day <= last):
                    wrong.append((label, day.date().isoformat(), accepted))
        print('intervals', len(cases), 'checked', total, 'mismatches', len(wrong), wrong[:3])
        self.assertFalse(wrong, str(wrong[:3]))

    def test_cross_year_including_every_interior_day_and_adjacent_days(self):
        self.assertEqual(set(CROSS_YEAR), {label for label in self.labels
                                         if len(set(re.findall(r'\d{4}', label))) > 1})
        self.check_days(CROSS_YEAR)

    def test_abbreviated_end_day_and_mixed_precision(self):
        self.check_days({
            '1934年11月26日至27日': ('1934-11-26', '1934-11-27'),
            '1938年10月3日至12日': ('1938-10-03', '1938-10-12'),
            '1939.09.14至1939.10': ('1939-09-14', '1939-10-31'),
            '1944.06至1944.08.08': ('1944-06-01', '1944-08-08'),
            '1944': ('1944-01-01', '1944-12-31'),
        })

    def test_consistency_with_public_reader_for_precise_dates(self):
        intervals = {label:bounds for label in self.labels if (bounds := archival_day_bounds(label))}
        self.assertGreaterEqual(sum(len(self.labels[label]) for label in intervals), 155)
        self.check_days(intervals)

    def test_invalid_or_reversed_dates_are_rejected(self):
        for label in ['1939.11至1938.12', '1935-02-29至1935-03-14', '1935年2月28日至29日',
                      '1935.03.02至1935.02', '1935.13', '1935.00至1935.01']:
            with self.subTest(label=label), self.assertRaises(ValueError):
                _validate_phase_date({'label':label,'precision':'range'}, datetime(1935,2,28))

    def test_frozen_compatibility_preserves_legacy_limits(self):
        _validate_phase_date({'label':'1939.11至1940.01','precision':'range'}, datetime(1940,2,1), frozen=True)
        with self.assertRaises(ValueError):
            _validate_phase_date({'label':'1941-12-24至1942-02-16','precision':'range'},
                                 datetime(1943,1,1), frozen=True)
        with self.assertRaises(ValueError):
            _validate_phase_date({'label':'1944-02-29','precision':'day'}, datetime(1944,3,1), frozen=True)
        with self.assertRaises(ValueError):
            _validate_phase_date({'label':'1940年7月至1941年1月','precision':'range'},
                                 datetime(1941,2,1), frozen=True)

    def test_approximate_dates_retain_their_original_scope(self):
        for label, day in [('1938-09-28前后', '1938-09-29'), ('1938年初', '1938-01-04'),
                           ('1934年12月下旬至1935年1月中旬', '1935-01-11')]:
            spec = {'label':label, 'precision':'range'}
            _validate_phase_date(spec, datetime.fromisoformat(day))
            self.assertIsNone(archival_day_bounds(label))
            self.assertEqual(spec['label'], label)
