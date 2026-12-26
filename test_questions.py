import json
from contextlib import ExitStack
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import field
import questions


class QuestionTests(unittest.TestCase):
    def test_fresh_models(self):
        for lab, metrics in questions.METRICS.items():
            with self.subTest(lab=lab):
                spec = dict(lab=lab, metric=metrics[0], op='ge', target=0,
                            setting=questions.SETTINGS[lab][0])
                result = questions.run(spec, seed=1234)
                self.assertGreater(result['count'], 0)
                self.assertLessEqual(result['hits'], result['count'])
                json.dumps(result, allow_nan=False)

    def test_condition_and_replay(self):
        spec = dict(lab='water', metric='percent', op='ge', target=0, setting=35)
        result = questions.run(spec, seed=43)
        self.assertEqual(result, questions.run(spec, seed=43))
        self.assertEqual(result['hits'], 128)
        self.assertNotEqual(result['best'], questions.run(dict(spec, setting=10), seed=43)['best'])
        for invalid in (dict(setting=-1), dict(metric='flux'), dict(op='bad'), dict(target=float('nan'))):
            with self.assertRaises(ValueError):
                questions.run(dict(spec, **invalid))

    def test_endpoint_without_database(self):
        with field.ThreadingHTTPServer(('127.0.0.1', 0), field.Handler) as server:
            port = server.server_port
            base = f'http://127.0.0.1:{port}'
            with patch.object(field, 'port', port, create=True), ExitStack() as cleanup:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                cleanup.callback(server.shutdown)
                def post(setting, origin=base):
                    data = dict(lab='thermal', metric='flux', op='le', target=100, setting=setting)
                    req = Request(base+'/simulate', json.dumps(data).encode(),
                                  {'Content-Type':'application/json','Origin':origin})
                    with urlopen(req, timeout=5) as response:
                        return json.load(response)
                self.assertEqual(post(.04)['result']['hits'], 128)
                self.assertFalse(post(42)['ok'])
                with self.assertRaises(HTTPError) as error:
                    post(.04, 'https://example.org')
                self.assertEqual(error.exception.code, 403)


if __name__ == '__main__':
    unittest.main()
