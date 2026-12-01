@echo off
setlocal
if not defined GASS_STAGE6_REAL_MAVEN exit /b 2
if not defined GASS_STAGE6_PYTHON exit /b 2
if not defined STAGE6_CAPTURE_OUTPUT exit /b 2
if /I "%GASS_STAGE6_REAL_MAVEN%"=="%~f0" exit /b 2
"%GASS_STAGE6_PYTHON%" -B "%~dp0collect_maven_xml.py" preflight
if errorlevel 1 exit /b %ERRORLEVEL%
call "%GASS_STAGE6_REAL_MAVEN%" %*
if errorlevel 1 exit /b %ERRORLEVEL%
"%GASS_STAGE6_PYTHON%" -B "%~dp0collect_maven_xml.py" collect
exit /b %ERRORLEVEL%
