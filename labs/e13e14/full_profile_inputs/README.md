
# tomlc99 six-product frozen-input consumer (member C)

Prepared from A13 candidate `53140c96174a99aa9f7d66538bb8b975121bafdb`. The 2026-11-29 bilateral written
input freeze adopts ID `b13-tomlc99-full-preview-v1`, version v1, original
835-byte profile. The three frozen input fixtures and reference manifest
come from B13 `01a8f140f00ce1f8564e2fd43dd84b9504bce113`, not from a live deployment. Their SHA-256 and
the reference manifest Git blob are checked by the client. Keep the actual
received deployment manifest and session unchanged. The reference manifest
may have historical preview metadata, not a deployment authorization.

## No network preparation

Download the CI artifact containing client.zip, source-commit.txt and
client.zip.sha256; verify SHA-256 and the agreed client commit before
extracting. On Windows Python 3.10+, run:

    python -m unittest discover -s labs/e13e14/tests -p "test_b13*clients.py" -v

Wait for B13's newly authorized SSH identity/host-key fingerprint, loopback
port mapping, normal member2-e14-1 deployment with full-profile enablement,
actual source and service image, manifest original and independent digest,
new prepared server job/trace, candidate path and session original/digest.
No SSH access or server start is performed by this branch.

    python labs/e13e14/b13_full_client.py preflight --session SESSION.json --session-sha256 SESSION_SHA --manifest MANIFEST.json --profile PROFILE.json --candidate CANDIDATE.Dockerfile --proposed Dockerfile.broken.proposed

## Authorized window only

Same arguments as preflight, replacing preflight with start and appending
--out NEW_CLIENT_OUT. Only normal mode is supported. Token entered using
the existing no-echo credential prompt, never stored. The first three POSTs
stop for B13's baseline-full/actual-graph.json and target-full/findings.json
actual originals and independently calculated raw SHA-256.

    python labs/e13e14/b13_full_client.py finish --out SAME_CLIENT_OUT --graph GRAPH.json --graph-sha256 GRAPH_SHA --findings FINDINGS.json --findings-sha256 FINDINGS_SHA

Six POSTs, no retries, no C4/C5/C8 replay. Preserve failure/ambiguity and
reconcile with B13 before continuing. CLIENT_FULL_CHAIN_PASS_AWAITING_ORIGINALS
requires whole-project MISSING=0 and six observed targets, preserves REDUNDANT.
It is not bilateral runtime signoff. B13 must supply original archive and
manifest, DRAFT baseline pair, raw logs/inspect, six worker originals,
incremental envelope/payload, patch, validation, actual command/stdout/stderr/
exit records and six-product mtime probe.

    python labs/e13e14/b13_full_client.py audit --out SAME_CLIENT_OUT --peer-job EXTRACTED_B13_JOB_ROOT --receipt NEW_RECEIPT.json

Audit reads expected paths of the fixed B13 implementation. An actual
deployment may require a reviewed path/contract adjustment; fail closed,
never rewrite originals to match. Independently verify outer archive digest,
inventory, role logs, source/deployment identity and obtain bilateral signoff.
No group-release claim. A13 four-service production code, previously accepted
personal and ECS candidate SHAs are unchanged.
