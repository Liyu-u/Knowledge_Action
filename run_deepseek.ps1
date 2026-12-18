param([ValidateSet("normal","recover","fault")][string]$Case="normal")
$ErrorActionPreference="Stop"
$env:PYTHONUTF8="1"
$env:KA_KEY=[Net.NetworkCredential]::new('',(Get-Content "$env:LOCALAPPDATA\KnowledgeAction.deepseek" | ConvertTo-SecureString)).Password
Push-Location $PSScriptRoot
try {
    py -u deepseek_loop.py "--$Case"
    if($LASTEXITCODE -ne 0){throw "Loop did not meet the expected outcome"}
} finally {
    Remove-Item Env:KA_KEY
    Pop-Location
}
