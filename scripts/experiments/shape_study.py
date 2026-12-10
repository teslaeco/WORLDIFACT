"""One host-local queue for the two fixed lighthouse Shap-E CPU inputs."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "public/experiments/lighthouse"
FILES = {"text": "prompt.txt", "image": "reference.png"}
RESULTS = ("model.glb", "receipt.json", "texture.png")
PROCFS = sys.platform.startswith("linux") and Path("/proc/self/stat").is_file()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    pending = path.with_suffix(".pending")
    pending.write_text(json.dumps(value) + "\n")
    pending.replace(path)


@contextlib.contextmanager
def lock(path):
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield stream


def process_stat(pid):
    # Field 2 (comm) is parenthesized and may contain spaces and closing parentheses.
    fields = Path("/proc", str(pid), "stat").read_bytes().rsplit(b")", 1)[1].split()
    return fields[0], int(fields[19])  # state and start time in ticks since boot


def live_worker(job):
    try:
        os.kill(job["pid"], 0)
        if not PROCFS:
            return True
        state, start = process_stat(job["pid"])
        if state in (b"Z", b"X", b"x") or job.get("pid_start", start) != start:
            return False
        # Older records have only the PID. The worker's full invocation identifies its job.
        args = Path("/proc", str(job["pid"]), "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        return (len(args) == 6 and os.path.realpath(args[1]) == os.fsencode(Path(__file__).resolve())
                and args[2:] == [b"work", os.fsencode(job["mode"]), b"--id", os.fsencode(job["id"])])
    except (ProcessLookupError, FileNotFoundError):
        return False
    except PermissionError:
        # The process still exists. Do not start a duplicate if its details are inaccessible.
        return True


def public_job(job):
    return {key: job[key] for key in ("mode", "id", "state", "sha256") if key in job}


def current(folder, mode):
    published = BASE / "shap-e" / mode / "job.json"
    if published.is_file():
        return json.loads(published.read_text())
    path = folder / (mode + ".json")
    if not path.exists():
        return {"mode": mode, "state": "idle"}
    job = json.loads(path.read_text())
    if job["state"] in ("running", "queued") and not live_worker(job):
        job["state"] = "error"
        write_json(path, job)
    return public_job(job)


def submit(folder, mode, retry_id):
    path = folder / (mode + ".json")
    with lock(folder / "queue.lock"):
        job = current(folder, mode)
        if job["state"] != "idle" and not (job["state"] == "error" and job["id"] == retry_id):
            return job
        job = {"mode": mode, "id": "shap-e-" + mode + "-" + uuid.uuid4().hex, "state": "queued"}
        with (folder / (job["id"] + ".log")).open("xb") as log:
            process = subprocess.Popen([sys.executable, __file__, "work", mode, "--id", job["id"]],
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                       start_new_session=True)
        record = {**job, "pid": process.pid}
        if PROCFS:
            with contextlib.suppress(ProcessLookupError, FileNotFoundError, PermissionError):
                record["pid_start"] = process_stat(process.pid)[1]
        write_json(path, record)
        return job


def publish(mode, job, generated, input_hash):
    model = generated / "model.glb"
    with model.open("rb") as stream:
        header = stream.read(12)
    if header != struct.pack("<4sII", b"glTF", 2, model.stat().st_size):
        raise ValueError("Incomplete GLB")
    with (generated / "texture.png").open("rb") as stream:
        if stream.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Missing PNG texture")
    receipt = json.loads((generated / "receipt.json").read_text())
    if (receipt.get("job_id"), receipt.get("mode"), receipt.get("input_sha256")) != (job["id"], mode, input_hash):
        raise ValueError("Receipt does not match the submitted job and input")
    parent = BASE / "shap-e"
    parent.mkdir(exist_ok=True)
    digests = {name: sha(generated / name) for name in RESULTS}
    if receipt.get("glb_sha256") != digests["model.glb"] or receipt.get("texture_sha256") != digests["texture.png"]:
        raise ValueError("Artifact bytes differ from the run receipt")
    job = {**job, "state": "completed", "sha256": digests}
    with tempfile.TemporaryDirectory(dir=parent, prefix=".publish-") as stage:
        result = Path(stage) / "artifacts"
        result.mkdir()
        for name in RESULTS:
            shutil.copyfile(generated / name, result / name)
        write_json(result / "job.json", job)
        result.rename(parent / mode)
    return job


def work(folder, mode, job_id):
    path = folder / (mode + ".json")
    # Synchronize with submission, then serialize heavy work across both modes
    # and all Vite processes attached to this study.
    with lock(folder / "queue.lock"):
        job = json.loads(path.read_text())
        if job["id"] != job_id or job["pid"] != os.getpid():
            raise ValueError("Worker is not the selected job")
    with lock(folder / "compute.lock") as capacity:
        job["state"] = "running"
        with lock(folder / "queue.lock"):
            write_json(path, job)
        try:
            source = BASE / "inputs" / FILES[mode]
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                # Bind the job to this snapshot even if someone edits the reference workspace.
                original = Path(temp) / FILES[mode]
                shutil.copyfile(source, original)
                output = Path(temp) / "result"
                subprocess.run([sys.executable, str(ROOT / "scripts/experiments/shap_e_cpu.py"),
                                "--mode", mode, "--input", str(original), "--output", str(output)],
                               cwd=ROOT, check=True, pass_fds=(capacity.fileno(),),
                               env={**os.environ, "STUDIO_SHAPE_JOB_ID": job_id})
                job = publish(mode, public_job(job), output, sha(original))
        except Exception:
            job["state"] = "error"
            with lock(folder / "queue.lock"):
                write_json(path, job)
            raise
        with lock(folder / "queue.lock"):
            write_json(path, job)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status", "submit", "work"])
    parser.add_argument("mode", choices=FILES, nargs="?")
    parser.add_argument("--id", default="")
    args = parser.parse_args()
    base = Path(os.environ["WF_SHAPE_WORKSPACE"]).resolve(strict=True)
    key = hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:16]
    folder = base / ("lighthouse-queue-" + key)
    folder.mkdir(exist_ok=True)
    if args.command == "status":
        with lock(folder / "queue.lock"):
            print(json.dumps({mode: current(folder, mode) for mode in FILES}))
    elif not args.mode:
        parser.error("Choose a study mode")
    elif args.command == "submit":
        print(json.dumps(submit(folder, args.mode, args.id)))
    else:
        work(folder, args.mode, args.id)


if __name__ == "__main__":
    main()
