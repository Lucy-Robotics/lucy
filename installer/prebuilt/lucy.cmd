@echo off
setlocal
set "LUCY_CALLER_DIR=%CD%"
cd /d "%~dp0"
pixi run --locked lucy %*
