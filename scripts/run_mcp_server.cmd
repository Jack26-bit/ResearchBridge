@echo off
setlocal
for %%I in ("%~dp0..") do set "REPO_ROOT=%%~fI"
set "PYTHONPATH=%REPO_ROOT%"
"%REPO_ROOT%\.venv\Scripts\python.exe" -m mcp_server.server
