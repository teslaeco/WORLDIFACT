# WORLDIFACT Epic desktop power

The user-facing Worker calls this private service through the `PortalPower` entrypoint, after verifying the session owner. The default entrypoint always returns 404. There is no public route. Status is read-only and the broker can address only pod `cbg4qqz83e85rw`.

The deployed broker has only the Durable Object binding. It returns `unavailable` until explicitly provisioned. Installing it adds no RunPod charge. The signed viewer for a running pod operates independently.

## Enabling a future cold start

1. Establish a trusted provider-side bootstrap and a private Oracle restoration service. The ephemeral pod loses its SSH identity, the client's authorized key and the graphical environment on stop. The restore service must independently authenticate the new host and port, verify the pod ID, and restore the signed viewer and GUI. The operator should use a separately controlled first boot to verify the full path. See the portal's ops guide for the existing warm restore.
2. Bind this independent service as `COLD_RESTORE`. It must answer a read-only `GET https://restore.internal/capabilities` with `{"pod":"cbg4qqz83e85rw","ready":true}` only when configured and verified. `POST https://restore.internal/restore` must be idempotent per Idempotency-Key and return `{"ready":true}` only after actual readiness.
3. Reconcile earlier tests and other spending against the owner's cumulative USD 10 budget. Supply `REMAINING_CENTS` as an integer allocation after those charges. This ceiling is shared by all sessions of this broker. Avoid increasing it for the same authorization. The ledger conservatively reserves 44 cents for each 30-minute session, including a ten-minute stop margin at the maximum accepted rate of USD 0.65/hour. Reservations persist across deploys, refreshes and concurrent clicks. Delayed stop observations incur additional accounting. This internal estimate cannot guarantee an account-wide billing ceiling during provider outages or unrelated account activity.
4. After authorization for the credential's provider scope, put `RUNPOD_API_KEY` in **Cloudflare → Workers & Pages → worldifact-epic-power-v1 → Settings → Variables and Secrets** as an encrypted secret. The currently offered RunPod Pods Write scope can affect more than one pod. Enter the credential directly in the provider dashboard. The unconfigured broker accepts no user credentials or pod coordinates.
5. Verify the actual resume, independent shutdown, provider stop, and resulting billing within the owner's limit. Until then, report the warm desktop and cold-start verification separately.

## Tests

Run `node --test worker.test.cjs` with the repository's Miniflare installed. The local Workerd runtime exercises a fake provider and restore service. No test requests reach RunPod.
