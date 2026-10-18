# Oracle activation status discrepancy — 2026-10-18

## Evidence from owner Cloud Shell (18:17 local)

The creator ran `python3 /tmp/worldifact_activate.py` without arguments. The actual launcher source explicitly prints **PLAN ONLY**, does not download/install, and does not invoke paid providers. The separately invoked `--status` read the durable historic activation attempt:
- `state=finished`
- `phase=WORLDIFACT_DURABLE_ADMISSION_NOT_CONFIRMED`
- `refusal_code=launcher_unconfirmed`
- `activation_committed=null`
- `job_rows_changed=false`, `paid_generation_requested=false`, `provider_limits_changed=false`

This is **not evidence of a successful fresh install** and is **not permission to rerun the paid generator or force activation**. The record may be inconsistent with the actual VM source following later valid upgrades; a single failed historic launcher receipt is not proof of a rollback.

Previous independent creator-observed, authenticated Cloud Shell audit established:
- `froge-blender` instance RUNNING
- `froge-worker.service` ACTIVE, `froge-tunnel.service` ACTIVE
- Zero active jobs at that earlier point
- `source_matches=false` compared with a historical fast installer lock (not automatic proof of corruption)
- H100 V2 references staged privately on the VM, with the exact 10,552,952-byte ZIP hash `4aeae715881d51b3df297a5e54b47aaa318b1ecc54bed986cd9322c08921965e`
- No confirmed transfer of these V2 source images into R2; no actual multi-view H100 V2 inference

## Remediation without destructive steps

New `tools/oracle_h100_bridge/inspect_oracle_status.py` performs one independent read-only check from the creator's existing OCI Cloud Shell: exact running VM and pinned known-host SSH; current `server.py` SHA-256 vs reviewed historic durable install; presence of the dedicated receipt, the historic attempt state, worker/tunnel service status, SQLite query-only quick check and aggregate pending-job count, free disk and new private reference ZIP hash.

This tool **does not** import/execute installed application code, call RunPod, charge Astra, restart or stop services, change SQLite, publish a Cloudflare deployment or reread customer job text/IDs. A NO/UNKNOWN result prohibits a new maintenance command and demands precise evidence reconciliation.

### Phone-friendly command after review and merge

Use one SHA-pinned public GitHub raw URL for the helper, save to `/tmp/wf_oracle_status.py`, run `python3 -B /tmp/wf_oracle_status.py`. The exact commit SHA must be read from the merged commit; never use a speculative commit.

### Go / No Go

**NO-GO** for paid H100 V2 until current Oracle runtime is reconciled, private input is admitted to R2 with full hash evidence, a real commercially licensable four-view-conditioned engine is proven, RunPod price/availability checked, and one durable idempotent job is admitted. The creator has consented to one paid test; do not interpret consent as evidence that old paid job state is clear or that the front-only TRELLIS.2 engine can reproduce all four views.
