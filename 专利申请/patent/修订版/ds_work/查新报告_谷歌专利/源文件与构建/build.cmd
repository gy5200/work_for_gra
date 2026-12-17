@echo off
setlocal
cd /d "%~dp0"
set "PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if exist "%PY%" (
  "%PY%" build_report.py || exit /b 1
  "%PY%" finalize_report.py "out\查新检索报告-基于重替换搜索中间状态的低开销在线剪枝方法.docx" 6 || exit /b 1
) else (
  python build_report.py || exit /b 1
  python finalize_report.py "out\查新检索报告-基于重替换搜索中间状态的低开销在线剪枝方法.docx" 6 || exit /b 1
)
