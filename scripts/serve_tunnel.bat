@echo off
chcp 65001 >nul
cd /d "%~dp0.."

echo ============================================================
echo  PCI-MED 公网临时隧道（Pinggy，无需管理员/无需开防火墙）
echo ============================================================
echo.
echo  警告：这会生成一个公网 HTTPS 地址，任何拿到地址的人都能打开。
echo        应用没有登录/鉴权，请只使用合成数据演示；
echo        不要上传真实患者病历；演示结束按 Ctrl+C 关闭。
echo.

powershell -NoProfile -Command "try { $h = Invoke-RestMethod http://127.0.0.1:8000/api/health -TimeoutSec 5; Write-Host ('后端 8000 正常: ' + ($h | ConvertTo-Json -Compress)) -ForegroundColor Green } catch { Write-Host '后端 8000 未启动，请先运行 scripts\serve_lan.bat 或 uvicorn --host 0.0.0.0 --port 8000' -ForegroundColor Red; exit 1 }"
if errorlevel 1 (
  pause
  exit /b 1
)

echo.
echo 正在建立隧道，稍等几秒会出现 https://....pinggy... 地址：
echo 复制那个地址发给别人即可（免费隧道 60 分钟后过期，每次地址会变）。
echo.
ssh -p 443 -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -R0:localhost:8000 a.pinggy.io

echo.
echo 隧道已关闭。
pause
