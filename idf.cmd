@echo off
REM Bypass Windows Store Python app execution aliases
REM Load ESP-IDF tools explicitly instead of relying on the caller's PATH
REM Skip component manager network check to avoid build hanging
if not defined IDF_PATH if exist "%USERPROFILE%\esp\esp-idf\export.bat" set "IDF_PATH=%USERPROFILE%\esp\esp-idf"
if not defined IDF_PATH (
  echo [ERROR] IDF_PATH is not set. Please set IDF_PATH to your ESP-IDF directory before running idf.cmd.
  exit /b 1
)
if not defined IDF_COMPONENT_CHECK_OR_UPDATE set IDF_COMPONENT_CHECK_OR_UPDATE=0
call "%IDF_PATH%\export.bat" >nul
python "%IDF_PATH%\tools\idf.py" %*
