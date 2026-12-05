# IvorySQL #3327: Windows pg_bulkload acceptance test

Scope: one buffered CSV import into a disposable local IvorySQL database.
This is not a PG19 port, a benchmark, or a test of the DIRECT writer.

## Baseline

- Extension: `ossc-db/pg_bulkload` tag `VERSION3_1_23`, commit
  `7e12cbee7afabf3a0fbdf12d62d6989e294d160e`. In `lib/pg_btree.c` the
  version dispatch explicitly rejects `PG_VERSION_NUM >= 190000`.
- The Windows reference from #3326, `jiabin777on-hue/IvorySQL` at
  `947b50e1615637fd800e4c559a6378f0b6781925`, identifies itself as
  PG 19beta1 in `configure.ac`. Do not bypass the guard by selecting the
  PG18 index implementation.
- First Windows build candidate: `IvorySQL/IvorySQL` at
  `b9bcebb6fa0edd256b80d264d2f3ebf9630e9aa4` (`IVORY_REL_5_STABLE`, PG 18.7).
  Major-version alignment is not evidence that this revision builds on
  Windows. The extension's legacy `msvc/lib.2010.vcxproj` also omits
  `binary.c`, `writer.c` and `writer_binary.c` listed in `lib/Makefile`.

## Run

The fork workflow is `.github/workflows/verify-windows-bulkload-3327.yml`.
It expects `build_windows.py`, `verify_import.py` and `test_verify_import.py`
under `tools/pg_bulkload/windows` in the fork. It builds the tested fork commit
(the PG18 baseline with the Win32 libpq semaphore and Oracle scanner
import fixes) and the pinned extension with MSVC. `pg18-msvc.patch` is
applied to a temporary copy of the extension for the PG18 build. It then
starts a loopback-only test cluster, creates the extension and
runs the check below. Build failures must not be reported as import results.
The workflow only triggers for pushes to `verify/windows-bulkload-3327`.

For a local source-list check without a compiler or database:

```powershell
python build_windows.py vendor/pg_bulkload --check-sources
```

Use Python 3.10+ and a disposable local database on the PG port. Install a
matching `pg_bulkload.exe`, server DLL and extension files first; run
`CREATE EXTENSION pg_bulkload` in that database. The database user must
have permission to run the loader and create a table in `public`. Give
the local server service account read/write access to the parent of the
new evidence directory. Use a fresh directory name for each attempt.

```powershell
python -m unittest discover -v
python verify_import.py --bin-dir C:\ivory\bin --database bulkload_test --port 55432 --evidence-dir .\evidence-01
```

The first command tests the evidence checker only. The second requires the
real executables and a running server. It creates a uniquely named table
and drops it on exit. It retains the CSV, client output, server log and
rejected row in the evidence directory (`table.csv` after querying).
The server log here means the loader's per-import `load.log`.

Pass criteria: the CLI returns `3` (finished with rejects), the table contains
both valid records including the one after the malformed integer, and the
bad file contains only the original rejected record. The loader log must
report two loaded, one parse error, zero skipped, zero duplicate errors and
zero replacements. A passing checker unit test is not a Windows integration result.
