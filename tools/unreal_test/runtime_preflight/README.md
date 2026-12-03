# Native Unreal host preflight

This read-only script checks a prospective **Linux x86-64** execution host before loading the WORLDIFACT models. It does not start Unreal, create or restart a pod, download an engine, change drivers, or call any billing API. It writes one new report and refuses to replace an existing report.

```bash
python host_preflight.py --engine-root /data/UnrealEngine \
  --disk-path /data --required-free-gib 120 --report preflight-001.json
```

`120` is only an example requested disk budget, **not an Epic requirement**. Set it from the actual archive, unpacked engine, project and shader-cache sizes, with a working reserve. Without this input the result requires manual review. The default 32 GiB RAM threshold is this task's conservative test policy, configurable with `--min-ram-gib`; it is not a guarantee of sufficient RAM for every 8K asset or an assertion of Epic's minimum requirement.

The probe reads:

- host architecture, CPU count and visible CPU affinity;
- `/proc/meminfo`, visible cgroup-v2 ancestors and their current usage, with a conservative fallback for legacy cgroups;
- free disk at the explicitly supplied existing path;
- `Engine/Build/Build.version` and the Linux editor's ELF architecture/executable bit, without launching it;
- optional installed `nvidia-smi` and `vulkaninfo --summary`, with 20-second command timeouts.

A large host RAM value does not override a smaller visible container quota. A missing usage reading is not treated as available RAM. A CUDA-visible GPU does not prove Vulkan support. A CPU Vulkan renderer cannot pass as a hardware device. Hidden ancestor limits, virtual GPU specifics, permissions and memory pressure may still require review. The script does not identify which device the editor will ultimately select or measure FPS, Nanite, Lumen, ray tracing or actual render quality. A version JSON and binary header are readiness checks, not proof that the engine runs or that the installation is authentic.

Exit `0` means these host checks passed; exit `2` means blocked or manual review. Other exceptions fail the command. No result marks engine execution as tested or claims the $10 RunPod budget is enforced: **stopping an editor process would not stop provider billing**. A separate verified pod-stop workflow is still needed before a paid run.

`current-executor-preflight-v2.json` is an actual check of the local preparation environment, not RunPod or Oracle. Its blocked result is expected: no engine and no hardware Vulkan renderer were found. Unit fixtures are only policy tests.

Official background, checked 2026-12-02:

- [Epic Linux requirements](https://dev.epicgames.com/documentation/unreal-engine/linux-development-requirements-for-unreal-engine?lang=en-US) recommends 32 GB RAM and a hardware Vulkan GPU. The current page labels itself UE5.9, with a version table covering5.7–5.8; do not treat all current driver guidance as a version-pinned5.8.4 execution test.
- [Linux cgroup-v2 documentation](https://docs.kernel.org/admin-guide/cgroup-v2.html) describes `memory.max` and `memory.current` and hierarchical resource limits.

Run the policy tests with `python -m unittest discover -s . -p 'test_host_preflight.py' -v`.

Repository test command (from the checkout root): `python -m unittest discover -s tests/unreal_test -p "test_host_preflight.py" -v`.
