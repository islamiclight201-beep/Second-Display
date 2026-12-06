@echo off
pip install -r requirements.txt
pyinstaller --onefile --noconsole --name PhoneSecondScreen server.py
echo Done. Your program: dist\PhoneSecondScreen.exe
pause
