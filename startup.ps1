# Windows 시작프로그램 등록/해제. 시작프로그램_등록.cmd / 시작프로그램_해제.cmd 가 호출한다.
# 현재 사용자의 시작프로그램 폴더에 바로가기만 만들거나 지운다(관리자 권한 불필요).
param([Parameter(Mandatory)][ValidateSet('register', 'unregister')][string]$Action)
$ErrorActionPreference = 'Stop'

$startup = [Environment]::GetFolderPath('Startup')
$apps = @(
    @{ Name = 'ETF Analyzer Pro'; Link = 'ETF Analyzer Pro.lnk'; Dir = $PSScriptRoot; Url = 'http://127.0.0.1:8601/' }
    @{ Name = '존버나드 쇼츠 스튜디오'; Link = 'Johnber Shorts Studio.lnk'; Dir = (Join-Path $PSScriptRoot 'johnber_shorts_studio'); Url = 'http://127.0.0.1:8765/' }
)
$count = 0

foreach ($app in $apps) {
    $link = Join-Path $startup $app.Link
    if ($Action -eq 'unregister') {
        if (Test-Path -LiteralPath $link) {
            Remove-Item -LiteralPath $link
            Write-Host "[해제] $($app.Name)"
        } else {
            Write-Host "[없음] $($app.Name): 등록되어 있지 않습니다."
        }
        continue
    }
    if (-not (Test-Path -LiteralPath (Join-Path $app.Dir '.venv\Scripts\python.exe'))) {
        Write-Host "[건너뜀] $($app.Name): 먼저 $(Join-Path $app.Dir '설치.cmd') 를 실행하세요."
        continue
    }
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $s.TargetPath = Join-Path $app.Dir '실행.cmd'
    $s.Arguments = '--no-browser'
    $s.WorkingDirectory = $app.Dir
    $s.WindowStyle = 7  # 최소화
    $s.Save()
    $count++
    Write-Host "[등록] $($app.Name): 로그인하면 자동으로 켜집니다. 주소 $($app.Url)"
}

if ($Action -eq 'register' -and $count -eq 0) { exit 1 }
