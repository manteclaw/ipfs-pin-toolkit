#!/usr/bin/env python3
"""Offline self-tests for ipfs-pin.py.

All HTTP is faked with an injectable opener that captures the request;
the JWT used here is a synthetic placeholder, never a real key.
"""
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("pin", HERE / "ipfs-pin.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

FAILURES = []
FAKE_JWT = "test-jwt-placeholder"


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILURES.append(name)


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def capturing_opener(response_obj, captured):
    def opener(req, timeout=None):
        captured["url"] = req.full_url
        captured["method"] = req.get_method()
        captured["auth"] = req.get_header("Authorization")
        captured["ctype"] = req.get_header("Content-type")
        captured["data"] = req.data
        return FakeResp(json.dumps(response_obj).encode())
    return opener


PIN_OK = {"IpfsHash": "QmFakeHashForTestsOnly", "PinSize": 123,
          "Timestamp": "2026-01-01T00:00:00.000Z"}

# --- JWT comes from the environment only -------------------------------
os.environ.pop("PINATA_JWT", None)
check("no env -> empty JWT", p.get_jwt() == "")
os.environ["PINATA_JWT"] = FAKE_JWT
check("env JWT picked up", p.get_jwt() == FAKE_JWT)

src = (HERE / "ipfs-pin.py").read_text()
check("source never opens a .env file",
      ".env" not in src.replace("environment", "").replace("environ", ""))

# --- pin_file builds a proper multipart request --------------------------
with tempfile.TemporaryDirectory() as td:
    f = Path(td) / "report.txt"
    f.write_bytes(b"hello ipfs")
    cap = {}
    result = p.pin_file(f, name="My Report", jwt=FAKE_JWT,
                        opener=capturing_opener(PIN_OK, cap))
    check("pin_file returns hash", result["IpfsHash"] == PIN_OK["IpfsHash"])
    check("pin_file hits pinFileToIPFS",
          cap["url"].endswith("/pinning/pinFileToIPFS"))
    check("auth header carries the JWT",
          cap["auth"] == f"Bearer {FAKE_JWT}")
    check("multipart is multipart", "multipart/form-data" in cap["ctype"])
    body = cap["data"]
    check("multipart contains file bytes", b"hello ipfs" in body)
    check("multipart contains filename", b"report.txt" in body)
    check("multipart contains metadata name", b"My Report" in body)

    try:
        p.pin_file(Path(td) / "missing.bin", jwt=FAKE_JWT,
                   opener=capturing_opener(PIN_OK, {}))
        check("pin_file rejects missing file", False)
    except p.PinError:
        check("pin_file rejects missing file", True)

# --- pin_json payload shape ----------------------------------------------
cap = {}
obj = {"name": "Test NFT", "image": "ipfs://example"}
result = p.pin_json(obj, name="meta", jwt=FAKE_JWT,
                    opener=capturing_opener(PIN_OK, cap))
payload = json.loads(cap["data"])
check("pin_json hits pinJSONToIPFS",
      cap["url"].endswith("/pinning/pinJSONToIPFS"))
check("pin_json wraps content",
      payload["pinataContent"] == obj
      and payload["pinataMetadata"]["name"] == "meta")
check("pin_json content-type is JSON",
      cap["ctype"] == "application/json")

# --- pin_directory ---------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    root = Path(td) / "bundle"
    (root / "sub").mkdir(parents=True)
    (root / "a.txt").write_bytes(b"aaa")
    (root / "sub" / "b.txt").write_bytes(b"bbb")
    cap = {}
    result = p.pin_directory(root, jwt=FAKE_JWT,
                             opener=capturing_opener(PIN_OK, cap))
    body = cap["data"]
    check("pin_dir includes both files", b"aaa" in body and b"bbb" in body)
    check("pin_dir uses relative paths", b"sub/b.txt" in body
          or b"sub\\b.txt" in body)

    empty = Path(td) / "empty"
    empty.mkdir()
    try:
        p.pin_directory(empty, jwt=FAKE_JWT,
                        opener=capturing_opener(PIN_OK, {}))
        check("pin_dir rejects empty directory", False)
    except p.PinError:
        check("pin_dir rejects empty directory", True)

# --- list_pins ---------------------------------------------------------------
cap = {}
listing = {"count": 1, "rows": [{"ipfs_pin_hash": "QmX", "size": 5,
                                  "metadata": {"name": "n"}}]}
result = p.list_pins(jwt=FAKE_JWT, limit=5,
                     opener=capturing_opener(listing, cap))
check("list hits pinList with params",
      "/data/pinList?" in cap["url"] and "pageLimit=5" in cap["url"]
      and "status=pinned" in cap["url"])
check("list returns rows", result["rows"][0]["ipfs_pin_hash"] == "QmX")

# --- unexpected response shape ------------------------------------------------
try:
    p.pin_json({}, jwt=FAKE_JWT,
               opener=capturing_opener({"error": "nope"}, {}))
    check("missing IpfsHash raises", False)
except p.PinError:
    check("missing IpfsHash raises", True)

# --- CLI refuses to run without a JWT (before any network) ----------------------
os.environ.pop("PINATA_JWT", None)
rc = p.main(["list"])
check("CLI without JWT exits 2", rc == 2)
os.environ["PINATA_JWT"] = FAKE_JWT

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILURES: {FAILURES}")
    sys.exit(1)
print("All tests passed.")
