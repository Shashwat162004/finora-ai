import unittest
from pathlib import Path
import finora_studio as studio

class CampusTests(unittest.TestCase):
    def test_energy(self):
        source = Path(__file__).resolve().parents[1] / 'examples' / 'Campus-Energy.json'
        h, rows = studio.parse(source.read_bytes(), 'json')
        opts = studio.Options(metric=h.index('energy_kwh'), group=h.index('building'),
                              when=h.index('reading_date'), dedup=True, negative=True, period=7)
        report, kept, excluded = studio.analyze(h, rows, opts)
        self.assertEqual((len(rows),len(kept),len(excluded)),(367,364,3))
        self.assertEqual(report['summary']['total'],113710)
        self.assertEqual(report['groups'][0],('Hostels',39455))
        self.assertEqual(report['peak'],'2026-07-27')
        self.assertEqual(report['drivers'][0],['Labs',925,355.75,569.25])
        self.assertEqual(sum(r[3] for r in report['drivers']),629)
        self.assertEqual(report['comparisonGroups'][0],['Library',1959,2048,89])
        self.assertEqual([r[2] for r in report['periods']],[8951,9071])
