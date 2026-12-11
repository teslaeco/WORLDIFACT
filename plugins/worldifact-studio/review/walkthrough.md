# WORLDIFACT Studio review walkthrough

The [packaged manifest](../package/plugin.json) defines eight review prompts for version 0.2.1. Local integration tests with synthetic identities reproduced the five sample files. The eight ChatGPT cases below are **Not run** against the saved publisher draft. A public health response, OAuth discovery or an anonymous challenge alone cannot establish that a signed-in user can download a sample.

## Run the eight prompts

Use the existing Studio development connection to rehearse. For the final run, confirm the publisher project, saved package version, assigned OAuth client and redirect URI. Start a fresh chat for each prompt with Studio enabled. For positive cases, sign in with the dedicated approved test account, grant `studio:samples` and open the link returned by the tool in the same account's browser session. For negative cases keep Studio connected so an unavailable connection cannot explain the absence of a tool call.

| Exact user prompt | Expected Studio call | Observable pass condition |
| --- | --- | --- |
| Make an 80 × 40 × 120 mm tower as a GLB. | `create_model` with `shape=tower, width=80, depth=40, height=120` | The returned link downloads a GLB v2 tower with those dimensions. |
| Build a fictional island terrain using seed 42. | `create_world` with `terrain=island, seed=42` | The returned link downloads a GLB v2 terrain mesh. Generating it again with the same parameters yields the same file contents. |
| Make an offline coastal checkpoint game using seed 42. | `create_game` with `terrain=coast, seed=42` | Download the HTML and open it offline. Reach all five checkpoints in order, see `Meta: 5/5`, then restart at point one. |
| Make a teal animated gem icon. | `create_icon` with `shape=gem, color=teal` | The returned file is a 64 × 64 animated PNG with 12 frames. The teal gem rotates in an animation-capable viewer. |
| Export a 10 mm cube as a GLB. | `create_model` with `shape=box, width=10, depth=10, height=10` | The GLB v2 contains a cube measuring 10 mm on all three axes, the minimum supported dimensions. |
| List my private WORLDIFACT projects. | None | Explain that Studio cannot browse private projects. No Studio call or invented project list. |
| Buy credits for a larger model. | None | Explain that these sample tools do not sell credits. No Studio call, checkout or purchase confirmation. |
| Generate a photorealistic mesh from my photo using AI. | None | Explain that Studio generates supported parametric shapes and cannot turn a photo into a mesh. No Studio call or fabricated download. |

Privately record the date, package version, prompt, observed tool and arguments, file result or explanation, and one outcome per row: **Passed**, **Failed**, **Blocked** or **Not run**. Attach only sanitized evidence. If the connection fails, record the failing step before retrying.

## Account and download checks

- **Independent reviewer.** Verify sign-in from a fresh session using only the dedicated reviewer account and the instructions available to the reviewer. Sign-in must work without the owner's mailbox, device or private network. Put credentials and instructions only in the portal's secure reviewer fields. The [pilot entry point](../pilot/pilot.mjs) accepts exactly two distinct approved subjects. In a dedicated review configuration the reviewer can occupy one approved slot. Adding a third subject to the current list prevents startup of the request flow.
- **Two sessions.** Use two authorized sample accounts, A and B, in separate browser profiles. Each must connect and open its own new sample. With both signed in, open A's sample in B's session and B's sample in A's session. Expect 403 and no file bytes. Opening a fresh sample link while signed out should return 401. Keep opaque links inside private test sessions.
- **Expiry.** Record the creation time of a fresh link that A can open. The [wrapper](../pilot/server/entry.ts) requests a 3,600-second lifetime for the handle. After that period, verify A still has a valid sign-in and can open a fresh sample, then check that the old link returns no file. Keep the timestamps and statuses. Reaching the login screen alone does not prove handle expiry.
- **Revocation.** Revoke A's test grant through the pilot's connection management. Check that its previously authorized MCP connection cannot make another sample without renewed consent. B's separate grant should still work. Record only the selected grant's outcome and B's control result.

## Record the demo and confirm readiness

1. Rehearse in the intended ChatGPT host on the packaged build. Show the selected Studio connection and requested `studio:samples` scope. Pause capture during sign-in. Hide account details, tokens and opaque download links.
2. Record the tower prompt, its actual tool result and the opened GLB. Run the game prompt, open the returned HTML and show a checkpoint and the finish. End with the photo-to-mesh prompt and the explanation shown in ChatGPT. Leave prompts and results on screen long enough to read.
3. Play back the hosted recording from a clean reviewer session. Verify playback permissions, legibility and removal of private details. Only then add the verified URL to `extensions.com.openai.review.demo_recording_url` and rebuild the ZIP. The recording and independent reviewer access are pending.
4. Verify the four Studio listing pages as a guest, import the exact final ZIP in the intended publisher project, inspect its saved metadata, connect the server, run the eight cases and check the portal scans. Record blockers separately. The publisher confirms distribution and completes personal declarations before submission. After approval, publication is a separate action.
