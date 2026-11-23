$ErrorActionPreference = 'Stop'
$target = Join-Path $env:OneDrive 'Documentos\LIFE-Offsite-Backups'
if (-not (Test-Path $env:OneDrive)) { throw 'OneDrive folder unavailable' }
New-Item -ItemType Directory -Force -Path $target | Out-Null
$raw = & ssh -o BatchMode=yes -o ConnectTimeout=15 upexflow-vps 'ls -1 /root/life-mcp-backups/offsite-packages'
if ($LASTEXITCODE -ne 0) { throw 'Could not reach VPS backup artifacts' }
$files = @($raw | Where-Object { $_ -match '^LIFE-DB-ENCRYPTED-[0-9]{8}T[0-9]{6}Z\.tar$' })
if ($files.Count -eq 0) { throw 'No encrypted VPS backup available' }
$verified = 0
foreach ($file in $files) {
  $dest = Join-Path $target $file
  $hashDest = "$dest.sha256"
  if (-not (Test-Path -LiteralPath $dest)) {
    $stage = "$dest.part"
    & scp -q -o BatchMode=yes -o ConnectTimeout=15 ("upexflow-vps:/root/life-mcp-backups/offsite-packages/" + $file) $stage
    if ($LASTEXITCODE -ne 0) { throw "SCP failed: $file" }
    Move-Item -Force -LiteralPath $stage -Destination $dest
  }
  if (-not (Test-Path -LiteralPath $hashDest)) {
    & scp -q -o BatchMode=yes -o ConnectTimeout=15 ("upexflow-vps:/root/life-mcp-backups/offsite-packages/" + $file + ".sha256") $hashDest
    if ($LASTEXITCODE -ne 0) { throw "SCP digest failed: $file" }
  }
  $expected = (Get-Content -LiteralPath $hashDest -Raw).Trim()
  if ($expected -notmatch '^[a-f0-9]{64}$') { throw "Invalid checksum file: $file" }
  $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $dest).Hash.ToLowerInvariant()
  if ($actual -ne $expected) { throw "Checksum mismatch: $file" }
  $verified++
}
$stamp = (Get-Date).ToUniversalTime().ToString('o')
$summary = ('date_utc=' + $stamp + [Environment]::NewLine + 'status=VERIFIED_LOCAL_CIPHERTEXT' + [Environment]::NewLine + 'packages=' + $verified)
[System.IO.File]::WriteAllText((Join-Path $target 'LIFE-OFFSITE-STATUS.txt'), $summary)
Write-Output "LIFE_OFFSITE_PULL_VERIFIED count=$verified destination=$target"
