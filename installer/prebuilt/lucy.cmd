@echo off
cd /d "%~dp0"
if "%~1"=="" (pixi run --locked demo) else (pixi run --locked %*)
