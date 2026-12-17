# AWS Lambda hidden failures

A campus registration page shows "Sold out" when a course has zero seats. What should it show when the lookup fails? This Python example runs the same two Lambda handlers locally and on AWS. All seat counts are fictional.

## Try it locally

Download and extract the source ZIP or clone this repository. Open a terminal in the folder containing `demo.py`. With Python 3.12 installed, the demo and tests need only the standard library. They work offline without AWS credentials.

**Windows (PowerShell)**

```powershell
py -3.12 demo.py
py -3.12 -m unittest -v
```

**macOS and Linux**

```bash
python3.12 demo.py
python3.12 -m unittest -v
```

The first command runs both handlers with a simulated Lambda client. The second runs eight tests, including invalid payloads and log correlation.

### Expected demo output

```text
open    | old: 200 seats=12 | fixed: 200 {"seats": 12}
full    | old: 200 seats=0  | fixed: 200 {"seats": 0}
error   | old: 200 seats=0  | fixed: 502 {"error": "Seat count unavailable"}
   {"lookup_id": "demo-error", "step": "api", "outcome": "started"}
   {"lookup_id": "demo-error", "step": "worker", "outcome": "lookup_failed"}
   {"lookup_id": "demo-error", "step": "api", "outcome": "function_error", "http_status": 502}
missing | old: 200 seats=0  | fixed: 502 {"error": "Seat count unavailable"}
```

Only `full` means the course is sold out. In `error`, the worker raises an exception. In `missing`, it returns an empty object. The demo prints the logs for `error` and sends nothing to AWS.

## Where the 200 comes from

```mermaid
sequenceDiagram
    participant C as Client
    participant G as API Gateway
    participant A as API Lambda
    participant L as Lambda Invoke
    participant W as Worker Lambda
    C->>G: Signed GET /lab/seats?scenario=error
    G->>A: Proxy event
    A->>L: RequestResponse with lookup_id
    L->>W: Run handler
    W-->>L: RuntimeError
    L-->>A: StatusCode 200 and FunctionError
    A-->>G: statusCode 502 and JSON body
    G-->>C: HTTP 502 and X-Lookup-Id
```

Two status codes matter here.

- **Lambda Invoke** waits for the worker when called with `InvocationType="RequestResponse"`. Boto3 can return `StatusCode=200` because Lambda processed the invocation, even when the worker raised an exception. In that case, `FunctionError` is present and `Payload` contains error details.
- **API Gateway** uses the API handler's proxy response. The handler sets `statusCode` and serializes the response `body` as a string. This example chooses 502 when it cannot get a valid count.

### Incorrect fallback

```python
data = json.loads(result["Payload"].read())
seats = data.get("seats", 0)
return 200, {"seats": seats}
```

An error object usually has no `seats` field. The default turns that failure into a believable zero.

### Corrected response

[The response helper](src/seat_response.py) reads the stream once, checks for a function error, then validates the count. The exact type check excludes booleans, which Python otherwise treats as integers.

```python
def seat_response(result):
    raw = result["Payload"].read()
    unavailable = 502, {"error": "Seat count unavailable"}
    if "FunctionError" in result:
        return unavailable

    try:
        data = json.loads(raw)
    except ValueError:
        return unavailable

    seats = data.get("seats") if isinstance(data, dict) else None
    if type(seats) is not int or seats < 0:
        return unavailable
    return 200, {"seats": seats}
```

If the Invoke request itself fails, for example because access is denied, the SDK can raise an exception. The API handler logs its type and re-raises it. API Gateway handles the integration failure and the custom header may be absent.

## Project structure

| File | Purpose |
| --- | --- |
| [demo.py](demo.py) | Simulate Invoke and compare the two responses |
| [src/api.py](src/api.py) | Call the worker and build the proxy response |
| [src/worker.py](src/worker.py) | Simulate four lookup scenarios |
| [src/seat_response.py](src/seat_response.py) | Validate the worker response |
| [test_seats.py](test_seats.py) | Run offline unit tests |
| [template.yaml](template.yaml) | Define AWS resources with AWS SAM |
| [probe.py](probe.py) | Send a signed request to a deployed API |
| [ci.yml](.github/workflows/ci.yml) | Run the demo, tests and template linting |

