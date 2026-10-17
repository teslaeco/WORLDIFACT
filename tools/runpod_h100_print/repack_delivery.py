"""Copy one verified, already encrypted delivery into connector-sized groups.

No provider credentials, storage operations, decryption or paid requests.
"""
import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

RUN = 39069183817
COMMIT = 'ba7ea6f434fadc1cee8a3ae22c6e1c09b8ad803e'
ARTIFACT = 12115291622
SIZE = 651920661
SHA256 = 'a6347d67db949f7d9fd2d2d47d4a288a41488289d946491f5b76240e709afe9c'
LIMIT = 400 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run = json.loads((args.work / 'h100-delivery-run.json').read_bytes())
    artifact = json.loads((args.work / 'h100-delivery-artifact.json').read_bytes())
    require(run['id'] == RUN and run['head_sha'] == COMMIT, 'RUN_IDENTITY')
    require(run['repository']['full_name'] == 'teslaeco/WORLDIFACT', 'RUN_REPOSITORY')
    require(run['head_repository']['full_name'] == 'teslaeco/WORLDIFACT', 'RUN_HEAD_REPOSITORY')
    require(run['event'] == 'push' and run['run_attempt'] == 1, 'RUN_EVENT')
    require(run['status'] == 'completed' and run['conclusion'] == 'success', 'RUN_SUCCESS')
    require(run['path'].split('@', 1)[0] == '.github/workflows/h100-print-gpu-resume-once.yml', 'RUN_WORKFLOW')
    require(artifact['id'] == ARTIFACT and artifact['workflow_run']['id'] == RUN, 'ARTIFACT_IDENTITY')
    require(artifact['workflow_run']['head_sha'] == COMMIT and not artifact['expired'], 'ARTIFACT_SOURCE')
    require(artifact['size_in_bytes'] == SIZE and artifact['digest'] == f'sha256:{SHA256}', 'ARTIFACT_DIGEST')
    archive = args.work / 'h100-sealed-archive.zip'
    require(archive.stat().st_size == SIZE, 'ARCHIVE_SIZE')
    with archive.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == SHA256, 'ARCHIVE_HASH')
    require(not args.output.exists(), 'OUTPUT_MUST_BE_NEW')
    groups = [args.output / 'a', args.output / 'b']
    totals = [0, 0]
    with zipfile.ZipFile(archive) as zipped:
        entries = zipped.infolist()
        names = [entry.filename for entry in entries]
        require(len(names) == len(set(names)) and 2 <= len(names) <= 40, 'ZIP_ENTRIES')
        require(all(name == 'manifest.json' or re.fullmatch(r'delivery\.part-\d{4}\.sealed', name) for name in names), 'ZIP_ALLOWLIST')
        require('manifest.json' in names, 'MANIFEST_REQUIRED')
        for entry in entries:
            require(not entry.is_dir() and (entry.external_attr >> 16) & 0o170000 != 0o120000, 'ZIP_REGULAR_FILES')
            require(0 < entry.file_size <= 80 * 1024 * 1024, 'ENTRY_SIZE')
        require(zipped.getinfo('manifest.json').file_size < 1024 * 1024, 'MANIFEST_SIZE')
        manifest = zipped.read('manifest.json')
        for group in groups:
            group.mkdir(parents=True, exist_ok=False)
            (group / 'manifest.json').write_bytes(manifest)
        totals = [len(manifest), len(manifest)]
        for name in sorted(set(names) - {'manifest.json'}):
            target = min(range(2), key=lambda index: totals[index])
            entry = zipped.getinfo(name)
            require(totals[target] + entry.file_size < LIMIT, 'GROUP_SIZE')
            with zipped.open(entry) as source, (groups[target] / name).open('xb') as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
            totals[target] += entry.file_size
    print(json.dumps({'sourceRun': RUN, 'sourceArtifact': ARTIFACT, 'archiveSha256': SHA256,
                      'groupsBytes': totals, 'encryptedBytesUnchanged': True, 'providerCalls': 0}))


if __name__ == '__main__':
    main()
