"""Add a verified gallery directory while proving every existing file is intact."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil


def check(value, message):
    if not value:
        raise ValueError(message)


def snapshot(root):
    root = Path(root)
    check(root.is_dir() and not root.is_symlink(), 'Release directory required')
    files = {}
    for path in sorted(root.rglob('*')):
        check(not path.is_symlink(), 'Release symlink rejected')
        if path.is_dir():
            continue
        check(path.is_file(), 'Regular release files required')
        with path.open('rb') as stream:
            sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        files[str(path.relative_to(root))] = {'bytes': path.stat().st_size, 'sha256': sha}
    return files


def assert_preserved(before, after):
    check(all(after.get(name) == value for name, value in before.items()), 'Existing release bytes changed')
    added = set(after) - set(before)
    check(added and all(name.startswith('print-tests/') for name in added), 'Non-gallery addition rejected')
    return sorted(added)


def compose(dist, package, receipt):
    dist, package = Path(dist), Path(package)
    before = snapshot(dist)
    check(before and not any(name.startswith('print-tests/') for name in before)
          and not (dist / 'print-tests').exists(), 'Initial gallery target must not exist')
    actual = snapshot(package)
    expected = {item['path']: {'bytes': item['bytes'], 'sha256': item['sha256']} for item in receipt['files']}
    check(actual == expected and len(expected) == len(receipt['files']), 'Gallery package differs from reviewed receipt')
    pattern = re.compile(r'(?:index\.html|catalog\.json|gallery\.css|[a-z0-9][a-z0-9-]{0,79}/(?:index\.html|manifest\.json|model\.js|viewer-core\.js|gallery\.css|assets/(?:(?:make|game|(?:clay|pbr)_[a-z_]+)-[0-9a-f]{64}\.(?:glb|stl|3mf|blend|png)(?:\.part-[0-9]{4})?|qa-[0-9a-f]{64}\.json)))')
    check(all(pattern.fullmatch(name) and 0 < value['bytes'] <= 20 * 1024 * 1024 for name, value in actual.items()),
          'Unreviewed gallery path or static size rejected')
    shutil.copytree(package, dist / 'print-tests')
    after = snapshot(dist)
    added = assert_preserved(before, after)
    check(added == sorted('print-tests/' + name for name in actual), 'Unexpected composed asset set')
    return {'existingFilesPreserved': len(before), 'addedFiles': len(added), 'existing': before,
            'additions': {name: after[name] for name in added}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--dist', required=True)
    parser.add_argument('--package', required=True)
    parser.add_argument('--receipt', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    result = compose(args.dist, args.package, json.loads(Path(args.receipt).read_text()))
    Path(args.output).write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('existing', 'additions')}))
