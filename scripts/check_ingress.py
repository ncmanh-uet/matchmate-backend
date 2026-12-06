"""Verify local HTTPS, proxy identity boundaries, body limit and all rate-limit zones."""

import argparse
import json
import secrets
import ssl
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://127.0.0.1:8443")
    parser.add_argument("--ca", type=Path, default=Path("artifacts/ingress-tls/fullchain.pem"))
    args = parser.parse_args()
    client = build_opener(
        ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context(cafile=args.ca))
    )

    def request(path, data=None, headers=None, *, parse_json=True):
        req = Request(args.url + path, data=data, headers=headers or {})
        try:
            response = client.open(req, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            body = json.load(response) if parse_json else response.read()
            return response.status, body, response.headers

    assert request("/health")[0] == 200
    assert request("/metrics", parse_json=False)[0] == 404
    supplied_request_id = "client-supplied-request-id"
    status, body, headers = request(
        "/sessions?host_me=true",
        headers={
            "X-User-ID": "1",
            "X-Account-ID": "1",
            "X-Forwarded-For": "203.0.113.1",
            "X-Request-ID": supplied_request_id,
        },
    )
    assert status == 401 and body["error"]["code"] == "UNAUTHORIZED"
    request_id = body["error"]["request_id"]
    assert request_id and request_id != supplied_request_id
    assert headers.get_all("X-Request-ID") == [request_id]
    status, body, headers = request("/auth/login", data=b"x" * 65_537)
    assert status == 413 and body["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert headers["X-Request-ID"] == body["error"]["request_id"]

    json_headers = {"Content-Type": "application/json"}
    account = {
        "email": f"ingress-{secrets.token_hex(5)}@example.com",
        "password": secrets.token_urlsafe(16),
    }
    registration = account | {
        "display_name": "Ingress smoke",
        "skill_level": "TB",
        "gender": "MALE",
    }
    status, _, _ = request("/auth/register", json.dumps(registration).encode(), json_headers)
    assert status == 201, status
    status, body, _ = request("/auth/login", json.dumps(account).encode(), json_headers)
    assert status == 200, status
    auth_headers = json_headers | {"Authorization": f"Bearer {body['access_token']}"}

    def check_burst(path, attempts, forwarded_status, *, data=None, headers=None):
        statuses = Counter()
        with ThreadPoolExecutor(max_workers=12) as pool:
            responses = pool.map(lambda _: request(path, data, headers), range(attempts))
            for status, body, response_headers in responses:
                statuses[status] += 1
                if status == 429:
                    assert body["error"]["code"] == "RATE_LIMITED"
                    assert response_headers.get("Retry-After") == "6"
                    assert response_headers.get_all("X-Request-ID") == [body["error"]["request_id"]]
                else:
                    assert status == forwarded_status, (path, status)
        assert statuses[429] > 0, (path, statuses)
        return dict(statuses)

    # The invalid body reaches API validation with a valid JWT and never creates a request.
    writes = check_burst("/matching/requests", 60, 422, data=b"{}", headers=auth_headers)
    reads = check_burst("/venues", 100, 200)
    login = check_burst("/auth/login", 15, 422, data=b"{}", headers=json_headers)
    assert writes.get(422, 0) > 0, writes
    assert reads.get(200, 0) > 0, reads
    print(
        json.dumps(
            {
                "https": "passed",
                "spoofed_identity": "rejected",
                "correlation_request_id": request_id,
                "body_limit": 413,
                "login_burst": login,
                "authenticated_write_burst": writes,
                "public_search_burst": reads,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
