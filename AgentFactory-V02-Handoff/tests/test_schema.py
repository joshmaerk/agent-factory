import json,unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class SchemaTest(unittest.TestCase):
    def test_schema(self):
        c=json.loads((R/'config/dataverse-schema.json').read_text()); names={x['name'] for x in c['tables']}; self.assertEqual(len(names),8)
        self.assertRegex(c['solution']['prefix'], r'^[a-z][a-z0-9]{1,7}$')
        for t in c['tables']:
            self.assertTrue(set(t['lookups'].values())<=names)
            self.assertFalse(set(t['columns'])&set(t['lookups']))
            self.assertTrue(all(not k.lower().endswith('id') for k in t['columns']))
    def test_policy(self):
        p=json.loads((R/'config/runtime-policy.json').read_text()); self.assertFalse(p['platform_limit_verified']); self.assertFalse(p['production_deploy']); self.assertTrue(all(x['budget']<=8 for x in p['phases']))
