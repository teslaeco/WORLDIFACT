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

For an end-to-end acceptance check, open the owner-only WORLDIFACT portal, confirm an unauthenticated browser cannot open the desktop, and check input in a non-sensitive field. The editor is downloaded separately once the owner signs in to Epic. The Oracle snapshot contains application files. Browser profiles and login credentials are excluded.

The pod's `/workspace` during this test was on ephemeral container storage. Owner control of RunPod billing, provisioning and cutoffs belongs to the cloud control plane. A successful warm restore does not verify a future cold boot, paid capacity, SSH endpoint re-enrollment or the production portal's authorization.
