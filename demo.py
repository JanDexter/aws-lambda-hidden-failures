"""Offline reproduction using the actual worker and a simulated Lambda Invoke envelope."""
import io
import json
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
import api
import worker


class LocalLambda:
    def invoke(self, *, FunctionName, InvocationType, Payload):
        assert FunctionName == "local-worker"
        assert InvocationType == "RequestResponse"
        result = {"StatusCode": 200}
        try:
            body = worker.handler(json.loads(Payload), None)
        except RuntimeError as exc:
            result["FunctionError"] = "Unhandled"
            body = {"errorMessage": str(exc), "errorType": type(exc).__name__}
        self.raw = json.dumps(body).encode()
        result["Payload"] = io.BytesIO(self.raw)
        return result


def run(scenario):
    client = LocalLambda()
    logs = io.StringIO()
    with patch.dict(os.environ, WORKER_NAME="local-worker"), \
            patch.object(api, "lambda_client", return_value=client), redirect_stdout(logs):
        event = {"queryStringParameters": {"scenario": scenario}}
        response = api.handler(event, SimpleNamespace(aws_request_id="demo-" + scenario))
    return client, response, [json.loads(line) for line in logs.getvalue().splitlines()]


if __name__ == "__main__":
    for mode in ["open", "full", "error", "missing"]:
        client, response, logs = run(mode)
        wrong = json.loads(client.raw).get("seats", 0)
        print(f"{mode:7} | old: 200 seats={wrong:<2} | fixed: {response['statusCode']} {response['body']}")
        if mode == "error":
            for record in logs:
                print("  ", json.dumps(record))
