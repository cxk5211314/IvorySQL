param(
    [Parameter(Mandatory)] [string] $Prefix,
    [Parameter(Mandatory)] [string] $Source
)
$ErrorActionPreference = 'Stop'
$config = Join-Path $Prefix 'bin/pg_config.exe'
function Get-Config([string] $option) {
    $value = & $config $option
    if ($LASTEXITCODE -or -not $value) { throw "pg_config failed: $option" }
    return $value
}
$server = Get-Config '--includedir-server'
$include = Get-Config '--includedir'
$lib = Get-Config '--libdir'
$modules = Get-Config '--pkglibdir'
$definitions = Join-Path (Get-Config '--sharedir') 'extension'
$original = Get-Content -Raw -LiteralPath (Join-Path $Source 'pg_show_plans.c')
$prototype = '(?m)^Datum pg_show_plans\(PG_FUNCTION_ARGS\);\r?$'
if ([regex]::Matches($original, $prototype).Count -ne 1) {
    throw 'Expected the non-exported prototype from pg_show_plans 2.1.8'
}
$output = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $output | Out-Null
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
Push-Location $output
try {
    [IO.File]::WriteAllText("$output/pg_show_plans.c", ($original -replace $prototype, ''))
    & cl /nologo /c /O2 /MD /utf-8 /std:c11 /DWIN32 /DWINDOWS /D__WINDOWS__ /D__WIN32__ `
        /D_CRT_SECURE_NO_DEPRECATE /D_CRT_NONSTDC_NO_DEPRECATE "/I$sourcePath" `
        "/I$server/port/win32_msvc" "/I$server/port/win32" "/I$server" "/I$include" pg_show_plans.c
    if ($LASTEXITCODE) { throw "cl failed: $LASTEXITCODE" }
    & link.exe /nologo /DLL /OUT:pg_show_plans.dll pg_show_plans.obj "$lib/postgres.lib"
    if ($LASTEXITCODE) { throw "link failed: $LASTEXITCODE" }
    Copy-Item -LiteralPath pg_show_plans.dll -Destination $modules
    Copy-Item -LiteralPath "$sourcePath/pg_show_plans.control" -Destination $definitions
    Get-ChildItem -LiteralPath $sourcePath -Filter 'pg_show_plans--*.sql' -File |
        Copy-Item -Destination $definitions
} finally {
    Pop-Location
}
