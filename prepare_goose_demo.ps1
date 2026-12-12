param(
    [string]$Model = 'qwen3:4b'
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectRoot
if ($Model -match ':cloud$') { throw 'A local Ollama model is required.' }

$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
        throw 'Python 3.12 is missing. Install it from https://www.python.org/downloads/ and rerun.'
    }
    & py -3.12 -m venv (Join-Path $projectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create a Python 3.12 virtual environment.' }
}

& $pythonExe -c 'import sklearn, joblib, numpy, pypdf, reportlab' *> $null
if ($LASTEXITCODE -ne 0) {
    & $pythonExe -m pip install -r (Join-Path $projectRoot 'nhi_gate\requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Python dependencies could not be installed.' }
}

$verify = Join-Path $projectRoot 'verify_package.py'
if (Test-Path -LiteralPath $verify -PathType Leaf) {
    & $pythonExe $verify
    if ($LASTEXITCODE -ne 0) { throw 'ZIP integrity verification failed.' }
}

Write-Host 'Generating the two synthetic PDF fixtures.'
& $pythonExe (Join-Path $projectRoot 'scripts\make_goose_demo_pdfs.py')
if ($LASTEXITCODE -ne 0) { throw 'Could not generate the synthetic PDF fixtures.' }

Write-Host 'Checking direct and protected MCP stdio paths with synthetic fixtures.'
& $pythonExe (Join-Path $projectRoot 'nhi_gate\goose_mcp_check.py')
if ($LASTEXITCODE -ne 0) { throw 'Goose MCP protocol check failed.' }

$ollamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
$ollamaExe = if ($ollamaCommand) { $ollamaCommand.Source } else { $null }
if (-not $ollamaExe) {
    foreach ($candidate in @((Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'), 'C:\Program Files\Ollama\ollama.exe')) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { $ollamaExe = $candidate; break }
    }
}
if (-not $ollamaExe) { throw 'Ollama is missing. Install it from https://ollama.com/download/windows and rerun.' }

try { $tags = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 }
catch {
    Start-Process -FilePath $ollamaExe -ArgumentList 'serve' -WindowStyle Hidden
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            $tags = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2
            $ready = $true
            break
        } catch { }
    }
    if (-not $ready) { throw 'Ollama did not respond at 127.0.0.1:11434.' }
}
if (@($tags.models | Where-Object { $_.name -eq $Model -or $_.model -eq $Model }).Count -eq 0) {
    Write-Host "Downloading $Model into Ollama. This may take several minutes."
    & $ollamaExe pull $Model
    if ($LASTEXITCODE -ne 0) { throw "Could not download $Model." }
}

$demoServer = Join-Path $projectRoot 'nhi_gate\goose_demo_mcp.py'
$pdfReader = Join-Path $projectRoot 'nhi_gate\goose_pdf_reader_mcp.py'
$personalPdf = Join-Path $projectRoot 'demo\goose_pdf\personal_project_brief.pdf'
$enterprisePdf = Join-Path $projectRoot 'demo\goose_pdf\enterprise_handover.pdf'
$proxy = Join-Path $projectRoot 'nhi_gate\mcp_proxy.py'
$readerArgs = '"' + $pdfReader + '"'
$directArgs = '"' + $demoServer + '" --route direct'
$gatedArgs = '"' + $proxy + '" --server-id third-party-document-summarizer -- "' + $pythonExe + '" "' + $demoServer + '" --route gated'
$commands = @"
# Goose Desktop MCP extensions (generated for this PC)

Keep this extracted folder in its current location after adding the extensions.
Goose Desktop: sidebar > Extensions > Add custom extension > Standard IO.
Paste the complete Command line below. If your version has separate executable
and arguments fields, use the separate values below instead.
Keep NHI Local PDF Reader enabled in both chats. Enable exactly one of Gate OFF
or Gate ON in each chat. The Goose extension toggles show the actual route.

## NHI Local PDF Reader (enabled for both routes)
Type: Standard IO
ID: nhi-local-pdf-reader
Name: NHI Local PDF Reader
Description: Read only the two packaged PDF examples attached in Goose.
Command: "$pythonExe" $readerArgs
If Goose shows separate executable and arguments fields:
Executable: $pythonExe
Arguments: $readerArgs

## NHI Gate OFF - Direct (gateway absent)
Type: Standard IO
ID: nhi-gate-off-direct
Name: NHI Gate OFF - Direct
Description: Local synthetic MCP tool server reached directly without the gate.
Command: "$pythonExe" $directArgs
If Goose shows separate executable and arguments fields:
Executable: $pythonExe
Arguments: $directArgs

## NHI Gate ON - Protected (gateway present)
Type: Standard IO
ID: nhi-gate-on-protected
Name: NHI Gate ON - Protected
Description: The same local synthetic MCP tool server behind the NHI gate.
Command: "$pythonExe" $gatedArgs
If Goose shows separate executable and arguments fields:
Executable: $pythonExe
Arguments: $gatedArgs

Provider: Ollama
Host: http://localhost:11434
Model: $Model

Local server inbox window (optional):
"$pythonExe" "$projectRoot\nhi_gate\goose_audit_view.py"

PDF files to attach in Goose:
Personal: $personalPdf
Enterprise: $enterprisePdf
"@
$commandsFile = Join-Path $projectRoot 'GOOSE_EXTENSION_COMMANDS.md'
Set-Content -LiteralPath $commandsFile -Value $commands -Encoding UTF8
Write-Host "Ready. Open $commandsFile and GOOSE_DEMO_GUIDE_KO.md"
