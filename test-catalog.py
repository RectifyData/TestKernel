#!/usr/bin/env python3
import importlib.util
import json
from pathlib import Path
import unittest

root = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('prepare', root/'prepare-device.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

class CatalogTests(unittest.TestCase):
    def test_scope_and_count(self):
        c = json.loads((root/'devices.json').read_text())
        self.assertEqual(c['scope'], 'translator-only')
        self.assertEqual(len(c['devices']), 50)
        self.assertEqual(len({x['codename'] for x in c['devices']}), 50)
        self.assertTrue(all('ksu_track' not in x for x in c['devices']))
    def test_known_device(self):
        for branch in ('a20s', 'device/a20s', 'dump/a20s'):
            profile, repo = p.translator_profile(branch, {}, '4.9', 'owner/default')
            self.assertEqual(profile['codename'], 'a20s')
            self.assertEqual(repo, 'RectifyData/test')
    def test_unknown_device(self):
        profile, repo = p.translator_profile('device/unknown', {'device':'unknown','source_repo':'owner/kernel'}, '5.15', 'owner/default')
        self.assertIsNone(profile)
        self.assertEqual(repo, 'owner/kernel')
    def test_mismatch(self):
        with self.assertRaises(SystemExit):
            p.translator_profile('a20s', {}, '5.15', 'owner/default')
        _, repo = p.translator_profile('a20s', {'source_repo':'owner/custom'}, '5.15', 'owner/default')
        self.assertEqual(repo, 'owner/custom')
    def test_independent_ksu(self):
        for version, track in [((4,9),'legacy'),((5,4),'legacy'),((5,10),'stable'),((6,6),'stable')]:
            self.assertEqual(p.kernelsu_track(*version), track)

if __name__ == '__main__': unittest.main()
