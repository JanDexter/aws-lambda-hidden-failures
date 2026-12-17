"""Lambda proxy integration for an API Gateway REST API."""
import json
import os
from functools import cache

from seat_response import seat_response


@cache
def lambda_client():
    import boto3
    from botocore.config import Config
    return boto3.client("lambda", config=Config(
        connect_timeout=2, read_timeout=8, retries={"total_max_attempts": 1}))


def handler(event, context):
    lookup_id = context.aws_request_id
    scenario = (event.get("queryStringParameters") or {}).get("scenario", "open")

    def respond(status, body, outcome):
        print(json.dumps({"lookup_id": lookup_id, "step": "api",
                          "outcome": outcome, "http_status": status}))
        return {"statusCode": status, "headers": {
            "Content-Type": "application/json", "Cache-Control": "no-store",
            "X-Lookup-Id": lookup_id
        }, "body": json.dumps(body)}

    if scenario not in ("open", "full", "error", "missing"):
        return respond(400, {"error": "Unknown scenario"}, "bad_request")

    print(json.dumps({"lookup_id": lookup_id, "step": "api", "outcome": "started"}))
    try:
        result = lambda_client().invoke(
            FunctionName=os.environ["WORKER_NAME"],
            InvocationType="RequestResponse",
            Payload=json.dumps({"lookup_id": lookup_id, "scenario": scenario}).encode(),
        )
        status, body = seat_response(result)
    except Exception as exc:
        # No request payloads or raw exception messages in logs or the response.
        print(json.dumps({"lookup_id": lookup_id, "step": "api",
                          "outcome": "invoke_exception", "exception_type": type(exc).__name__}))
        raise
    outcome = ("function_error" if "FunctionError" in result
               else "invalid_payload" if status == 502 else "count_returned")
    return respond(status, body, outcome)
