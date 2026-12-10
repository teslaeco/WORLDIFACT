# Generator contest status

Checked 10 December 2026. The contest named in the repository's launch draft is the **GPT-6 Astra Challenge** on Product Hunt. The organizer's page dates the event to **18 September 2026**, says entrants were to build with GPT-6 Astra and launch their product, and shows a leaderboard with 811 participating launches. That launch date has passed. The lighthouse experiment has no confirmed entry in this edition. [Official contest page](https://www.producthunt.com/contests/gpt-6-astra-challenge) · [Earlier project launch draft](CONTEST_SUBMISSION_DRAFT.md)

| Question | Evidence and status |
| --- | --- |
| Was there a precise closing time? | The official page identifies the launch day. An hour and time zone for the cutoff were unavailable on that page. |
| Can a participant resident in Poland enter? | Unverified. The public contest page gives no country eligibility terms. The archived launch guide link returned a JavaScript shell in this check. [Launch guide linked by the earlier draft](https://app.notion.com/p/teamhome1431/GPT-6-Astra-Challenge-Product-Hunt-Launch-Guide-3d62e1256c9e80f39bccdd2ab93bb306) |
| Can the existing WORLDIFACT project or its new generator enter? | Unverified. The competition page gives no rule about pre-existing projects or new work within them. The repository has an earlier launch draft for WORLDIFACT. |
| What can a future demo reuse? | The repository's MIT licence permits reuse of covered software with the copyright and permission notice. Imported models, imagery, textures and other third-party assets have separate provenance and use terms. Check the rights for the exact files selected for any future entry. [Software licence](../LICENSE) · [Asset notices](../ASSET_LICENSES.md) |

## Open alternative for the lighthouse demo

The **Open Agentic Web Challenge** accepts entries until **11 January 2027 at 17:00 in Poland (16:00 UTC)**. The official rules say “NO PURCHASE OR PAYMENT NECESSARY TO ENTER OR WIN.” Devpost lists “All countries/territories, excluding standard exceptions: Brazil, Crimea, Cuba, Iran, North Korea, Quebec, Russia”. This includes Poland. Entrants must meet the legal age of majority where they reside and the other eligibility provisions in section 3. [Official rules and dates](https://cognizant-agenticweb.devpost.com/rules) · [Event and eligibility](https://cognizant-agenticweb.devpost.com/)

An existing project “must have been significantly updated after the start of the Hackathon Submission Period”. Entrants must explain what changed. A focused entry could extend the existing lighthouse page with a browser agent that takes a visitor's choice of renders, sketches or video, runs the existing two-view reconstruction, and returns the GLB with its settings. Keep the existing algorithm and inputs identified in the description. The contest-specific work would be the discoverable agent-network JSON, a conforming browser runtime and a working user interface that exercises the real generation action. The rules refer to the specification at the **start** of the submission period. [Project requirements](https://cognizant-agenticweb.devpost.com/rules) · [Opening-day specification](https://github.com/cognizant-ai-labs/agentic-web/blob/e4a8727d5c6807233b8976f28494bbdac7bc1c6e/docs/worldwide_agentic_web_mvp_spec.md)

The current review build supplies the inputs, the generator and its verified downloads. An entry still requires implementing and testing the agent integration, a publicly accessible site for judges, screenshots, an English description or translation, and a public YouTube browser demonstration in which the entrant explains the project. The organizer requests a video under two minutes. The owner would also need to confirm rights to the selected materials and document the significant update. This was a rules check only. [Submission requirements](https://cognizant-agenticweb.devpost.com/) · [Official rules](https://cognizant-agenticweb.devpost.com/rules)

## Demonstration material

**Working title** — One lighthouse, three reconstruction inputs.

**Demo copy** — Start with a lighthouse on a rocky island. Inspect its source views, then generate a mesh from two render silhouettes, two drawn profiles or two labeled video frames. Rotate each model, download its GLB and compare the results in Blender. The square shoreline and the cottage blending into the base show the limits of two-view reconstruction. Download the separate five-checkpoint Roblox place to inspect the game export.

**Capture sequence** — Show the authored reference first. Choose a front and side pair and capture a real Generate action, then rotate the exported GLB next to its input. Switch to the two other input types before showing the Blender comparison. End with the place download. Capture Roblox Studio gameplay only after a successful Play session on a supported workstation.

The inputs, downloadable artifacts and independent evaluation all come from [the same study](LIGHTHOUSE_GENERATOR_REVIEW.md).
