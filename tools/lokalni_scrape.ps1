# Maxa: lokalni scrape + push (spousti Windows Naplanovane ulohy)
# maxa.cz blokuje datacentrove IP (GitHub Actions dostava 403) - proto se
# Maxa scrapuje z domaci IP a pushne do repa; CI pak spocte a nahraje do Supabase.
$ErrorActionPreference = "Continue"
$env:PYTHONIOENCODING = "utf-8"
$LOK = "C:\LOTERIE_CLOUD"
$LOG = "$LOK\tools\lokalni_scrape_log.txt"

Start-Transcript -Path $LOG -Append | Out-Null
Write-Output "=== lokalni scrape $(Get-Date -Format 'yyyy-MM-dd HH:mm') ==="

# 1) scrape (rychly rezim: poslednich 10 dni, ulozi jen maxa_recent.json)
Set-Location "$LOK\loterie\maxa\2x_denne"
python maxa_scraper.py --days 10
Write-Output "scraper exit: $LASTEXITCODE"

# 2) push, jen pokud jsou nove tahy
Set-Location $LOK
$git = "C:\Program Files\Git\cmd\git.exe"
& $git add loterie/maxa/2x_denne/maxa_recent.json 2>$null
& $git diff --staged --quiet
if ($LASTEXITCODE -ne 0) {
    & $git commit -m "Maxa: tahy z lokalniho scrapu" --quiet
    & $git pull --rebase --autostash 2>$null
    & $git push 2>&1 | Select-Object -Last 1
    Write-Output "NOVE TAHY PUSHNUTY (CI je spocte a nahraje do Supabase)"
} else {
    Write-Output "zadne nove tahy - neni co pushovat"
}

# 3) uklid: vrat scraper log na verzi z repa (commituje ho CI se svym behem;
# lokalni verze by porad konfliktovala pri pull --rebase)
& $git restore loterie/maxa/2x_denne/maxa_scraper_log.txt 2>$null

Stop-Transcript | Out-Null
