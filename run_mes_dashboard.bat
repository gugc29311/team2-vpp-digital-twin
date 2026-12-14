@echo off
REM VPP Digital Twin - MES console. Finds a Python that has streamlit, then starts the new screen.
cd /d "%~dp0"
echo [1/3] Project folder: %CD%

set "PY="
for %%P in (python py python3) do (
    if not defined PY (
        %%P -c "import streamlit" >nul 2>&1 && set "PY=%%P"
    )
)

if not defined PY (
    echo.
    echo [ERROR] No Python with streamlit was found from this window.
    echo.
    where python 2>nul || echo   - "python" is not on PATH
    where py 2>nul || echo   - "py" launcher is not installed
    echo.
    echo If you normally use Anaconda / a virtual env / VS Code terminal,
    echo open THAT terminal, go to this folder and run:
    echo     python -m streamlit run dashboard/mes_app.py --theme.base light
    echo.
    echo Or install the packages for this Python:
    echo     python -m pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

echo [2/3] Using: %PY%
%PY% -c "import sys, streamlit; print('      Python', sys.version.split()[0], '/ streamlit', streamlit.__version__)"
echo [3/3] Starting... browser opens at http://localhost:8600  (Ctrl+C or close this window to stop)
echo.
%PY% -m streamlit run dashboard/mes_app.py --theme.base light --theme.primaryColor "#3AACAC" --server.port 8600
echo.
echo The dashboard stopped. If there is an error above, copy it and send it.
pause
