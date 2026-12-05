#!/usr/bin/env python3
"""
IPFS Pin Toolkit
================
A small CLI for pinning deliverables and metadata to IPFS via Pinata:
pin a file, pin a JSON object, pin a directory, and list what's pinned.

The Pinata JWT is read from the PINATA_JWT environment variable ONLY.
It is never read from a file, never printed, and never logged.

Usage:
    export PINATA_JWT="..."          # from your Pinata dashboard
    python3 ipfs-pin.py pin-file report.pdf [--name "Q1 report"]
    python3 ipfs-pin.py pin-json '{"name": "My NFT", "image": "ipfs://..."}' [--name meta]
    python3 ipfs-pin.py pin-json --file metadata.json [--name meta]
    python3 ipfs-pin.py pin-dir ./assets [--name "asset bundle"]
    python3 ipfs-pin.py list [--limit 10]

Exit codes: 0 = pinned/listed, 1 = API or usage failure,
2 = PINATA_JWT not set.
"""

import argparse
import json
import mimetypes
import os
import sys
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

API_BASE = "https://api.pinata.cloud"
GATEWAY = "https://gateway.pinata.cloud/ipfs/"


def get_jwt():
    """The Pinata JWT, from the environment only. Empty string if unset."""
    return os.environ.get("PINATA_JWT", "").strip()


class PinError(Exception):
    pass


def _request(method, url, jwt, data=None, content_type=None, opener=None):
    """One HTTP call to the Pinata API. `opener` is injectable for
    tests; it takes a Request and returns a response object."""
    headers = {"Authorization": f"Bearer {jwt}"}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method=method)
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read())
        except Exception:
            detail = e.reason
        raise PinError(f"Pinata API {e.code}: {detail}")
    except Exception as e:
        raise PinError(f"request failed: {e}")


def _multipart_body(fields, files):
    """Build a multipart/form-data body.

    fields: list of (name, string-value)
    files:  list of (field-name, filename, bytes)
    Returns (body_bytes, content_type).
    """
    boundary = "----ipfspintoolkit" + uuid.uuid4().hex
    out = []
    for name, value in fields:
        out.append(f"--{boundary}\r\n".encode())
        out.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                   .encode())
        out.append(value.encode() + b"\r\n")
    for field, filename, blob in files:
        ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        out.append(f"--{boundary}\r\n".encode())
        out.append(f'Content-Disposition: form-data; name="{field}"; '
                   f'filename="{filename}"\r\n'.encode())
        out.append(f"Content-Type: {ctype}\r\n\r\n".encode())
        out.append(blob + b"\r\n")
    out.append(f"--{boundary}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


def _expect_hash(result):
    if not isinstance(result, dict) or "IpfsHash" not in result:
        raise PinError(f"unexpected Pinata response: {result}")
    return result


def pin_file(filepath, name=None, jwt=None, opener=None):
    """Pin a single file. Returns the Pinata response dict."""
    jwt = get_jwt() if jwt is None else jwt
    p = Path(filepath)
    if not p.is_file():
        raise PinError(f"not a file: {filepath}")
    metadata = json.dumps({"name": name or p.name})
    body, ctype = _multipart_body(
        [("pinataMetadata", metadata)],
        [("file", p.name, p.read_bytes())])
    result = _request("POST", f"{API_BASE}/pinning/pinFileToIPFS", jwt,
                      data=body, content_type=ctype, opener=opener)
    return _expect_hash(result)


def pin_json(obj, name="pinned-json", jwt=None, opener=None):
    """Pin a JSON object (NFT metadata, manifests, receipts)."""
    jwt = get_jwt() if jwt is None else jwt
    payload = json.dumps({"pinataContent": obj,
                          "pinataMetadata": {"name": name}}).encode()
    result = _request("POST", f"{API_BASE}/pinning/pinJSONToIPFS", jwt,
                      data=payload, content_type="application/json",
                      opener=opener)
    return _expect_hash(result)


def pin_directory(dirpath, name=None, jwt=None, opener=None):
    """Pin every file under a directory as one pin."""
    jwt = get_jwt() if jwt is None else jwt
    root = Path(dirpath)
    if not root.is_dir():
        raise PinError(f"not a directory: {dirpath}")
    files = []
    for fp in sorted(root.rglob("*")):
        if fp.is_file():
            files.append(("file", str(fp.relative_to(root)), fp.read_bytes()))
    if not files:
        raise PinError(f"no files under {dirpath}")
    metadata = json.dumps({"name": name or root.name})
    body, ctype = _multipart_body([("pinataMetadata", metadata)], files)
    result = _request("POST", f"{API_BASE}/pinning/pinFileToIPFS", jwt,
                      data=body, content_type=ctype, opener=opener)
    return _expect_hash(result)


def list_pins(jwt=None, limit=10, opener=None):
    """List currently pinned items (most recent first)."""
    jwt = get_jwt() if jwt is None else jwt
    qs = urllib.parse.urlencode({"status": "pinned", "pageLimit": limit})
    return _request("GET", f"{API_BASE}/data/pinList?{qs}", jwt,
                    opener=opener)


def _print_pin(result):
    print(f"Pinned: {GATEWAY}{result['IpfsHash']}")
    print(f"  Hash: {result['IpfsHash']}")
    print(f"  Size: {result.get('PinSize', 'unknown')} bytes")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pin files and JSON to "
                                             "IPFS via Pinata.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_file = sub.add_parser("pin-file", help="pin a single file")
    p_file.add_argument("path")
    p_file.add_argument("--name", default=None)

    p_json = sub.add_parser("pin-json", help="pin a JSON object")
    p_json.add_argument("json", nargs="?", default=None,
                        help="JSON string; omit when using --file")
    p_json.add_argument("--file", default=None,
                        help="read the JSON object from this file instead")
    p_json.add_argument("--name", default="pinned-json")

    p_dir = sub.add_parser("pin-dir", help="pin a whole directory")
    p_dir.add_argument("path")
    p_dir.add_argument("--name", default=None)

    p_list = sub.add_parser("list", help="list pinned items")
    p_list.add_argument("--limit", type=int, default=10)

    args = ap.parse_args(argv)

    if not get_jwt():
        print("PINATA_JWT is not set. Export it first:\n"
              "  export PINATA_JWT=\"...\"   # Pinata dashboard -> API Keys",
              file=sys.stderr)
        return 2

    try:
        if args.cmd == "pin-file":
            _print_pin(pin_file(args.path, args.name))
        elif args.cmd == "pin-json":
            if args.file:
                obj = json.loads(Path(args.file).read_text())
            elif args.json:
                obj = json.loads(args.json)
            else:
                print("pin-json needs a JSON string or --file",
                      file=sys.stderr)
                return 1
            _print_pin(pin_json(obj, args.name))
        elif args.cmd == "pin-dir":
            _print_pin(pin_directory(args.path, args.name))
        elif args.cmd == "list":
            result = list_pins(limit=args.limit)
            rows = result.get("rows", [])
            print(f"{result.get('count', len(rows))} pinned item(s):")
            for r in rows:
                meta = r.get("metadata") or {}
                print(f"  {r.get('ipfs_pin_hash')}  "
                      f"{meta.get('name', '')}  "
                      f"({r.get('size', '?')} bytes)")
    except (PinError, json.JSONDecodeError, OSError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
