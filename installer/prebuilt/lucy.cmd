@echo off
cd /d "%~dp0"
if "%~1"=="" (pixi run --locked emulator) else (pixi run --locked %*)
