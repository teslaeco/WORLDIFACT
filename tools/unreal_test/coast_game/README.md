# Coastal game source

Production: https://worldifact.com/test-unreal-worldifact/coast-game.html

The browser source is in `public/test-unreal-worldifact/coast-game/`. Run `node --test tools/unreal_test/coast_game/simulation.test.mjs` from the repository root. Generation scripts expect the complete Blender source staging layout from the Worldifact coastal archive: `coastal-assets/coastal-world.blend` and `coastal-8k/textures/kloppenheim_03_puresky_8k.hdr` beside the build workspace. Public runtime assets are independently hash-checked in the release manifest.
