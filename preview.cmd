@echo off
cd /d "%~dp0"
set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
set "ADB=%ANDROID_HOME%\platform-tools\adb.exe"
"%ADB%" devices | findstr /b emulator- >nul || start "" "%ANDROID_HOME%\emulator\emulator.exe" -avd Medium_Phone_API_37.0 -read-only -no-snapshot -no-audio
call gradlew.bat :mobile:assembleDebug || goto fail
for /L %%i in (1,1,90) do (
 "%ADB%" -e shell getprop sys.boot_completed 2>nul | findstr "^1" >nul && goto ready
 ping -n 3 127.0.0.1 >nul
)
:fail
echo Check Gradle and use exactly one Android emulator.
pause
exit /b 1
:ready
"%ADB%" -e install -r mobile\build\outputs\apk\debug\mobile-debug.apk || goto fail
"%ADB%" -e shell am start -W -n lab.motion/.Desk || goto fail






