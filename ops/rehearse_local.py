"""Run synthetic tests from the internal LAN client container."""

import argparse
import hashlib
import io
import json
import math
import re
import secrets
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.cookiejar import CookieJar
from time import perf_counter, sleep
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

from PIL import Image, ImageDraw, ImageFont

ORIGIN = "http://frontend"
API = "/api/v1/"


class Session:
    def __init__(self, username, password):
        self.http = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
        self.token = ""
        self.token = self.call("auth/session/")["csrfToken"]
        self.token = self.call("auth/login/", {"username": username, "password": password})["csrfToken"]

    def request(self, route, body=None, *, content=None, content_type="application/json"):
        headers = {"X-CSRFToken": self.token, "Origin": ORIGIN, "Content-Type": content_type}
        if content is None and body is not None:
            content = json.dumps(body).encode()
        request = Request(ORIGIN + API + route, data=content, headers=headers)
        start = perf_counter()
        with self.http.open(request, timeout=20) as response:
            data = response.read()
            timing = response.headers.get("Server-Timing", "")
        return data, timing, (perf_counter() - start) * 1000

    def call(self, route, body=None, **kwargs):
        return json.loads(self.request(route, body, **kwargs)[0])


def assert_isolated():
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=2):
            raise AssertionError("LAN client can access the internet.")
    except OSError:
        pass
    opener = build_opener(ProxyHandler({}))
    with opener.open(ORIGIN, timeout=10) as response:
        index = response.read().decode()
    paths = re.findall(r'(?:src|href)="(\./[^"]+)"', index)
    assert paths and all(path.startswith("./") for path in paths)
    for path in paths:
        with opener.open(ORIGIN + "/" + path[2:], timeout=10) as response:
            assert response.read()


def upload(session, patient_path):
    image = Image.new("L", (1300, 450), 255)
    ImageDraw.Draw(image).text((30, 85), "CAREOS LAN OCR TEST", fill=0, font=ImageFont.load_default(size=64))
    stream = io.BytesIO()
    image.save(stream, "PNG")
    binary = stream.getvalue()
    boundary = secrets.token_hex(20)
    prefix = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="title"\r\n\r\nSynthetic LAN image\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="test.png"\r\n'
        'Content-Type: image/png\r\n\r\n'
    ).encode()
    attachment = session.call(patient_path, content=prefix + binary + f"\r\n--{boundary}--\r\n".encode(),
                              content_type=f"multipart/form-data; boundary={boundary}")
    path = f"{patient_path}{attachment['id']}/"
    for _ in range(160):
        draft = session.call(path)
        if draft["status"] == "ready":
            assert "CAREOS LAN OCR TEST" in draft["text"]
            assert session.request(path + "original/")[0] == binary
            return path, draft, hashlib.sha256(binary).hexdigest()
        assert draft["status"] != "failed"
        sleep(0.25)
    raise AssertionError("OCR did not complete.")


