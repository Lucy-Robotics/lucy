@echo off
cd /d "%~dp0"
if "%~1"=="" (pixi run --locked start) else (pixi run --locked %*)
