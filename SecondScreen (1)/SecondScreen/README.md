# Phone Second Screen (Wi-Fi)

## Windows (PC)
1. Install Python 3.10+.
2. In `windows/`: `pip install -r requirements.txt` then `python server.py`
   (or run `build_exe.bat` to make `dist\PhoneSecondScreen.exe`).
3. Click **Start / Connect**. Allow the Windows Firewall prompt (Private networks).

## Android (APK)
1. Open the `android/` folder in Android Studio (it downloads Gradle/SDK automatically).
2. Build > Build Bundle(s)/APK(s) > Build APK(s).
   APK: `android/app/build/outputs/apk/debug/app-debug.apk`
3. Copy it to the phone and install (allow "install unknown apps").

## Use
PC and phone on the same Wi-Fi. Enter the PC's IP and port shown in the PC app
into the phone app, tap **Connect**. Back button on the phone disconnects.

## True "extended" display
Without a virtual monitor, this mirrors an existing monitor. For a real second
desktop, install an Indirect Display virtual monitor driver on Windows, then pick
that new monitor in the "Monitor to send" list.

## USB mode (like Super Display)
1. Download Google "platform-tools" for Windows. Copy `adb.exe`, `AdbWinApi.dll`,
   `AdbWinUsbApi.dll` next to the PC program (or add platform-tools to PATH).
2. Phone: Settings > About phone > tap Build number 7 times > Developer options >
   turn on USB debugging. Plug in a data cable and tap Allow on the phone.
3. PC program: choose "USB cable", click Start / Connect.
4. Phone app: tap "Connect via USB".
(Wi-Fi mode: choose "Wi-Fi", type the shown IP and port into the phone, tap Connect (Wi-Fi).)
