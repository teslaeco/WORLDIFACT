# Restoring the private Epic desktop

Run `resume-epic-linux.sh` from the Oracle archive host after the authorized GPU owner starts the intended x86-64 RunPod. This operation requires the Ubuntu 24.04 RunPod image, the non-root desktop account `ubuntu`, and SSH access as pod root. The full desktop also requires the token-protected RunPod Jupyter service on port 8888, Python with Jupyter Server and cryptography, and the corresponding private WORLDIFACT gateway configured for that pod.

After container replacement, use the authenticated RunPod Connect panel to obtain the current SSH address and port, install the Oracle **public** key in the pod, and check its host fingerprint against the public host key read inside that same pod. Put that verified host key in an operator-owned SSH configuration with a private known-hosts file. The helper checks this key and the expected pod ID from the container's init environment before copying files. A new ephemeral container can require a fresh enrollment.

From the private archive directory for the test, invoke the operator helper using actual archive paths:

```bash
./resume-epic-linux.sh \
  ../EpicGamesLauncher-x86_64.deb \
  installed/installed-native-launcher.tar.gz \
  ssh-config worldifact-test "$POD_ID" \
  viewer/viewer-edge-final.tar.gz
```

The five-argument form restores the native Epic Games Launcher. Adding the sixth argument prepares the private noVNC viewer, the WORLDIFACT input panel and Firefox. Both forms check SHA-256 for the recorded build, cache verified transfers, and serialize launcher restores. The desktop form reuses an active browser without changing the focused tab and verifies the existing private viewer before attempting startup.

For an end-to-end acceptance check, open the owner-only WORLDIFACT portal, confirm an unauthenticated browser cannot open the desktop, and check input in a non-sensitive field. The initial editor archive is acquired through the desktop after the owner signs in to Epic. The Oracle snapshot contains application files. Browser profiles and login credentials are excluded.

The pod's `/workspace` during this test was on ephemeral container storage. Owner control of RunPod billing, provisioning and cutoffs belongs to the cloud control plane. A successful warm restore does not verify a future cold boot, paid capacity, SSH endpoint re-enrollment or the production portal's authorization.

## Restore the Unreal Editor and project

The private engine archive for Linux x86-64 is named `Linux_Unreal_Engine_5.8.4.zip`. Epic build 58902052 contains 299,959 ZIP entries and expands to 76,967,950,798 bytes. The source ZIP has 39,819,212,076 bytes and SHA-256 `cdff1e0c02010eb4fcf9c38d293cfd0f1afda09272256c146d73db52f570f607`. Put the helper next to the completed ZIP on the archive host. Keep each optional project tarball in `projects/<name>.tar.gz` and its SHA-256 in `projects/<name>.sha256`.

After restoring the private desktop and enrolling the SSH host, run:

```bash
./restore-engine.sh /absolute/path/to/ssh-config worldifact-test "$POD_ID"
./restore-engine.sh /absolute/path/to/ssh-config worldifact-test "$POD_ID" microphone
```

The first command verifies or restores the editor. The second keeps an existing project or restores its private backup and opens its window on display `:83`. Passing `coast` opens the compiled Worldifact Coast game with the Vulkan renderer. Passing `microphone` opens its project in Unreal Editor. A cold restore needs space for the ZIP, the expanded editor and the selected project. Source transfers resume with rsync. A known partial editor extraction can be retried. On the pod the editor lives at `/workspace/worldifact-epic-test/engines/5.8.4/Engine/Binaries/Linux/UnrealEditor`. A warm verification checks the executable digest, build metadata, Vulkan module and linked dependencies before skipping transfer. Keep the provider's budget watchdog running during restores.
