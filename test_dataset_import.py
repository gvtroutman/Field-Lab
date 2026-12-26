import unittest

from dataset_import import parse
import qwxrk


class ImportTests(unittest.TestCase):
    def test_tsv_and_json_mapping_agree(self):
        mapping = ["place", "trial", "before", "after"]
        for fmt, text in [
            ("tsv", "\ufeffafter\ttrial\tplace\tbefore\textra\r\n3.5\t01\tHill\t-2e1\tomit"),
            ("json", '[{"after":3.5,"trial":"01","place":"Hill","before":-20,"extra":"omit"}]'),
        ]:
            source = dict(format=fmt, text=text)
            self.assertEqual(parse(dict(source, headers_only=True))["headers"],
                             ["after", "trial", "place", "before", "extra"])
            self.assertEqual(parse(dict(source, columns=mapping)), {"pairs": [["Hill", "01", -20, 3.5]]})
            with self.assertRaises(ValueError):
                parse(source)

    def test_invalid_mapped_json(self):
        first = '{"s":"Lake","id":"01","x":1,"y":2}'
        for row in ['{"s":"Lake","id":"02","x":1}', '["Lake","02",1,3]',
                    '{"s":"Lake","id":"02","x":1,"X":3,"y":2}']:
            with self.assertRaisesRegex(ValueError, "Record 2"):
                parse(dict(format="json", text=f"[{first},{row}]", columns=["s", "id", "x", "y"]))

    def test_all_or_nothing_diagnostics(self):
        source = "site\tpair\tA\tB\nx\t01\t1\t2\nx\t02\t\t3\nx\t01\t1\t3\nx\t04\t1\tNaN"
        with self.assertRaises(ValueError) as caught:
            parse(dict(format="tsv", text=source))
        for detail in ("Fix 3", "Record 2: Check measurement A", "Records 1 and 3", "Record 4: Check measurement B"):
            self.assertIn(detail, str(caught.exception))

    def test_tsv_limits(self):
        data = "site\tpair\tA\tB\n" + "".join(f"Hill\t{i}\t1\t2\n" for i in range(5000))
        self.assertEqual(len(parse(dict(format="tsv", text=data))["pairs"]), 5000)
        with self.assertRaisesRegex(ValueError, "5,000"):
            parse(dict(format="tsv", text=data+"Lake\t1\t2\t3"))
        with self.assertRaisesRegex(ValueError, "100 sites"):
            parse(dict(format="tsv", text="site\tpair\tA\tB\n"+"".join(f"{i}\t1\t1\t2\n" for i in range(101))))

    def test_csv_to_replay(self):
        data = parse(dict(format="csv", text='\ufeffB,site,pair,A\r\n48,"Hill, west",01,42\r\n43,Lake,2,45'))
        self.assertEqual(data["pairs"][0], ["Hill, west", "01", 42, 48])
        registry = qwxrk.builtins()
        project = registry.plugins["paired@1"].template()
        project["inputs"].update(data)
        project["expected"] = registry.process(project, True)["result"]
        self.assertEqual(project["expected"]["mean_change"], 2)
        self.assertEqual(registry.process(qwxrk.decode(qwxrk.encode(project)), True)["status"], "match")

    def test_json_forms(self):
        data = parse(dict(format="json", text='[{"site":"West","pair":1,"A":2,"B":3},["East","1",4,5]]'))
        self.assertEqual(data["pairs"], [["West","1",2,3],["East","1",4,5]])

    def test_invalid_csv(self):
        for row in ("", "x,1,,3", "x,1,NaN,4", "x,1,3,4\nx,1,6,7", 'x,1,2,"3', "x,1,2", "x,1,2,1e309"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                parse(dict(format="csv", text="site,pair,A,B\n"+row))

    def test_invalid_json(self):
        for text in ('{}','[["x",1,true,4]]','[["x",1,2,null]]',
                     '[{"site":"x","pair":1,"A":3,"A":4,"B":5}]'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(dict(format="json", text=text))

    def test_map_custom_headers(self):
        payload = dict(format="csv", text='after,"site, code",private,trial,before\n48,Hill,omit,01,42')
        headers = parse(dict(payload, headers_only=True))["headers"]
        self.assertEqual(headers, ["after", "site, code", "private", "trial", "before"])
        payload["columns"] = ["site, code", "trial", "before", "after"]
        self.assertEqual(parse(payload), dict(pairs=[["Hill", "01", 42, 48]]))
        for bad in (["site, code", "trial", "before", "before"], headers, ["bad"]*4):
            with self.assertRaises(ValueError):
                parse(dict(payload, columns=bad))

    def test_ambiguous_and_repeated(self):
        for header in ("site,Site,A,B", "site,,A,B"):
            with self.assertRaises(ValueError):
                parse(dict(format="csv", text=header, headers_only=True))
        with self.assertRaisesRegex(ValueError, "Records 1 and 3"):
            parse(dict(format="csv", text="site,pair,A,B\nx,1,2,3\nx,2,4,5\nx,1,3,4"))
