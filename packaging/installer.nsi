Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "x64.nsh"
!define PRODUCT "Hiring Trend Tracker"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\HiringTrendTracker"
!define MUI_ICON "..\src\desktop\ui\tracker.ico"
!define MUI_UNICON "..\src\desktop\ui\tracker.ico"
Name "${PRODUCT}"
OutFile "..\dist\HiringTrendTracker-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\HiringTrendTracker"
SetCompressor /SOLID lzma
ManifestDPIAware true
VIProductVersion "2.1.0.0"
VIAddVersionKey "ProductName" "${PRODUCT}"
VIAddVersionKey "ProductVersion" "2.1.0"
VIAddVersionKey "OriginalFilename" "HiringTrendTracker-Setup-x64.exe"
VIAddVersionKey "FileVersion" "2.1.0"
VIAddVersionKey "FileDescription" "Hiring Trend Tracker per-user installer"
VIAddVersionKey "LegalCopyright" "MIT License"

!define MUI_WELCOMEPAGE_TEXT "Install Hiring Trend Tracker for this Windows account.$\r$\n$\r$\nClose any running scans and tracker windows before updating. Your data and backups are kept separately in Local AppData.$\r$\n$\r$\nMicrosoft Edge WebView2 Runtime is required."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Launch
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "This installer needs 64-bit Windows."
    Abort
  ${EndIf}
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\HiringTrendTracker"
FunctionEnd

Section "Application"
  SetShellVarContext current
  SetOutPath "$INSTDIR\app"
  File /r "..\build\windows\*"
  CreateShortcut "$SMPROGRAMS\${PRODUCT}.lnk" "$INSTDIR\app\pythonw.exe" '"$INSTDIR\app\tracker.py"' "$INSTDIR\app\src\desktop\ui\tracker.ico"
  CreateShortcut "$DESKTOP\${PRODUCT}.lnk" "$INSTDIR\app\pythonw.exe" '"$INSTDIR\app\tracker.py"' "$INSTDIR\app\src\desktop\ui\tracker.ico"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "2.1.0"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\app\src\desktop\ui\tracker.ico"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

Function Launch
  Exec '"$INSTDIR\app\pythonw.exe" "$INSTDIR\app\tracker.py"'
FunctionEnd

Section "Uninstall"
  SetShellVarContext current
  ExecWait '"$INSTDIR\app\pythonw.exe" "$INSTDIR\app\tracker.py" --disable-schedule' $0
  ${If} $0 != 0
    MessageBox MB_ICONEXCLAMATION "Close running scans and disable the schedule in the app before uninstalling."
    Abort
  ${EndIf}
  Delete "$SMPROGRAMS\${PRODUCT}.lnk"
  Delete "$DESKTOP\${PRODUCT}.lnk"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  RMDir /r "$INSTDIR\app"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