def workflow(admin, root):
    suffix = secrets.token_hex(4)
    department = admin.call(root + "departments/", {"name": "Synthetic LAN"})
    staff = {}
    users = {}
    for role in ("doctor", "clinician_reviewer", "billing"):
        username = f"lan-{role}-{suffix}"
        password = "Synthetic-LAN-" + secrets.token_urlsafe(18)
        users[role] = admin.call(root + "staff/", {"username": username, "password": password, "role": role})
        staff[role] = Session(username, password)
    patient = admin.call(root + "patients/", {"name": f"Synthetic LAN {suffix}", "birth_date": "1990-01-01"})
    search = admin.call(root + "patient-search/", {"query": f"P-{patient['id']}"})
    assert search[0]["id"] == patient["id"]
    booking = admin.call(root + "appointments/", {"patient": patient["id"], "department": department["id"],
                         "doctor": users["doctor"]["id"], "scheduled_at": datetime.now(timezone.utc).isoformat()})
    path = root + f"appointments/{booking['id']}/"
    admin.call(path + "change/", {"action": "check-in"})
    assert any(row["id"] == booking["id"] for row in admin.call(root + "dashboard/")["queue"])
    staff["doctor"].call(path + "change/", {"action": "start"})
    draft = staff["doctor"].call(path + "note/", {"text": "Synthetic LAN draft", "version": 0})
    assert staff["clinician_reviewer"].call(path + "sign/", {"version": draft["version"]})["signed_at"]
    bill = staff["billing"].call(path + "bill/", {"items": [{"description": "Synthetic visit", "amount": "125.50"}]})
    patient_path = root + f"documents/patients/{patient['id']}/"
    attachment, ocr, sha = upload(staff["doctor"], patient_path)
    corrected = staff["doctor"].call(attachment, {"text": "Synthetic corrected OCR", "version": ocr["version"]})
    assert corrected["version"] == 2
    actions = {event["action"] for event in admin.call(root + "audit/")}
    assert {"receipt.issued", "document.draft_saved"} <= actions
    print(json.dumps({"patient_id": patient["id"], "visit_id": booking["id"], "total": bill["total"],
                      "receipt": bill["receipt"], "attachment": attachment, "original_sha256": sha}))


def percentile(values, percentile_value):
    return round(sorted(values)[math.ceil(len(values) * percentile_value) - 1], 3)


def timed_requests(admin, path, samples, concurrency, payload=None):
    def fetch(_):
        _, header, elapsed = admin.request(path, payload)
        app = float(re.search(r"app;dur=([\d.]+)", header)[1])
        sql = float(re.search(r"sql;dur=([\d.]+)", header)[1])
        queries = int(re.search(r'queries;desc="(\d+)"', header)[1])
        return elapsed, app, sql, queries

    for i in range(5):
        fetch(i)
    with ThreadPoolExecutor(max_workers=concurrency) as workers:
        rows = list(workers.map(fetch, range(samples)))
    return {name: {"p50": percentile(col, .5), "p95": percentile(col, .95)}
            for name, col in zip(("http_ms", "app_ms", "sql_ms", "queries"), zip(*rows))}


def verify_restore(admin, root, proof):
    path = root + f"appointments/{proof['visit_id']}/bill/"
    bill = admin.call(path)["bill"]
    assert bill["total"] == proof["total"] and bill["receipt"] == proof["receipt"]
    original = admin.request(proof["attachment"] + "original/")[0]
    assert hashlib.sha256(original).hexdigest() == proof["original_sha256"]
    assert admin.call(proof["attachment"])["text"] == "Synthetic corrected OCR"
    print("Restored receipt, corrected draft and original hash verified through the gateway.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["workflow", "measure", "ocr", "restore"])
    parser.add_argument("--samples", type=int, default=50)
    parser.add_argument("--concurrency", type=int, default=4)
    args = parser.parse_args()
    assert_isolated()
    admin = Session("synthetic-demo", sys.stdin.readline().strip())
    [facility] = admin.call("facilities/")
    root = f"organizations/{facility['organizationId']}/facilities/{facility['id']}/"
    if args.mode == "workflow":
        workflow(admin, root)
    elif args.mode == "restore":
        verify_restore(admin, root, json.load(sys.stdin))
    elif args.mode == "ocr":
        proof = json.load(sys.stdin)
        path = root + f"documents/patients/{proof['patient_id']}/"
        with ThreadPoolExecutor(max_workers=args.concurrency) as workers:
            for _ in workers.map(lambda _: upload(admin, path), range(args.samples)):
                pass
        print(f"{args.samples} OCR jobs completed at client concurrency {args.concurrency}.")
    else:
        result = {
            "dashboard": timed_requests(admin, root + "dashboard/", args.samples, args.concurrency),
            "patient_search": timed_requests(admin, root + "patient-search/", args.samples, args.concurrency,
                                             {"query": "Synthetic LAN"}),
        }
        print(json.dumps(result))


if __name__ == "__main__":
    main()