## Optional AWS lab

**AWS charges may apply** for API calls, Lambda execution, log ingestion and storage, Logs Insights data scanned, X-Ray traces and deployment artifacts in S3. Use a sandbox account, keep the query time range short and delete the stack when finished. The failure switch is for this exercise only.

Install the AWS SAM CLI and Python 3.12. Configure an AWS profile with permission to deploy the stack. These examples use a commercial AWS Region.

```bash
sam validate --lint --region us-east-1
sam build
sam deploy --guided --stack-name seat-check-lab --region us-east-1
```

Confirm the stack name and Region. Review the proposed changes and IAM roles before approving. The template defines an IAM-protected REST API, two functions and two log groups with three-day retention.

### Send signed requests

Use an identity with `execute-api:Invoke` permission for `GET /lab/seats`. In a Python virtual environment, install Boto3 for the probe. Replace `YOUR_API_ID` with the stack's `ApiId` output.

```bash
python -m pip install boto3
python probe.py YOUR_API_ID us-east-1 full
python probe.py YOUR_API_ID us-east-1 error
```

Expect HTTP 200 with zero seats for `full` and HTTP 502 for `error`. Save the second request's `X-Lookup-Id`.

### Follow a lookup in CloudWatch

In CloudWatch Logs Insights, select the log groups named by the `ApiLogGroup` and `WorkerLogGroup` stack outputs. Choose a recent time range and Logs Insights QL. Replace `demo-error` with the header value from the deployed request. Allow time for delivery.

```text
fields @timestamp, step, outcome, http_status
| filter lookup_id = "demo-error"
| sort @timestamp asc
```

The API passes its request ID to the worker as `lookup_id`. Both functions print JSON with that field, even though their own Lambda request IDs differ. Look for `started`, `lookup_failed` and `function_error` with 502. Check the worker's `AWS/Lambda` metric `Errors` using the Sum statistic. The API handler can successfully return a 502 without raising its own exception.

### Inspect AWS X-Ray traces

The template enables tracing on the API Gateway stage and active tracing on both functions. In CloudWatch, open X-Ray traces for the request time and inspect a sampled trace for timing and faults. Sampling means some requests have no trace. The X-Ray trace ID is separate from `lookup_id`. Use the logs to follow a specific lookup even when it was not sampled.

### Clean up

Confirm the stack name and Region before approving deletion. Follow the prompts for deployment artifacts and check for any remaining S3 objects.

```bash
sam delete --stack-name seat-check-lab --region us-east-1
```

## Official AWS documentation

- [Lambda Invoke API](https://docs.aws.amazon.com/lambda/latest/api/API_Invoke.html) and [Boto3 invoke response](https://docs.aws.amazon.com/boto3/latest/reference/services/lambda/client/invoke.html)
- [API Gateway Lambda proxy integration](https://docs.aws.amazon.com/apigateway/latest/developerguide/set-up-lambda-proxy-integrations.html)
- [CloudWatch log field discovery](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/CWL_AnalyzeLogData-discoverable-fields.html) and [Logs Insights QL](https://docs.aws.amazon.com/AmazonCloudWatch/latest/logs/CWL_QuerySyntax.html)
- [X-Ray with API Gateway](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-xray.html) and [Lambda tracing](https://docs.aws.amazon.com/lambda/latest/dg/services-xray.html)
- [AWS SAM template validation](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/validate-cfn-lint.html) and [deployment](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/using-sam-cli-deploy.html)

## Related AWS Builder Center article

[Your API Returned 200 OK. Did It Actually Work?](https://builder.aws.com/content/3Nbc6IjTGHIYSAHNQZvZDlXiawo/your-api-returned-200-ok-did-it-actually-work)
