"""Verify the Studio server annotation change offline on a temporary source copy."""

import argparse
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
BIN = HERE.parents[2] / "node_modules" / ".bin"
FIXTURE = "8fad88df8da16c0f63643c8e969f58af3795317eecc90e05a13baf3a7a650584"
RELEASE = "930ef3eab9ffab9c958f7ea403c0b832887fee108eff65e227aaabaecc0fcee9"
REBUILT = "614cc04b859abbf171c3140e8b2b5dbcace0b5993777b703e008e7d53d969819"
ENTRY_BEFORE = "7f27bb760bbc7a35a95cdd9f7b00922717eeb8a425be5411dfcdd71d6179e9b2"
ENTRY_AFTER = "04fbc91d0073cdcfafbe6c9c2cf96f48c4845067512fa03791a79accc43e17b5"
PROVIDER_SHA512 = "5bw7JJI9Nd4ArHfNnvTF8H2OpSbA2GbqTmX80ly47h7dR+atgjFsn9Wfz+biKlAKClTEUYE0KAr791RkED41VA=="


def digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).digest()


def build(root, bin_dir, node_path=""):
    subprocess.run(
        [bin_dir / "esbuild", "pilot.mjs", "--bundle", "--external:cloudflare:workers",
         "--format=esm", "--platform=neutral", "--main-fields=main", "--target=es2022",
         "--outfile=studio.mjs"],
        cwd=root, env={**os.environ, "NODE_PATH": str(node_path)}, check=True,
    )


def smoke(root, bin_dir):
    for name in ("bundle-test.capnp", "bundle-test.mjs"):
        shutil.copyfile(HERE / "tests" / name, root / name)
    subprocess.run([bin_dir / "workerd", "test", "bundle-test.capnp", "bundle-smoke"],
                   cwd=root, check=True, timeout=30)


def verify_release(root, provider, bin_dir):
    if base64.b64encode(digest(provider, "sha512")).decode() != PROVIDER_SHA512:
        raise SystemExit("Incorrect workers-oauth-provider 1.2.1 tarball SHA-512")
    # Preserve the dependency path recorded in the original esbuild source comments.
    deps = root.parent / "worldifact-dots-scope-repair" / "node_modules"
    package = deps / "@cloudflare" / "workers-oauth-provider"
    with tarfile.open(provider) as tar:
        for name in ("package.json", "dist/oauth-provider.js"):
            target = package / name
            target.parent.mkdir(parents=True, exist_ok=True)
            member = tar.getmember("package/" + name)
            if not member.isfile():
                raise SystemExit("Expected a regular file in the OAuth provider package")
            with tar.extractfile(member) as source, target.open("wb") as dest:
                shutil.copyfileobj(source, dest)
    print("Release build with the original identity broker", flush=True)
    build(root, bin_dir, deps)
    if digest(root / "studio.mjs").hex() != REBUILT:
        raise SystemExit("The release bundle differs from the reference patched build")
    smoke(root, bin_dir)
    print("Release bundle SHA-256:", REBUILT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="original Studio release or source fixture ZIP")
    parser.add_argument("--provider-tarball", type=Path, help="locked OAuth provider for the full release")
    parser.add_argument("--bin-dir", type=Path, default=BIN, help="directory with esbuild and workerd")
    args = parser.parse_args()
    bin_dir = args.bin_dir.resolve()
    checksum = digest(args.archive).hex()
    if checksum not in (FIXTURE, RELEASE):
        parser.error("Expected fixture-zrodel.zip or the original Studio-RFC9207-discovery-SZKIC.zip")
    if checksum == RELEASE and not args.provider_tarball:
        parser.error("Full release verification requires --provider-tarball")
    for name, version in (("esbuild", "0.28.1"), ("workerd", "workerd 2026-09-11")):
        binary = bin_dir / name
        if not binary.is_file() or subprocess.check_output([binary, "--version"], text=True).strip() != version:
            parser.error(f"Expected {name} ({version}) in {bin_dir}. See --bin-dir in the README.")

    with TemporaryDirectory() as tmp, ZipFile(args.archive) as archive:
        root = Path(tmp) / "source"
        files = ["pilot.mjs", "engine.mjs", "server/entry.ts", "server/accounts.ts",
                 "server/guard.ts", "server/loginPage.ts"]
        if checksum == RELEASE:
            files += ["src/lib/accountDestination.ts", "server/mcpOAuth.ts"]
        for name in files:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(name))
        patch = HERE / "studio-tool-annotations.patch"
        entry = root / "server/entry.ts"
        if digest(entry).hex() != ENTRY_BEFORE:
            raise SystemExit("Unexpected original server/entry.ts SHA-256")
        subprocess.run(["git", "apply", "--no-index", str(patch)], cwd=root, check=True)
        if digest(entry).hex() != ENTRY_AFTER:
            raise SystemExit("Unexpected patched server/entry.ts SHA-256")
        if checksum == RELEASE:
            verify_release(root, args.provider_tarball, bin_dir)

        print("Source tests with a local identity double", flush=True)
        shutil.copyfile(HERE / "tests/broker-fixture.mjs", root / "server/mcpOAuth.ts")
        shutil.copyfile(HERE / "tests/annotations.test.mjs", root / "annotations.test.mjs")
        test = ["node", "--test", "annotations.test.mjs"]
        subprocess.run(test, cwd=root, check=True, timeout=30)
        print("Compiled tests with the same local identity double", flush=True)
        build(root, bin_dir)
        smoke(root, bin_dir)
        # Exercise the identical test suite against the bytes just loaded by workerd.
        shutil.copyfile(root / "studio.mjs", root / "pilot.mjs")
        subprocess.run(test, cwd=root, check=True, timeout=30)


if __name__ == "__main__":
    main()
