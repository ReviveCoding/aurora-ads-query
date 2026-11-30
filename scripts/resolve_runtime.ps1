# Print the immutable Docker image ID for the project launcher.
param([switch]$Prepare)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$release = Get-Content -Raw (Join-Path $root 'verification/local-runtime.json') | ConvertFrom-Json
$archive = Join-Path $root $release.archive
$builds = Join-Path $root 'runs/runtime-builds'

function ImageId {
    # Windows PowerShell 5 redirects native stderr through its error stream.
    $ErrorActionPreference = 'Continue'
    $id = docker image inspect --format '{{.Id}}' $release.tag 2>$null
    if ($LASTEXITCODE -eq 0) {
        if ($id -cnotmatch '^sha256:[0-9a-f]{64}$') { throw 'Invalid image ID' }
        return $id
    }
}
function LocalReceipt($id) {
    Join-Path $builds ($id.Substring(7) + '.iid')
}

$id = ImageId
if ($id) {
    if ($id -cne $release.docker_image_id) {
        $receipt = LocalReceipt $id
        if (!(Test-Path -LiteralPath $receipt -PathType Leaf) -or
            (Get-Content -Raw -LiteralPath $receipt).Trim() -cne $id) {
            throw 'Tagged image differs from the release and has no matching local build receipt'
        }
    }
} elseif (!$Prepare) {
    throw 'Project image unavailable. Start the project launcher to prepare it.'
} elseif (Test-Path -LiteralPath $archive -PathType Leaf) {
    # Keep the verified file read-locked through docker load.
    $stream = [IO.File]::Open($archive, 'Open', 'Read', 'Read')
    try {
        if ((Get-FileHash -Algorithm SHA256 -InputStream $stream).Hash -ne $release.sha256) {
            throw 'Offline archive SHA-256 mismatch'
        }
        docker image load --input $archive | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'Docker image load failed' }
        $id = ImageId
        if ($id -cne $release.docker_image_id) { throw 'Loaded image ID mismatch' }
    } finally { $stream.Dispose() }
} else {
    $null = [IO.Directory]::CreateDirectory($builds)
    $temporary = Join-Path $builds (([guid]::NewGuid()).ToString() + '.tmp')
    docker build --iidfile $temporary --tag $release.tag (Join-Path $root 'runtime') | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'Docker build failed' }
    $id = ImageId
    if (!$id -or (Get-Content -Raw $temporary).Trim() -cne $id) { throw 'Built image ID mismatch' }
    $receipt = LocalReceipt $id
    try { [IO.File]::Move($temporary, $receipt) }
    catch [IO.IOException] {
        if (!(Test-Path $receipt) -or (Get-Content -Raw $receipt).Trim() -cne $id) { throw }
        [IO.File]::Delete($temporary)
    }
}
Write-Output $id
