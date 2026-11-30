# Run with Windows PowerShell or pwsh. No Docker daemon is used.
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot '../scripts/resolve_runtime.ps1'
$root = New-Item -Type Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid()))
try {
    $null = New-Item -Type Directory "$root/scripts", "$root/verification", "$root/runtime"
    Copy-Item $scriptPath "$root/scripts/resolve_runtime.ps1"
    $archive = "$root/runtime/test.tar"
    [IO.File]::WriteAllText($archive, 'test archive')
    $expected = 'sha256:' + ('a' * 64)
    $rebuilt = 'sha256:' + ('b' * 64)
    @{tag='g4-test'; docker_image_id=$expected; archive='runtime/test.tar';
      sha256=(Get-FileHash $archive).Hash} | ConvertTo-Json | Set-Content "$root/verification/local-runtime.json"
    $global:fakeImage = ''
    $global:loadedId = $expected
    $global:calls = @()
    function docker {
        $global:LASTEXITCODE = 0
        $global:calls += ($args -join ' ')
        switch ($args[0]) {
            'image' {
                if ($args[1] -eq 'inspect') {
                    if ($global:fakeImage) { $global:fakeImage } else { $global:LASTEXITCODE = 1 }
                } else { $global:fakeImage = $global:loadedId }
            }
            'build' {
                $global:fakeImage = $rebuilt
                [IO.File]::WriteAllText($args[[array]::IndexOf($args, '--iidfile') + 1], $rebuilt)
            }
        }
    }
    function resolve { & "$root/scripts/resolve_runtime.ps1" -Prepare }
    function mustFail { try { resolve | Out-Null } catch { return }; throw 'expected failure' }
    if ((resolve) -ne $expected) { throw 'archive' }
    $global:fakeImage = $rebuilt
    mustFail
    $global:fakeImage = ''
    $global:loadedId = $rebuilt
    mustFail
    $global:fakeImage = ''
    [IO.File]::AppendAllText($archive, 'changed')
    $global:calls = @()
    mustFail
    if ($global:calls -match '^image load') { throw 'loaded changed archive' }
    Remove-Item $archive
    if ((resolve) -ne $rebuilt -or (resolve) -ne $rebuilt) { throw 'local build receipt' }
    'Runtime identity tests passed'
} finally {
    Remove-Item -Recurse -Force $root.FullName
}
