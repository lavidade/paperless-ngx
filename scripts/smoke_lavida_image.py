"""Run the actual candidate in an ephemeral, internal-only Docker network."""
# ruff: noqa: INP001, T201

import json
import os
import re
import secrets
import subprocess
import time


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def main():
    image = os.environ["CANDIDATE_IMAGE"]
    revision = os.environ["EXPECTED_REVISION"]
    version = os.environ["EXPECTED_VERSION"]
    if not re.fullmatch(r"ghcr.io/lavidade/paperless-ngx@sha256:[a-f0-9]{64}", image):
        msg = "An immutable candidate index digest is required"
        raise ValueError(msg)
    prefix = "lavida-smoke-" + secrets.token_hex(4)
    password = secrets.token_hex(24)
    containers = []
    docker("pull", image)
    inspection = json.loads(docker("image", "inspect", image))[0]
    labels = inspection["Config"]["Labels"]
    assert labels["org.opencontainers.image.revision"] == revision
    assert labels["org.opencontainers.image.version"] == version
    docker("network", "create", "--internal", prefix)
    try:
        for suffix, dependency, env in [
            (
                "db",
                "postgres:17",
                [
                    "POSTGRES_DB=smoke",
                    "POSTGRES_USER=smoke",
                    "POSTGRES_PASSWORD=" + password,
                ],
            ),
            ("redis", "redis:7", []),
        ]:
            name = prefix + "-" + suffix
            containers.append(name)
            args = ["run", "-d", "--name", name, "--network", prefix]
            for value in env:
                args.extend(["-e", value])
            docker(*args, dependency)
        for _ in range(60):
            ready = subprocess.run(
                ["docker", "exec", prefix + "-db", "pg_isready", "-U", "smoke"],
                capture_output=True,
            )
            if ready.returncode == 0:
                break
            time.sleep(2)
        else:
            msg = "PostgreSQL did not become ready"
            raise RuntimeError(msg)
        app = prefix + "-app"
        containers.append(app)
        env = {
            "PAPERLESS_DBHOST": prefix + "-db",
            "PAPERLESS_DBNAME": "smoke",
            "PAPERLESS_DBUSER": "smoke",
            "PAPERLESS_DBPASS": password,
            "PAPERLESS_REDIS": "redis://" + prefix + "-redis:6379",
            "PAPERLESS_SECRET_KEY": secrets.token_hex(32),
            "PAPERLESS_ADMIN_USER": "smoke",
            "PAPERLESS_ADMIN_PASSWORD": password,
            "PAPERLESS_TASK_WORKERS": "1",
            "PAPERLESS_THREADS_PER_WORKER": "1",
            "PAPERLESS_WEBSERVER_WORKERS": "1",
            "PAPERLESS_OCR_LANGUAGE": "eng",
            "PAPERLESS_ALLOWED_HOSTS": "localhost,testserver",
            "PAPERLESS_TIME_ZONE": "Europe/Berlin",
        }
        args = ["run", "-d", "--name", app, "--network", prefix]
        for key, value in env.items():
            args.extend(["-e", key + "=" + value])
        docker(*args, image)
        for _ in range(120):
            status = json.loads(docker("inspect", app))[0]["State"]
            if status.get("Health", {}).get("Status") == "healthy":
                break
            if not status["Running"]:
                msg = "Candidate stopped during startup"
                raise RuntimeError(msg)
            time.sleep(5)
        else:
            msg = "Candidate health check timed out"
            raise RuntimeError(msg)
        code = """import django; django.setup()
from paperless.version import __full_version_str__
from documents.models import Document
from documents.serialisers import DocumentSerializer
from django.db import connection
from django.db.migrations.loader import MigrationLoader
assert __full_version_str__ == EXPECTED
assert not MigrationLoader(connection).detect_conflicts()
a = Document.objects.create(title="Synthetic A", checksum="a"*64, archive_serial_number=42)
b = Document.objects.create(title="Synthetic B", checksum="b"*64)
s = DocumentSerializer(b, data={"archive_serial_number":42}, partial=True)
assert s.is_valid(), s.errors
s.save()
assert Document.objects.filter(archive_serial_number=42).count() == 2
print("IMAGE_SMOKE_PASS version=" + __full_version_str__ + " fresh_pg17_migrations duplicate_asn_full_serializer")
""".replace("EXPECTED", repr(version.split("-lavida.")[0]))
        print(docker("exec", app, "python3", "manage.py", "shell", "-c", code))
        print(
            "Candidate startup, HTTP health, version, revision and fresh PostgreSQL/shared-ASN smoke passed.",
        )
    finally:
        for name in reversed(containers):
            subprocess.run(
                ["docker", "rm", "-fv", name],
                check=False,
                capture_output=True,
            )
        subprocess.run(
            ["docker", "network", "rm", prefix],
            check=False,
            capture_output=True,
        )


if __name__ == "__main__":
    main()
