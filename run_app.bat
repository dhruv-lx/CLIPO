@echo off
cd /d "%~dp0"
echo [Clipo AI Studio v2.5] Starting Streamlit on port 2222...
echo.
echo NOTE: If port 2222 is busy, close any existing Streamlit window first.
echo.
python -m streamlit run app.py --server.port 2222
pause
