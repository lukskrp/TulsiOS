@echo off
rem Windows Box (TulsiOS, ADR 0060): run once by dockur at the end of the
rem automatic installation. It lets Windows programs open as single windows on
rem the TulsiOS desktop (RemoteApp) instead of a whole remote screen.

rem Any installed program may be started as a RemoteApp (Microsoft's documented
rem allow-list switches; RDP itself only listens on 127.0.0.1 of the computer).
reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Terminal Server\TSAppAllowList" /v fDisabledAllowList /t REG_DWORD /d 1 /f
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services" /v fAllowUnlistedRemotePrograms /t REG_DWORD /d 1 /f

rem A closed program window ends its session at once, so Windows doesn't keep
rem half-closed sessions around.
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services" /v fResetBroken /t REG_DWORD /d 1 /f

rem Windows Box knows a session ended when its window closes; no idle logoff.
reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services" /v MaxIdleTime /t REG_DWORD /d 0 /f

echo Windows Box: RemoteApp is on. > C:\OEM\tulsi-windows-box.txt

rem Tell TulsiOS the installation has finished: a marker in Windows Box's shared
rem folder (dockur's \\host.lan\Data). The share may take a moment after the
rem first login, so try for about two minutes.
for /L %%i in (1,1,24) do (
  echo ready> "\\host.lan\Data\.tulsi-ready" 2>nul && goto :done
  ping -n 6 127.0.0.1 >nul
)
:done
