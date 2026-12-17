"""Optional signed GET for a deployed lab in a commercial AWS Region."""
import argparse
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("api_id", help="ApiId stack output")
    parser.add_argument("region", help="AWS Region used by the stack, such as us-east-1")
    parser.add_argument("scenario", choices=("open", "full", "error", "missing"))
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9]{10}", args.api_id):
        parser.error("Use a REST API ID, without a URL")
    if not re.fullmatch(r"[a-z]{2}-[a-z0-9-]+-[0-9]+", args.region):
        parser.error("Use a commercial AWS Region name")

    import boto3
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest
    from botocore.httpsession import URLLib3Session

    credentials = boto3.Session().get_credentials()
    if credentials is None:
        parser.error("Configure a local AWS profile with access to this API")
    host = f"{args.api_id}.execute-api.{args.region}.amazonaws.com"
    request = AWSRequest(method="GET", url=f"https://{host}/lab/seats?scenario={args.scenario}")
    SigV4Auth(credentials.get_frozen_credentials(), "execute-api", args.region).add_auth(request)
    session = URLLib3Session(timeout=25)
    try:
        response = session.send(request.prepare())
        print("HTTP", response.status_code, response.content.decode())
        print("X-Lookup-Id", response.headers.get("X-Lookup-Id", "(absent)"))
    finally:
        session.close()


if __name__ == "__main__":
    main()
