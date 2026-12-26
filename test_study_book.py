from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import qwxrk
import study_book


class NotebookTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.books = study_book.Books(self.folder)
        self.registry = qwxrk.builtins()
        self.project = self.registry.plugins["paired@1"].template()

    def test_revision_replay_note_and_export(self):
        run = self.books.run("new", self.registry, self.project)
        key = run["book"]
        stored = study_book.Books(self.folder).read(key)[0]["project"]
        self.books.run(key,self.registry,stored)
        self.books.note(key,dict(kind="Conclusion",text="<script>alert(1)</script>"))
        self.books.run(key,self.registry,dict(self.project,revision=2,parent=run["sha256"]))
        entries = self.books.read(key)
        self.assertEqual([e["kind"] for e in entries],["computed","match","Conclusion","computed"])
        with ZipFile(BytesIO(study_book.package(entries))) as archive:
            page = archive.read("notebook.html").decode()
            self.assertIn("Median 2 mL",page)
            self.assertNotIn("<script>",page)
            self.assertIn("&lt;script&gt;",page)
            self.assertIn(b"Conclusion",archive.read("notebook.md"))
            for i in (1,2,4):
                p = qwxrk.decode(archive.read(f"projects/{i:04}.qwxrk"))
                self.assertEqual(self.registry.process(p,True)["status"],"match")

    def test_failed_run_and_difference(self):
        bad = dict(self.project,inputs={})
        failure = self.books.run("new",self.registry,bad)
        self.assertIn("error",failure)
        key = failure["book"]
        self.books.run(key,self.registry,dict(self.project,expected={"value":0}))
        entries = self.books.read(key)
        self.assertEqual(entries[0]["kind"],"failed")
        self.assertEqual(entries[1]["observed"]["mean_change"],2)
        self.assertIn("Recorded result differed",study_book.render(entries)[0])

    def test_single_pair_and_separate_books(self):
        self.project["inputs"]["pairs"] = [["one","1",1,2]]
        a,b = [self.books.run("new",self.registry,self.project)["book"] for _ in range(2)]
        self.books.note(a,dict(kind="Observation",text="private sample"))
        page = study_book.render(self.books.read(b))[0]
        self.assertIn("undefined for one pair", page)
        self.assertNotIn("private sample", page)
        with self.assertRaises(ValueError):
            self.books.note(b,dict(kind="Conclusion",text=" "))
        with self.assertRaises(ValueError):
            self.books.run("unknown",self.registry,self.project)

    def test_portable_data_check(self):
        from tools.check_pairs import verify
        from dataset_import import parse
        self.project["inputs"].update(parse(dict(format="csv", columns=["zone","id","pre","post"],
            text="id,zone,post,pre,other\n01,West,4,2,OMITTED")))
        key = self.books.run("new", self.registry, self.project)["book"]
        raw = study_book.package(self.books.read(key))
        self.assertIn("mean B minus A = 2", verify(BytesIO(raw))[0])
        changed = BytesIO()
        with ZipFile(BytesIO(raw)) as z, ZipFile(changed,"w") as copy:
            self.assertIn(b"West,01", z.read("data/0001.csv"))
            for name in z.namelist():
                self.assertNotIn(b"OMITTED", z.read(name))
                copy.writestr(name, b"[]" if name == "data/0001.json" else z.read(name))
        with self.assertRaisesRegex(ValueError, "Changed file"):
            verify(changed)

    def test_formula_and_failed_entries(self):
        from tools.check_pairs import verify
        self.project["inputs"]["pairs"][0][0] = "=formula"
        key = self.books.run("new", self.registry, self.project)["book"]
        self.books.run(key, self.registry, dict(self.project,inputs={}))
        raw = study_book.package(self.books.read(key))
        with ZipFile(BytesIO(raw)) as z:
            self.assertNotIn("data/0001.csv",z.namelist())
            self.assertIn("data/0001.json",z.namelist())
        self.assertIn("failed run",verify(BytesIO(raw))[1])
        self.books.run(key,self.registry,dict(self.project,expected={"value":0}))
        with self.assertRaisesRegex(ValueError,"mismatch"):
            verify(BytesIO(study_book.package(self.books.read(key))))
