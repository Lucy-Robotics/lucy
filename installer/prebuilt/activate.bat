@rem The packages run the files of the clone, then what is compiled over them.
@for %%I in ("%~dp0..\..") do @set "LUCY_ROOT=%%~fI"
@set "LUCY_WORKSPACE=%LUCY_ROOT%"
@if exist "%LUCY_ROOT%\install\local_setup.bat" call "%LUCY_ROOT%\install\local_setup.bat"
