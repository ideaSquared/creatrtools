; The Windows installer. installer/build.py runs this, and gives VERSION, SIZE (KB), APP, OUT and WEBVIEW2.
; It installs for one person, without admin rights. Their own files are in %USERPROFILE%\CreatrTools and stay.
Unicode true
RequestExecutionLevel user
SetCompressor /SOLID lzma
!include MUI2.nsh
!include LogicLib.nsh

; This folder is removed with everything in it on upgrade and uninstall, so it cannot be chosen.
!define FOLDER "$LOCALAPPDATA\Programs\CreatrTools"
!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\CreatrTools"
; where Microsoft says to look for WebView2. This installer is 32-bit, so HKLM means WOW6432Node on 64-bit Windows
!define CLIENT "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

Name "CreatrTools"
OutFile "${OUT}"
InstallDir "${FOLDER}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "CreatrTools"
VIAddVersionKey CompanyName "ideaSquared"
VIAddVersionKey FileDescription "CreatrTools setup"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey ProductVersion "${VERSION}"
VIAddVersionKey LegalCopyright "ideaSquared"

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\CreatrTools.exe"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; A program that is running cannot be opened for writing.
!macro CLOSED un
Function ${un}Closed
  again:
  IfFileExists "$INSTDIR\CreatrTools.exe" 0 closed
  ClearErrors
  FileOpen $0 "$INSTDIR\CreatrTools.exe" a
  ${IfNot} ${Errors}
    FileClose $0
    Goto closed
  ${EndIf}
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "CreatrTools is open. Close it, then choose Retry." /SD IDCANCEL IDRETRY again
  Abort "CreatrTools is open."
  closed:
FunctionEnd
!macroend
!insertmacro CLOSED ""
!insertmacro CLOSED "un."

Function .onInit
  StrCpy $INSTDIR "${FOLDER}"        ; whatever /D= says
FunctionEnd

Function un.onInit
  StrCpy $INSTDIR "${FOLDER}"
FunctionEnd

; $1 is the installed WebView2 version, or ""
Function WebView2
  ReadRegStr $1 HKLM "SOFTWARE\${CLIENT}" "pv"
  ${If} $1 == ""
  ${OrIf} $1 == "0.0.0.0"
    ReadRegStr $1 HKCU "Software\${CLIENT}" "pv"
  ${EndIf}
  ${If} $1 == "0.0.0.0"
    StrCpy $1 ""
  ${EndIf}
FunctionEnd

Section
  Call Closed
  RMDir /r "$INSTDIR"                ; the old version's program files
  SetOutPath "$INSTDIR"
  File /r "${APP}\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\CreatrTools.lnk" "$INSTDIR\CreatrTools.exe"

  WriteRegStr HKCU "${UNINSTALL}" "DisplayName" "CreatrTools"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL}" "Publisher" "ideaSquared"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayIcon" "$INSTDIR\CreatrTools.exe"
  WriteRegStr HKCU "${UNINSTALL}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINSTALL}" "EstimatedSize" ${SIZE}
  WriteRegDWORD HKCU "${UNINSTALL}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL}" "NoRepair" 1

  Call WebView2
  ${If} $1 == ""
    DetailPrint "Installing Microsoft Edge WebView2"
    InitPluginsDir
    File "/oname=$PLUGINSDIR\webview2.exe" "${WEBVIEW2}"
    ExecWait '"$PLUGINSDIR\webview2.exe" /silent /install'
    Call WebView2
    ${If} $1 == ""
      MessageBox MB_OK|MB_ICONEXCLAMATION "Microsoft Edge WebView2 could not be installed, and CreatrTools needs it. Connect to the internet and run this setup again." /SD IDOK
      SetErrorLevel 2
    ${EndIf}
  ${EndIf}
SectionEnd

Section Uninstall
  Call un.Closed
  Delete "$SMPROGRAMS\CreatrTools.lnk"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTALL}"
  ${If} ${FileExists} "$PROFILE\CreatrTools\models\*.*"
    MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete the models that CreatrTools downloaded?$\n$\n$PROFILE\CreatrTools\models$\n$\nYour videos, photos and pictures are kept either way." /SD IDNO IDNO keep
    RMDir /r "$PROFILE\CreatrTools\models"
    keep:
  ${EndIf}
SectionEnd
