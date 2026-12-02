# WORLDIFACT — hackathon fit review

Checked through authenticated Devpost tools on 2 December 2026. No registration, new Devpost project, or submission was created. Draft concepts below are proposals, not claims that the functionality has shipped.

## Recommended: Open Agentic Web Challenge

Rules summary: entrants must meet the age and residence requirements. Existing projects need substantial work during the submission window. Third-party code, models and assets require appropriate usage rights.

- Official event: https://cognizant-agenticweb.devpost.com
- Live phase: submissions_open.
- Deadline from get_key_dates: 11 January 2027, 16:00 UTC / 17:00 Europe/Amsterdam.
- Strongest scope: an independently usable, open-source WORLDIFACT asset quality and execution agent that operates inside the website, inspects model evidence, produces ten-view QA reports, and requests authorized on-demand processing. The actual engine/renderer can remain a backend service. A collection of Unreal renders alone does not meet the website-agent requirement.
- Official specification: https://github.com/cognizant-ai-labs/agentic-web/blob/main/docs/worldwide_agentic_web_mvp_spec.md
- Official starting repository: https://github.com/cognizant-ai-labs/agentic-web





The official eligibility response lists excluded regions as Brazil, Crimea, Cuba, Iran, North Korea, Quebec, Russia. Residence/other eligibility and agreement have not been confirmed for a submission. The overview expressly calls for open-source work. Code and asset licenses must be checked before opening any currently private component.

Submission requirements read live: a public conforming agent-network JSON; browser runtime; interaction interface; working agent network; descriptive writeup; website screenshot; a public YouTube demo under two minutes. Formal requirements say the entrant must explain the project, not AI-generated. A later office-hour announcement says a voiceover tool is acceptable; use Sebastian's own narration to satisfy the stricter requirement.

AI assistance is expressly permitted in the November 24 office-hour announcement, including Codex. The same announcement recommends existing models and describes a bring-your-own-model/key approach. It also says the first Otari credits were exhausted; no free-credit assumption should enter the RunPod budget.

### Proposed entry text — draft, pending implementation evidence

**Name:** WORLDIFACT Asset Evidence Studio

**Tagline:** Browser agents that help creators inspect, reproduce, and improve detailed 3D assets with visible evidence.

**Problem:** A plausible thumbnail can conceal missing geometry, mismatched material maps, and an asset that has never been tested in an engine. Creators need a repeatable way to inspect what was actually produced.

**Proposed solution:** WORLDIFACT connects asset manifests, six cardinal views and four diagonal views, material provenance, and renderer logs in one review flow. Browser agents explain failed checks and prepare a reproducible repair job. Compute runs on demand within an explicit budget; archives remain on the owner's storage. Passing automated checks does not replace visual approval.

**Demo to record once implemented:** select one real model; inspect its ten rendered views and material maps; show a genuine failed check; repair the issue; rerun validation; show the updated result and actual processing cost. Show browser-agent interoperability and the public manifest/runtime, rather than only a dashboard.

**Current submission blockers:** conforming running browser agent not yet verified; real Unreal render evidence not yet verified; selected assets and licenses need audit; human narration/video missing; project-specific registration/rules agreement and final submission approval still required.

## Alternative: Build with AI — PICO Space Program

- Official event: https://pico-space-program.devpost.com
- Live phase: submissions_open.
- Deadline from get_key_dates: 1 February 2027, 20:00 UTC / 21:00 Europe/Amsterdam.
- Suitable scope: a spatial WORLDIFACT music shop or textile workshop, using the existing Unity work and detailed assets. Unity is recommended; the rules also permit other engines that build for PICO. Do not promise that the current Unreal project already runs there.
- Official resources: https://picospaceprogram.com/setup/unity.md and https://developer.picoxr.com/document/?platform=unity




Eligibility caveat: the structured tool summary says all countries except standard exclusions, but the full formal rules explicitly limit eligible representatives to named countries including EU/EEA, UK, US, Canada excluding Quebec and others. Treat the full rules as controlling. Both Poland and the Netherlands are within the listed EU category; legal residence, age and other exclusions still require confirmation before entry.

Live requirements: PICO developer account; PICO Developer Discord membership by submission; working APK; GitHub repository containing code, assets, build/run instructions and relevant license; private repository access for the designated judge if used; public YouTube demo under three minutes; English text or translation; disclosure of AI tools/models. The overview specifically emphasizes emulator-based submissions. Use an official-emulator build and recorded test to avoid ambiguity.

The official resources announce AI credits/program perks in December but do not confirm an allocated amount for this user. Do not count them as available funds. The December 1 announcement advertises recurring live porting/setup clinics; it is a useful support resource, not evidence that integration is already complete.

### Proposed entry concept — draft

**WORLDIFACT Spatial Music & Materials Workshop:** inspect realistically modeled instruments and production equipment at life size, switch material and lighting diagnostics, and see ten-view QA evidence. A narrow, polished interactive room is a stronger testable competition entry than a claim to have completed every planned open world at once. The wider WORLDIFACT roadmap remains intact.

## Common requirements before any submission

- Demonstrate actual behavior in the target environment.
- Clearly identify work added during the competition window.
- Keep private family footage out of public submission media unless separately authorized for that destination.
- Use original or properly licensed assets; reference screenshots of commercial games are not game assets or a redistribution license.
- Do not redistribute Unreal engine source/binaries under the project's open-source license.
- Ask for project-specific agreement only after a concrete entry and requirements are ready to review.
