# ipfs-pin-toolkit

A small CLI for pinning deliverables and metadata to IPFS via Pinata:
pin a file, pin a JSON object, pin a directory, and list what's
pinned — scriptable, instead of clicking through a web dashboard.

Built for the recurring chore underneath bounty deliverables, NFT
metadata, and published artifacts: get bytes onto IPFS, get a CID
back, move on. It's an honest, thin wrapper over one vendor's API —
convenience tooling, not protocol magic.

## Setup

You need a Pinata account and a JWT (Pinata dashboard → API Keys).
The JWT is read from the environment **only** — never from a file,
never printed, never logged:

```bash
export PINATA_JWT="..."     # see .env.example for the variable name
```

Stdlib-only Python 3.10+; no packages to install, no `curl`.

## Usage

```bash
python3 ipfs-pin.py pin-file report.pdf --name "Q1 report"
python3 ipfs-pin.py pin-json '{"name": "My NFT", "image": "ipfs://..."}' --name meta
python3 ipfs-pin.py pin-json --file metadata.json --name meta
python3 ipfs-pin.py pin-dir ./assets --name "asset bundle"
python3 ipfs-pin.py list --limit 10
python3 test_ipfs_pin.py    # offline self-tests (HTTP is faked)
```

A successful pin prints the gateway URL, the CID, and the pinned
size. Exit codes: `0` success, `1` API/usage failure, `2` when
`PINATA_JWT` isn't set (checked before any network call).

## What each command does

- **pin-file** — one file, via Pinata's `pinFileToIPFS`, with an
  optional display name in the pin metadata.
- **pin-json** — a JSON object (inline string or `--file`), via
  `pinJSONToIPFS`. The metadata workflow: pin your JSON, reference
  its CID from the token or manifest.
- **pin-dir** — every file under a directory as a single pin, with
  paths relative to the directory root preserved.
- **list** — what's currently pinned on the account, most recent
  first.

## Limits

- Pinata-only: pins live and die with that account and its plan.
  Unpinning there unpins everywhere this tool can see. A raw-IPFS-node
  backend is the obvious extension point if you outgrow a vendor.
- Directory pins are assembled in memory — fine for deliverables and
  metadata bundles, not for multi-GB datasets.
- Pinning is not permanence: a pin lasts while the pinning service
  keeps it. Keep your own copy of anything that matters.

## License

MIT — see `LICENSE`.

---
<!-- manteclaw-funnel -->
**More from Manteclaw:** free MCP server with 100 tools (no API key) — add `https://manteclaw-mcp-lite.fly.dev/mcp` to your MCP client. Paid per-call x402 APIs (signed receipts, five chains): https://manteclaw-x402.fly.dev/ · Offline dev-tool bundles: [Solana & Cross-Chain Toolkit](https://payhip.com/b/hsc8z) and more at https://payhip.com/Manteclaw
