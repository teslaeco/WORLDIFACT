# Default Astra durable-admission gap — 19 October 2026

## Finding and scope

The AI Shop default **Slow / Quality · GPT-6 Astra** request does not carry
`studioExecution`. On main `88cac55e296dc7517e84252fa66dba20ec15090d`,
`src/pages/ShopPage.tsx` defines that field only for an explicit execution
selection. The legacy standard path can instead carry `studioPricing`.

The existing gate in `server/studio.ts` requires `input.studioExecution`
before calling Oracle `/v1/jobs/stage`. Default Astra therefore reserves
account points and the provider budget before calling legacy `POST /v1/jobs`,
even when Oracle reports `oracle-durable-admission-v1`.

This is a reproduced coverage defect. An interrupted legacy submission can
leave an account reservation without a durable Oracle admission. It is
consistent with `ORACLE_JOB_MISSING`, but **the cause of the particular reported
request is not established**: its exact request ID has not been correlated
with the account ledger, Oracle databases, or journal. No private account
identifier, prompt, receipt ticket, or credential is included here.

## Fresh production evidence

All three checks reused existing reviewed workflows and existing Production
credentials inside GitHub runners. They made no generation request.

| UTC on 19 October | Check | Observed result |
| --- | --- | --- |
| 04:48:32 | [Oracle health, job 117894700614](https://github.com/teslaeco/WORLDIFACT/actions/runs/38307117617/job/117894700614) | Authenticated health verified; connector 33; Astra budget guard active; price review expires 28 October. |
| 04:49:47 | [Cloudflare settings, job 117895003274](https://github.com/teslaeco/WORLDIFACT/actions/runs/38155529898/job/117895003274) | Oracle endpoint and token bindings present; generation enabled; `logsEnabled:false` and `observabilityEnabled:false`. A secret endpoint cannot be compared by this settings read. |
| 04:55:08–09 | [Existing Oracle receipts, job 117896323182](https://github.com/teslaeco/WORLDIFACT/actions/runs/38594392649/job/117896323182) | Five fixed historical requests all returned HTTP 200. Two historical Astra requests remain failed; three Sol/Luna requests remain succeeded with matching sealed model receipts. These are older requests, not the reported missing request. |

The public Worker status read earlier on 19 October also advertised durable
admission for explicit execution selections. A healthy capability response does
not establish coverage of the default legacy request shape.

The checked 18 October H100 publication preserved the Studio server source.
The Oracle–H100 bridge change was a separate, uninstalled contract. These facts
do not establish an H100/Runpod cause for the reported error. The five retained
records also do not prove that every historical database record is intact.

Cloudflare's current settings cannot supply historical Workers Logs that were
not recorded. Direct Oracle console access was not completed because automatic
approval review reported capacity failure before opening the console. The
restricted maintenance dispatcher is not a journal or job-table reader.

## Candidate correction

The Worker negotiates an additional, exact capability:

```text
studioStandardAdmissionRevision = oracle-durable-standard-admission-v1
```

When both the existing durable-admission revision and this standard capability
match, a fresh owned legacy STANDARD request stages its exact existing payload
before any account or provider-budget reservation. The current execution-model
path keeps its existing revision and behavior. A missing or unknown capability
keeps the existing route; this permits ordered deployment without misrepresenting
what an older Oracle helper accepts.

An already admitted owned receipt is recovered before fresh preflight or
restaging. Ownership, immutable input hash, original pricing, and dispatch
claims remain authoritative. Lost staging acknowledgements do not fall back to
a billable legacy POST. Ambiguous START acknowledgements do not authorize a
second START, a second point hold, or a provider retry.

The separate `standard_admission_patch.py` is an **offline source transform**.
It accepts only the complete hash-pinned, installed durable-runtime predecessor
and generates changes to `durable_admission.py` and its embedded server hash.
It adds admission and materialization of the existing optional pricing contract.
It does not edit the frozen v1 helper, installer, release manifest, or historical
receipts.

| Existing request contract | Account points | Provider ceiling retained |
| --- | ---: | ---: |
| Legacy Astra without tier | 250 | USD 1.75 |
| Legacy standard tier | 250 | USD 2.00 |
| Legacy extended tier | 500 | USD 4.00 |
| Explicit model execution | Unchanged | Unchanged |

## Prepared incident metadata read

The accompanying [incident probe](../tools/oracle_diagnostics/INCIDENT_20261019.md)
uses the existing owner Cloud Shell and original SSH identity to inspect a
bounded selection of job and admission metadata for 03:00-04:00 UTC on 19 October,
or an exact original UUID. It reads no prompt, owner, payload, token or journal
content, and makes no provider or account request. The result remains private.

Both SQLite databases are opened read-only with schema, private-column, write,
time and row limits. Committed WAL rows remain visible; missing WAL companions
produce REFUSED / UNCONFIRMED, including for an otherwise quiet database. The
stores are read in separate transactions. Missing records never establish zero
provider spend. A runtime receipt marker is not installation verification.

The 20 offline tests passed in the author's and independent reviewer's runs,
including real SQLite WAL fixtures and strict response validation. Existing
Oracle audit CI discovers them without new workflows or permissions. This probe
has not been executed against the live VM; console access remains blocked by
automatic approval review's capacity failure.

## Validation and deployment boundary

The focused Worker tests run the real Studio, account-entitlement and
provider-budget implementations with inert HTTP fixtures. They cover the
original explicit selections and the three legacy pricing shapes, staging
before holds, failed/lost acknowledgements, immutable receipts, ownership,
recovery and one-use dispatch.

The focused suite passes **11/11** with the candidate. The same 11 tests run
against the unmodified main Studio source pass 7 and fail 4, reproducing the
missing standard staging, unpriced recovery and acknowledgement boundaries.

The eight local Python tests pass **8/8** with the actual pricing/execution
binders and SQLite, including 12 standard requests, six explicit model/mode
selections, reconstruction after a lost acknowledgement, and rejection of changed
contracts. These are CPU fixtures, not a live generation or native Oracle upgrade.
The first candidate commit, `68dddb2cce13f33136bc1ea640fb0d301b889f9b`, passed all
eight PR workflows. [Application CI 39202749521](https://github.com/teslaeco/WORLDIFACT/actions/runs/39202749521)
passed **2,377/2,377 tests, zero skips**, lint, type checking, HTTP smoke,
production build, foundation assembly and `npm run deploy:check`.
[Oracle CI 39202749510](https://github.com/teslaeco/WORLDIFACT/actions/runs/39202749510)
passed **89/89 tests on both Python 3.9 and 3.12**, including the positive
17-file source-reconstruction test. The original native gate pins were also
verified. This establishes candidate compatibility in CI, not installation on
the live VM.

**This candidate is not installed on Oracle or deployed to the Worker.** The
Worker change alone cannot enable the new capability on the current runtime.
A separate source-bound successor upgrade must validate the actual current
runtime and receipts, preserve both databases, run the native and ingress gates,
and produce matching new source attestations. Copying two files without updating
the verified receipt chain is insufficient. The historical v1 installer must not
be rerun on the already installed durable runtime.

Recovery of the reported request remains a separate evidence task: identify its
original ID, read both `jobs.sqlite` and `admissions.sqlite`, and reconcile
provider liability from the existing receipts. A missing record does not by
itself establish zero cost. No automatic paid retry, refund, reset, or deletion
is part of this correction.

