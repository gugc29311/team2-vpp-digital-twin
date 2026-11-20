@echo off
REM VPP Digital Twin - MES console (new screen). The original dashboard: python -m streamlit run dashboard/app.py
cd /d "%~dp0"
python -m streamlit run dashboard/mes_app.py --theme.base dark --server.port 8600
pause
