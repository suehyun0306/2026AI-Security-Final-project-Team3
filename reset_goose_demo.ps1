$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$auditRoot = Join-Path $projectRoot 'artifacts\nhi'
foreach ($name in @('goose_direct_receipts.jsonl', 'goose_gated_receipts.jsonl')) {
    $target = Join-Path $auditRoot $name
    if (Test-Path -LiteralPath $target -PathType Leaf) {
        Remove-Item -LiteralPath $target -Force
    }
}
Write-Host 'Cleared only the two generated Goose demo receipt files.'
