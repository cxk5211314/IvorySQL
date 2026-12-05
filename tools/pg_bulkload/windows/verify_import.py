"""Exercise pg_bulkload against a disposable, local IvorySQL database."""

import argparse
import csv
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid


INPUT = b'1,"first, valid"\r\ninvalid,rejected\r\n3,after error\r\n'
EXPECTED_ROWS = [["1", "first, valid"], ["3", "after error"]]
EXPECTED_BAD = [["invalid", "rejected"]]
COUNTS = {
    "Rows skipped.": 0,
    "Rows successfully loaded.": 2,
    "Rows not loaded due to parse errors.": 1,
    "Rows not loaded due to duplicate errors.": 0,
    "Rows replaced with new rows.": 0,
}


def verify_result(returncode, table_csv, bad_csv, log):
    if returncode != 3:
        raise ValueError(f"Expected partial-success exit code 3; got {returncode}")
    for label, text, expected in (
        ("table", table_csv, EXPECTED_ROWS),
        ("bad file", bad_csv, EXPECTED_BAD),
    ):
        actual = list(csv.reader(io.StringIO(text, newline=""), strict=True))
        if actual != expected:
            raise ValueError(f"{label}: expected {expected!r}; got {actual!r}")
    for label, expected in COUNTS.items():
        matches = re.findall(r"(?m)^[ \t]*(\d+) " + re.escape(label) + r"\r?$", log)
        if matches != [str(expected)]:
            raise ValueError(f"{label} expected a single count of {expected}; got {matches}")


def run(args):
    bin_dir = args.bin_dir.resolve()
    psql = bin_dir / "psql.exe"
    loader = bin_dir / "pg_bulkload.exe"
    for executable in (psql, loader):
        if not executable.is_file():
            raise ValueError(f"Missing executable: {executable}")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", args.database):
        raise ValueError("Use a plain local test database name, not a connection string")
    connect = ["-w", "-h", "127.0.0.1", "-p", str(args.port),
               "-U", args.user, "-d", args.database]
    env = dict(os.environ, PGCLIENTENCODING="UTF8", PGCONNECT_TIMEOUT="10")

    def sql(statement):
        result = subprocess.run(
            [psql, *connect, "-XAtq", "-v", "ON_ERROR_STOP=1", "-c", statement],
            check=True, stdout=subprocess.PIPE, timeout=30, env=env,
        )
        return result.stdout.decode("utf-8")

    mode = sql("SHOW ivorysql.compatible_mode").strip()
    server = sql("SHOW server_version").strip()
    extension = sql("SELECT extversion FROM pg_extension WHERE extname='pg_bulkload'").strip()
    if extension != "3.1.23":
        raise ValueError(f"Expected installed pg_bulkload 3.1.23, got {extension!r}")
    print(f"server={server}, ivorysql.compatible_mode={mode}, pg_bulkload={extension}")
    output = args.evidence_dir.resolve()
    output.mkdir(exist_ok=False)
    (output / "input.csv").write_bytes(INPUT)
    table = "public.bulkload_check_" + uuid.uuid4().hex
    sql(f"CREATE TABLE {table} (id integer PRIMARY KEY, note text NOT NULL)")
    try:
        command = [loader, *connect, "-i", "input.csv", "-O", table,
                   "-P", "bad.csv", "-l", "load.log", "-u", "duplicates.csv",
                   "-o", "TYPE=CSV", "-o", "WRITER=BUFFERED", "-o", "PARSE_ERRORS=2"]
        with (output / "client.log").open("wb") as client_log:
            result = subprocess.run(command, cwd=output, stdout=client_log,
                                    stderr=subprocess.STDOUT, timeout=120, env=env)
        if result.returncode != 3:
            raise ValueError(f"pg_bulkload exited {result.returncode}; see {output / 'client.log'}")
        rows = sql(f"COPY (SELECT id, note FROM {table} ORDER BY id) TO STDOUT WITH (FORMAT CSV)")
        (output / "table.csv").write_text(rows, encoding="utf-8", newline="")
        verify_result(result.returncode, rows, (output / "bad.csv").read_text(encoding="ascii"),
                      (output / "load.log").read_text(encoding="ascii", errors="replace"))
    finally:
        sql(f"DROP TABLE {table}")
    print(f"PASS: 2 loaded, 1 rejected; evidence: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--database", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--user", default="postgres")
    parser.add_argument("--evidence-dir", required=True, type=Path)
    try:
        run(parser.parse_args())
    except (OSError, ValueError, csv.Error, subprocess.SubprocessError) as error:
        sys.exit(str(error))
