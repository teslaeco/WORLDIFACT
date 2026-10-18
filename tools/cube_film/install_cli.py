"""Install one hash-pinned official Runpod CLI in the disposable CI runner."""
import hashlib
import os
from pathlib import Path
import urllib.request

URL = 'https://github.com/runpod/runpodctl/releases/download/v3.0.1/runpodctl-linux-amd64'
SHA256 = 'b66d11eca8cacbf18a2de6943c6e18a79ffbdc8a3c30aa13a49dc6cfc15d4239'


def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('CI_RUNNER_REQUIRED')
    target = Path(os.environ['RUNNER_TEMP']) / 'cube-film-cli'
    target.mkdir(mode=0o700, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=60) as response:
        data = response.read(20_000_001)
    if len(data) > 20_000_000 or hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit('RUNPOD_CLI_HASH_REFUSED')
    binary = target / 'runpodctl'
    binary.write_bytes(data)
    binary.chmod(0o700)
    with open(os.environ['GITHUB_ENV'], 'a') as env_file:
        env_file.write(f'CUBE_FILM_RUNPODCTL={binary}\n')
    print('CUBE_FILM_OFFICIAL_CLI_3_0_1_HASH_VERIFIED')


if __name__ == '__main__':
    main()
