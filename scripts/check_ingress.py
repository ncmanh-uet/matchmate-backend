"""Verify local HTTPS, proxy identity boundaries, body limit and all rate-limit zones."""

import argparse
import json
import secrets
import ssl
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener


def matching_log_event(compose, service, request_id, private_values):
    result = subprocess.run(
        [*compose, "logs", "--no-color", "--no-log-prefix", "--since", "5m", service],
        check=True,
        capture_output=True,
        encoding="utf-8",
        timeout=15,
    )
    assert all(
        value not in result.stdout and value not in result.stderr for value in private_values
    ), f"{service} logs contain private request data"
    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    matches = [event for event in events if event.get("request_id") == request_id]
    assert len(matches) == 1, (service, request_id, len(matches))
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://127.0.0.1:8443")
    parser.add_argument("--ca", type=Path, default=Path("artifacts/ingress-tls/fullchain.pem"))
    parser.add_argument(
        "--compose-file",
        action="append",
        default=[],
        help="Compose file for live log verification. Repeat for each overlay.",
    )
    args = parser.parse_args()
    if urlparse(args.url).scheme != "https":
        parser.error("--url must use HTTPS")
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
    supplied_request_id = f"client-id-{secrets.token_hex(8)}"
    private_token = f"private-token-{secrets.token_hex(8)}"
    private_query = f"private-query-{secrets.token_hex(8)}"
    private_values = (supplied_request_id, private_token, private_query)
    spoofed_headers = {
        "X-User-ID": "1",
        "X-Account-ID": "1",
        "X-Forwarded-For": "203.0.113.1",
        "X-Request-ID": supplied_request_id,
    }
    status, body, _ = request("/sessions?host_me=true", headers=spoofed_headers)
    assert status == 401 and body["error"]["code"] == "UNAUTHORIZED"
    status, body, headers = request(
        f"/sessions?host_me=true&private={private_query}",
        headers=spoofed_headers | {"Authorization": f"Bearer {private_token}"},
    )
    assert status == 401 and body["error"]["code"] == "UNAUTHORIZED"
    request_id = body["error"]["request_id"]
    assert request_id and request_id != supplied_request_id
    assert headers.get_all("X-Request-ID") == [request_id]
    assert all(value not in json.dumps(body) for value in private_values)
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
    token = body["access_token"]
    private_values += (account["email"], account["password"], token)
    auth_headers = json_headers | {"Authorization": f"Bearer {token}"}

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
    log_evidence = {}
    if args.compose_file:
        compose = ["docker", "compose"]
        for filename in args.compose_file:
            compose.extend(("-f", filename))
        ingress = matching_log_event(compose, "ingress", request_id, private_values)
        api = matching_log_event(compose, "api", request_id, private_values)
        assert (ingress["method"], ingress["status"]) == ("GET", 401)
        assert (api["method"], api["http_status"]) == ("GET", 401)
        assert api["route_template"] == "/sessions"
        assert api["error_code"] == "UNAUTHORIZED"
        log_evidence["log_correlation"] = {
            "ingress_status": ingress["status"],
            "api_status": api["http_status"],
            "route_template": api["route_template"],
            "error_code": api["error_code"],
            "private_values_redacted": True,
        }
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
                **log_evidence,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
