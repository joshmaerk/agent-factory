import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
import factory

class FactoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.draft=self.root/'demo-report-agent'
        shutil.copytree(factory.ROOT/'examples/demo-report-agent',self.draft)
    def change(self, file, **updates):
        path=self.draft/file
        data=json.loads(path.read_text(encoding='utf-8')); data.update(updates)
        factory.write_json(path,data)
    def test_check(self): factory.check()
    def test_valid(self): self.assertEqual(factory.validate(self.draft)['status'],'draft')
    def test_approval_blocked(self):
        self.change('manifest.json',deployment_allowed=True)
        with self.assertRaises(ValueError): factory.validate(self.draft)
    def test_restricted_blocked(self):
        self.change('manifest.json',data_class='restricted')
        with self.assertRaises(ValueError): factory.validate(self.draft)
    def test_active_tool_blocked(self):
        factory.write_json(self.draft/'TOOLS.json',[dict(name='crm',system='CRM',purpose='x',status='active',operation='read',data_class='synthetic')])
        with self.assertRaises(ValueError): factory.validate(self.draft)
    def test_missing_skill_blocked(self):
        self.change('manifest.json',skills=[])
        with self.assertRaises(ValueError): factory.validate(self.draft)
    def test_extra_file_blocked(self):
        (self.draft/'secret.txt').write_text('fake fixture')
        with self.assertRaises(ValueError): factory.validate(self.draft)
    def test_tests_missing(self):
        factory.write_json(self.draft/'TESTS.json',[])
        with self.assertRaises(ValueError): factory.validate(self.draft)
    def test_package_reproducible(self):
        a=self.root/'a.zip'; b=self.root/'b.zip'
        factory.package(self.draft,a); factory.package(self.draft,b)
        self.assertEqual(a.read_bytes(),b.read_bytes())
        with zipfile.ZipFile(a) as z: self.assertIn('demo-report-agent/manifest.json',z.namelist())
    def test_skills_export(self):
        out=self.root/'skills'; factory.export_skills(out)
        self.assertEqual(len(list((out/'markdown').glob('*.md'))),6)
        for p in (out/'zip').glob('*.zip'):
            with zipfile.ZipFile(p) as z: self.assertEqual(z.namelist(),['SKILL.md'])
    def test_new_incomplete(self):
        p=factory.new(factory.ROOT/'templates/request.json',self.root/'generated')
        with self.assertRaises(ValueError): factory.validate(p)
    def test_traversal_blocked(self):
        req=factory.read_json(factory.ROOT/'templates/request.json'); req['agent_id']='../escape'
        p=self.root/'request.json'; factory.write_json(p,req)
        with self.assertRaises(ValueError): factory.new(p,self.root/'generated')
    def test_wrong_skill_name(self):
        p=self.draft/'skills/variance-summary/SKILL.md'
        p.write_text(p.read_text(encoding='utf-8').replace('name: variance-summary','name: different'),encoding='utf-8')
        with self.assertRaises(ValueError): factory.validate(self.draft)

if __name__=='__main__': unittest.main()
