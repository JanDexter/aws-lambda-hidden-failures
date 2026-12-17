import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch
from demo import api, run


class SeatTests(unittest.TestCase):
    def test_open(self):
        _, res, _ = run("open")
        self.assertEqual((res["statusCode"], json.loads(res["body"])), (200, {"seats": 12}))

    def test_real_zero(self):
        _, res, _ = run("full")
        self.assertEqual((res["statusCode"], json.loads(res["body"])), (200, {"seats": 0}))

    def test_raised_exception(self):
        client, res, _ = run("error")
        self.assertEqual(json.loads(client.raw).get("seats", 0), 0)
        self.assertEqual(res["statusCode"], 502)
        self.assertEqual(json.loads(res["body"]), {"error": "Seat count unavailable"})
        self.assertNotIn("RuntimeError", res["body"])

    def test_missing_count(self):
        _, res, events = run("missing")
        self.assertEqual(res["statusCode"], 502)
        self.assertEqual(events[-1]["outcome"], "invalid_payload")

    def test_function_error_wins(self):
        result = {"StatusCode": 200, "Payload": io.BytesIO(b'{"seats":42}'),
                  "FunctionError": "Unhandled"}
        self.assertEqual(api.seat_response(result)[0], 502)

    def test_invalid_payloads(self):
        for raw in (b'{"seats":true}', b'{"seats":-1}', b'{"seats":1.2}',
                    b'{"seats":"0"}', b'{"seats":null}', b'[]', b'null', b'bad', b'\xff'):
            with self.subTest(raw=raw):
                status, body = api.seat_response({"StatusCode": 200, "Payload": io.BytesIO(raw)})
                self.assertEqual(status, 502)
                self.assertNotIn("seats", body)

    def test_correlation(self):
        _, res, events = run("error")
        self.assertEqual({e["lookup_id"] for e in events}, {res["headers"]["X-Lookup-Id"]})
        self.assertEqual([e["step"] for e in events], ["api", "worker", "api"])
        self.assertEqual([e["outcome"] for e in events], ["started", "lookup_failed", "function_error"])

    def test_bad_request_never_invokes_worker(self):
        with patch.object(api, "lambda_client") as factory, redirect_stdout(io.StringIO()):
            res = api.handler({"queryStringParameters": {"scenario": "other"}},
                              SimpleNamespace(aws_request_id="test"))
            factory.assert_not_called()
            self.assertEqual(res["statusCode"], 400)


if __name__ == "__main__":
    unittest.main()
