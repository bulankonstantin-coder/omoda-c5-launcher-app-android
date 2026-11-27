Omoda Apps 1.0.0 — personal Android app panel

Package: local.omoda.apps. Minimum Android: 6.0 / API 23.
Compile SDK: 34. Target SDK: 28, for compatibility with older automotive firmware.
Pure Java and Android platform APIs; no downloaded dependencies or native libraries.
No shared system UID, manufacturer signing key, Internet access, root or hidden APIs.
Not an official Omoda product.

FEATURES
- A landscape panel with large application tiles.
- Queries both regular LAUNCHER and TV LEANBACK_LAUNCHER activities, including aliases.
- Favorites, all applications, current time, refresh after package changes.
- Long press a tile to pin/unpin or open Android application information.
- Expected favorites: SmartTube, Zona, VPN4TV, RuStore, Yandex Music and Navigator.
- Missing apps are visibly marked; the panel does not bundle or install those APKs.
- A draggable accessibility overlay button returns to the panel from other apps.
- Android rebinds an enabled AccessibilityService after restart. OEM process handling
  still needs checking on the actual head unit.

The panel does not replace the vehicle's HOME activity. Open it by the app icon,
the floating button, or adb shell am start -n local.omoda.apps/.MainActivity.
There is no forced launch on ignition or foreground-window interception.
The service uses window-state event package identifiers only. It cannot retrieve
window contents and does not perform gestures, read text, or send information.
The button is hidden in this panel and for recognized camera/permission/system UI
packages. Detection by package name is not a guarantee for every factory camera;
camera and vehicle controls must be checked on the real car before regular use.
No driving-video restrictions or vehicle configuration are modified.

BUILD
python build.py --sdk path/to/android-sdk --jdk path/to/jdk17 --out path/to/Omoda-Apps-1.0.0.apk
Alternatively set ANDROID_HOME and JAVA_HOME. Python 3.9+ is required.
The script needs JDK 17, Android platform 34 and build-tools 34.0.0.
Signing credentials are generated in ../omoda-apps-signing and are not included in
the source ZIP. Keep that directory for future updates signed with the same key.
Rebuilding with a different key produces an APK that cannot update the installed
copy without uninstalling it first (which loses local favorites/settings).

INSTALLATION
Read the head unit's identity first with the included omoda_adb.py helper.
Then validate/install this APK and the user-supplied app APKs for that same serial.
configure-omoda-button.py enables only the app's accessibility service and preserves
other enabled services. It can also disable just this button.
An actual device connection is required to verify UI, camera compatibility, audio,
GPS and VPN behavior. Compilation and signature verification do not prove those.

RECOVERY
The installer skips existing packages rather than updating them. It records new
installations and button settings before applying them. Keep the entire session
directory locally. tools/rollback-omoda.py previews the undo plan by default;
--apply restores recorded settings and removes only matching new APKs for that user.
--rescue --apply restores the button and stops the panel while keeping apps.
This is not a full firmware or app-data backup. See README.md for commands and limits.

SCOPE
Written independently using standard Android APIs. No third-party launcher code,
signing keys, license logic or application binaries are incorporated in this app.
