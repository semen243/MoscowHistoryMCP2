Write-Host "Подключение к серверу 147.45.241.161..." -ForegroundColor Green
Write-Host "Пароль: n43sbjNhBp^RuY" -ForegroundColor Yellow
Write-Host ""

# Подключение к серверу
ssh root@147.45.241.161

Write-Host "Нажмите любую клавишу для продолжения..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")

