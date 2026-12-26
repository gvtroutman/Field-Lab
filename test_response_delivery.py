from unittest import TestCase
from unittest.mock import Mock
from field import Handler


class ResponseDelivery(TestCase):
    def test_closed_client(self):
        for failure in (ConnectionAbortedError, BrokenPipeError, ConnectionResetError):
            for stage in ("headers", "body"):
                with self.subTest(stage=stage, failure=failure):
                    handler = Mock()
                    target = handler.end_headers if stage == "headers" else handler.wfile.write
                    target.side_effect = failure
                    Handler.send(handler, {"status": "computed"})
                    self.assertIs(handler.close_connection, True)
                    handler.send_response.assert_called_once_with(200)
                    target.assert_called_once()
                    if stage == "headers":
                        handler.wfile.write.assert_not_called()

    def test_other_errors_propagate(self):
        handler = Mock()
        handler.wfile.write.side_effect = OSError("unrelated")
        with self.assertRaisesRegex(OSError, "unrelated"):
            Handler.send(handler, {})
