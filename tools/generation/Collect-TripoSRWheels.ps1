param(
    [Parameter(Mandatory)] [string]$Python,
    [Parameter(Mandatory)] [string]$Destination
)
$ErrorActionPreference = 'Stop'
# Disable pip configuration files, including machine-wide extra indexes.
$env:PIP_CONFIG_FILE = 'NUL'
& $Python -B -c "import sys,sysconfig; assert sys.version_info[:2]==(3,11) and sysconfig.get_platform()=='win-amd64'"
if ($LASTEXITCODE) { throw 'Use CPython 3.11 Windows x64.' }
New-Item -ItemType Directory -Path $Destination -Force | Out-Null
$requirements = Join-Path $PSScriptRoot 'triposr-win311.in'
$report = Join-Path $Destination 'sources.json'
$common = @('--index-url','https://pypi.org/simple','--only-binary',':all:','--no-binary','antlr4-python3-runtime','-r',$requirements)
& $Python -B -m pip --isolated --disable-pip-version-check --no-cache-dir install --dry-run --ignore-installed --report $report @common
if ($LASTEXITCODE) { throw 'Dependency resolution failed.' }
$items = (Get-Content -LiteralPath $report -Raw | ConvertFrom-Json).install
$pending = foreach ($item in $items) {
    $url = $item.download_info.url
    $origin = [uri]$url
    if ($origin.Scheme -ne 'https' -or $origin.Host -notin @('files.pythonhosted.org','download-r2.pytorch.org')) {
        throw "Unexpected package origin: $url"
    }
    $hash = $item.download_info.archive_info.hashes.sha256
    if (!$hash) {
        # The PyTorch direct URL may have no hash in the report. pip computes
        # the archive digest during download and records it in current releases.
        throw "Missing SHA-256 for $url"
    }
    $filename = [uri]::UnescapeDataString($origin.Segments[-1])
    $local = Join-Path $Destination $filename
    if ($filename.EndsWith('.whl') -and (Test-Path -LiteralPath $local -PathType Leaf)) {
        if ((Get-FileHash -LiteralPath $local -Algorithm SHA256).Hash -ne $hash) {
            throw "Existing file has a different SHA-256. Preserve it separately before retrying: $local"
        }
        continue
    }
    "$($item.metadata.name) @ $url#sha256=$hash"
}
$pinFile = Join-Path $Destination 'pending-sources.txt'
Set-Content -LiteralPath $pinFile -Value @($pending) -Encoding ascii
if ($pending) { & $Python -B -m pip --isolated --disable-pip-version-check --no-cache-dir wheel --index-url https://pypi.org/simple --no-deps -r $pinFile --wheel-dir $Destination
if ($LASTEXITCODE) { throw 'Wheel collection failed.' } }
$offlineReport = Join-Path $Destination 'offline-resolution.json'
& $Python -B -m pip --isolated --disable-pip-version-check --no-cache-dir install --dry-run --ignore-installed --report $offlineReport --no-index --only-binary ':all:' --find-links $Destination @($items | ForEach-Object { "$($_.metadata.name)==$($_.metadata.version)" })
if ($LASTEXITCODE) { throw 'Offline closure check failed.' }
(Get-Content -LiteralPath $offlineReport -Raw | ConvertFrom-Json).install | ForEach-Object {
    Get-Item -LiteralPath ([uri]$_.download_info.url).LocalPath
} | Sort-Object Name | ForEach-Object {
    [pscustomobject]@{ File=$_.Name; Bytes=$_.Length; SHA256=(Get-FileHash -LiteralPath $_.FullName).Hash }
} | Export-Csv -LiteralPath (Join-Path $Destination 'wheels.csv') -NoTypeInformation
