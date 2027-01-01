from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKUP_SCRIPT = ROOT_DIR / "backup" / "backup.sh"


def _install_fake_command(directory: Path, name: str, content: str) -> None:
    command = directory / name
    command.write_text(f"#!/bin/sh\nset -eu\n{content}\n", encoding="utf-8")
    command.chmod(0o755)


def test_backup_compresses_encrypts_and_uploads_to_s3(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uploaded = tmp_path / "uploaded"
    aws_args = tmp_path / "aws-args"
    _install_fake_command(bin_dir, "pg_dump", 'printf "custom-format-dump"')
    _install_fake_command(
        bin_dir,
        "age",
        'while [ "$#" -gt 0 ]; do if [ "$1" = "--output" ]; then output=$2; shift 2; else shift; fi; done\n'
        'printf "encrypted:" > "$output"\ncat >> "$output"',
    )
    _install_fake_command(
        bin_dir,
        "aws",
        'printf "%s\\n" "$@" > "$AWS_ARGS_FILE"\n'
        'for arg do case "$arg" in s3://*) destination=$arg ;; esac; done\n'
        'for arg do if [ -f "$arg" ]; then source=$arg; fi; done\n'
        'cp "$source" "$AWS_UPLOADED_FILE"\nprintf "%s\\n" "$destination" >> "$AWS_ARGS_FILE"',
    )
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}:{env['PATH']}",
            "BACKUP_S3_BUCKET": "offsite-backups",
            "BACKUP_S3_PREFIX": "production/postgres",
            "BACKUP_AGE_RECIPIENT": "age1testrecipient",
            "TMPDIR": str(tmp_path),
            "AWS_ARGS_FILE": str(aws_args),
            "AWS_UPLOADED_FILE": str(uploaded),
        }
    )

    result = subprocess.run(
        ["/bin/bash", str(BACKUP_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert uploaded.read_bytes() == b"encrypted:custom-format-dump"
    assert re.search(
        r"s3://offsite-backups/production/postgres/task_scheduler-\d{8}T\d{6}Z\.dump\.age",
        aws_args.read_text(encoding="utf-8"),
    )
    assert "Uploaded encrypted PostgreSQL backup" in result.stdout
    assert not list(tmp_path.glob("postgres-backup.*"))


def test_backup_requires_encryption_recipient_before_dumping(tmp_path: Path) -> None:
    result = subprocess.run(
        ["/bin/bash", str(BACKUP_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "BACKUP_S3_BUCKET": "offsite-backups", "BACKUP_AGE_RECIPIENT": ""},
    )

    assert result.returncode != 0
    assert "BACKUP_AGE_RECIPIENT must be set" in result.stderr


def test_backup_does_not_upload_when_dump_fails(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    aws_called = tmp_path / "aws-called"
    _install_fake_command(bin_dir, "pg_dump", 'printf "partial-dump"\nexit 2')
    _install_fake_command(bin_dir, "age", 'cat >/dev/null')
    _install_fake_command(bin_dir, "aws", 'touch "$AWS_CALLED"')
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}:{env['PATH']}",
            "BACKUP_S3_BUCKET": "offsite-backups",
            "BACKUP_AGE_RECIPIENT": "age1testrecipient",
            "TMPDIR": str(tmp_path),
            "AWS_CALLED": str(aws_called),
        }
    )

    result = subprocess.run(
        ["/bin/bash", str(BACKUP_SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 2
    assert not aws_called.exists()
    assert not list(tmp_path.glob("postgres-backup.*"))
