"""Build the pinned pg_bulkload release in an x64 MSVC developer shell."""

import argparse
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


VERSION = "3.1.23"
PATCH = Path(__file__).resolve().with_name("pg18-msvc.patch")


def prepare(root, dest):
    shutil.copytree(root, dest, ignore=shutil.ignore_patterns(".git"))
    subprocess.run(["git", "apply", "--ignore-space-change", PATCH], cwd=dest, check=True)
    return dest


def sources(root, component):
    directory = root / component
    makefile = (directory / "Makefile").read_text(encoding="ascii").replace("\\\n", " ")
    assignment = re.search(r"(?m)^SRCS\s*=\s*(.+)$", makefile)
    if not assignment:
        raise ValueError(f"No SRCS in {directory / 'Makefile'}")
    names = assignment[1].split()
    if component == "lib":
        names.append("pgut/pgut-pthread.c")
    files = [directory / name for name in names]
    for file in files:
        if file.suffix != ".c" or not file.is_file():
            raise ValueError(f"Unsupported or missing source: {file}")
    return files


def build(root, prefix):
    config = prefix / "bin" / "pg_config.exe"

    def pgdir(option):
        return Path(subprocess.check_output([config, "--" + option], text=True).strip())

    server = pgdir("includedir-server")
    header = (server / "pg_config.h").read_text(encoding="utf-8")
    if not re.search(r"(?m)^#define PG_VERSION_NUM 18\d{4}\s*$", header):
        raise ValueError("This build requires the installed PG18 server headers")
    include = pgdir("includedir")
    libdir = pgdir("libdir")
    modules = pgdir("pkglibdir")
    definitions = pgdir("sharedir") / "extension"
    cli = pgdir("bindir")
    includes = [server / "port/win32_msvc", server / "port/win32",
                server, include, server.parent / "internal"]
    flags = ["/nologo", "/c", "/O2", "/MD", "/utf-8", "/std:c11", "/DWIN32", "/DWINDOWS",
             "/D__WINDOWS__", "/D__WIN32__", "/D_CRT_SECURE_NO_WARNINGS",
             *(f"/I{path}" for path in includes)]
    with TemporaryDirectory() as temp:
        scratch = Path(temp)
        root = prepare(root, scratch / "extension")
        flags.insert(1, f"/I{root / 'include'}")
        failures = []
        for component, target, extra in (
            ("lib", "pg_bulkload.dll", ["/DLL", "postgres.lib", "/EXPORT:Pg_magic_func",
                                        "/EXPORT:pg_bulkload", "/EXPORT:pg_finfo_pg_bulkload"]),
            ("bin", "pg_bulkload.exe", ["libpgcommon.a", "libpgport.a"]),
        ):
            objects = []
            for file in sources(root, component):
                obj = scratch / (component + "_" + file.stem + ".obj")
                result = subprocess.run(["cl.exe", *flags, f"/Fo{obj}", file], cwd=scratch)
                if result.returncode:
                    failures.append(file.relative_to(root).as_posix())
                else:
                    objects.append(obj)
            if len(objects) != len(sources(root, component)):
                continue
            result = subprocess.run(["link.exe", "/NOLOGO", f"/OUT:{target}", *objects, *extra,
                            f"/LIBPATH:{libdir}", "libpq.lib", "advapi32.lib", "ws2_32.lib",
                            "bcrypt.lib", "shell32.lib", "secur32.lib", "user32.lib"],
                           cwd=scratch)
            if result.returncode:
                failures.append(target)
        if failures:
            raise SystemExit("Build failed: " + ", ".join(failures))
        for template, name in (("pg_bulkload.control.in", "pg_bulkload.control"),
                               ("pg_bulkload.sql.in", f"pg_bulkload--{VERSION}.sql")):
            text = (root / "lib" / template).read_text(encoding="ascii")
            (definitions / name).write_text(text.replace("BULKLOAD_VERSION", VERSION)
                                            .replace("MODULE_PATHNAME", "$libdir/pg_bulkload"),
                                            encoding="ascii")
        shutil.copy2(scratch / "pg_bulkload.dll", modules)
        shutil.copy2(scratch / "pg_bulkload.exe", cli)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--prefix", type=Path)
    parser.add_argument("--check-sources", action="store_true")
    args = parser.parse_args()
    root = args.source.resolve()
    if f'#define PG_BULKLOAD_VERSION "{VERSION}"' not in (
        root / "include/common.h"
    ).read_text(encoding="ascii").splitlines():
        parser.error(f"Expected pg_bulkload {VERSION}")
    if args.check_sources:
        for group in ("lib", "bin"):
            print(f"{group}: {len(sources(root, group))} source files")
    elif args.prefix:
        build(root, args.prefix.resolve())
    else:
        parser.error("Specify --prefix for a build or --check-sources for a preflight")
