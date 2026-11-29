"""Encrypted offline backup and restore for an isolated CareOS Compose project."""

import argparse
import getpass
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

DUMP = "database.dump"
DOCUMENTS = "documents.tar"
MANIFEST = "manifest.json"


def run(command, **kwargs):
    return subprocess.run(command, check=True, **kwargs)


def compose(project):
    base = ["docker", "compose", "-p", project, "--env-file", ".env.rebuild",
            "-f", "compose.yaml", "-f", "compose.lan.yaml"]
    if project == "careos-rebuild-restore":
        base += ["-f", "compose.restore.yaml"]
    return base + ["--profile", "rehearsal"]


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def database(base, operation, **kwargs):
    return run(base + ["exec", "-T", "db", "sh", "-ec", operation], **kwargs)


def files(base, command, **kwargs):
    return run(base + ["run", "--rm", "--no-deps", "-T", "--entrypoint", "sh", "backend", "-ec", command], **kwargs)


def encrypted(seven, args):
    result = subprocess.run([seven, *args], capture_output=True)
    if result.returncode:
        raise RuntimeError(f"7-Zip {args[0]} failed (exit {result.returncode}). Check archive path and recovery key.")


def backup(base, stage, archive, seven, key):
    if archive.exists():
        raise FileExistsError(archive)
    services = run(base + ["ps", "--status", "running", "--services"], text=True, capture_output=True).stdout.split()
    writers = [service for service in ("frontend", "worker", "backend") if service in services]
    if writers:
        run(base + ["stop", *writers])
    try:
        with stage.joinpath(DUMP).open("wb") as target:
            database(base, 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc', stdout=target)
        with stage.joinpath(DOCUMENTS).open("wb") as target:
            files(base, "tar -C /var/lib/careos/documents -cf - .", stdout=target)
        proof = {item: digest(stage / item) for item in (DUMP, DOCUMENTS)}
        stage.joinpath(MANIFEST).write_text(json.dumps(proof), encoding="ascii")
    finally:
        if writers:
            run(base + ["up", "-d", "--wait", "--wait-timeout", "90", *writers])
    archive.parent.mkdir(parents=True, exist_ok=True)
    encrypted(seven, ["a", "-t7z", "-mhe=on", "-p" + key, str(archive), *[str(stage / n) for n in (DUMP, DOCUMENTS, MANIFEST)]])
    encrypted(seven, ["t", "-p" + key, str(archive)])
    print("Encrypted archive verified.")
    print(f"Archive SHA-256: {digest(archive)}")


def validate_tar(path):
    with tarfile.open(path) as tar:
        for item in tar:
            name = PurePosixPath(item.name)
            if name.is_absolute() or ".." in name.parts or not (item.isfile() or item.isdir()):
                raise ValueError("Unexpected path or entry type in document archive.")


def restore(base, stage, archive, seven, key):
    encrypted(seven, ["x", "-p" + key, "-o" + str(stage), str(archive), DUMP, DOCUMENTS, MANIFEST])
    proof = json.loads(stage.joinpath(MANIFEST).read_text(encoding="ascii"))
    for item in (DUMP, DOCUMENTS):
        if digest(stage / item) != proof[item]:
            raise ValueError(f"Checksum mismatch: {item}")
    validate_tar(stage / DOCUMENTS)

    active = run(base + ["ps", "--status", "running", "--services"], text=True, capture_output=True).stdout.split()
    if set(active) - {"db"}:
        raise RuntimeError("Choose a new restore project; application services are already running.")
    run(base + ["up", "-d", "--wait", "--wait-timeout", "60", "db"])
    count = database(base, '''psql -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT count(*) FROM pg_tables WHERE schemaname='public'"''',
                     text=True, capture_output=True).stdout.strip()
    if count != "0":
        raise RuntimeError("Restore target database already contains tables.")
    files(base, 'test -z "$(find /var/lib/careos/documents -mindepth 1 -print -quit)"')
    with stage.joinpath(DUMP).open("rb") as source:
        database(base, 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --exit-on-error --single-transaction', stdin=source)
    with stage.joinpath(DOCUMENTS).open("rb") as source:
        files(base, "tar -C /var/lib/careos/documents -xf -", stdin=source)
    run(base + ["up", "-d", "--wait", "--wait-timeout", "90"])
    print("Database and document archive restored to the isolated project.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("project", choices=["careos-rebuild-lan", "careos-rebuild-restore"])
    parser.add_argument("archive", type=Path)
    parser.add_argument("--key-file", type=Path)
    args = parser.parse_args()
    if args.project != {"backup": "careos-rebuild-lan", "restore": "careos-rebuild-restore"}[args.action]:
        parser.error("Use the LAN project as source and the separate restore project as target.")
    seven = shutil.which("7z") or r"C:\Program Files\7-Zip\7z.exe"
    key = args.key_file.read_text(encoding="ascii").strip() if args.key_file else getpass.getpass("Archive password: ")
    if not key:
        parser.error("Archive password must be set.")
    with TemporaryDirectory(prefix="careos-archive-") as directory:
        action = backup if args.action == "backup" else restore
        action(compose(args.project), Path(directory), args.archive.resolve(), seven, key)


if __name__ == "__main__":
    main()
