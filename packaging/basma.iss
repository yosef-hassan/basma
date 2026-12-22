; معالج تثبيت بصمة — Inno Setup 6.7
; البناء: python packaging/build.py  (بيمرر AppVersion)

#ifndef AppVersion
  #define AppVersion "1.4.1"
#endif
#define AppName "بصمة"
#define AppExe "Basma.exe"
#ifndef DistDir
  #define DistDir "..\dist"
#endif

[Setup]
AppId={{6B1E2F4A-9C3D-4E8B-A7F1-5D2C8B4E9A31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Basma
AppPublisherURL=https://github.com/yosef-hassan/basma
AppSupportURL=https://github.com/yosef-hassan/basma/issues
AppUpdatesURL=https://github.com/yosef-hassan/basma/releases
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Basma
VersionInfoDescription=Basma Setup
DefaultDirName={autopf}\Basma
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableWelcomePage=no
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputBaseFilename=Basma-Setup-{#AppVersion}
SetupIconFile=art\basma.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern dark
WizardBackColor=#0c0e1a
WizardImageFile=art\wizard.png,art\wizard_2x.png
WizardSmallImageFile=art\small.png,art\small_2x.png
WizardImageStretch=no
WizardImageBackColor=#1d1640
CloseApplications=force
RestartApplications=no
ShowLanguageDialog=no

[Languages]
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"

[Messages]
ar.WelcomeLabel1=مرحباً بك في معالج تثبيت بصمة
ar.WelcomeLabel2=درعك الذكي.. ببصمتك%n%nسيثبّت هذا المعالج بصمة {#AppVersion} على جهازك.%n%nيُنصح بإغلاق البرامج الأخرى قبل المتابعة.
ar.SelectDirLabel3=سيُثبَّت بصمة في المجلد التالي.
ar.SelectDirBrowseLabel=للمتابعة انقر «التالي». لاختيار مجلد آخر انقر «استعراض».
ar.FinishedHeadingLabel=اكتمل تثبيت بصمة
ar.FinishedLabel=ثُبّت بصمة على جهازك، ويمكنك فتحه من الاختصار على سطح المكتب أو من قائمة ابدأ.%n%nيصلك كل إصدار جديد تلقائياً من داخل البرنامج.
ar.FinishedLabelNoIcons=ثُبّت بصمة على جهازك.%n%nيصلك كل إصدار جديد تلقائياً من داخل البرنامج.
ar.ClickFinish=انقر «إنهاء» لإغلاق المعالج.

[CustomMessages]
ar.DesktopIcon=إنشاء اختصار على سطح المكتب
ar.StartupIcon=تشغيل بصمة في الخلفية عند بدء ويندوز (للإشعارات وحماية التنزيلات)
ar.Shortcuts=الاختصارات:
ar.RunNow=تشغيل بصمة الآن
ar.KeepData=هل تريد الاحتفاظ بسجل العمليات والإعدادات؟%n%nاختر «نعم» إذا كنت تنوي تثبيت بصمة مجدداً.

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; GroupDescription: "{cm:Shortcuts}"
Name: "startup"; Description: "{cm:StartupIcon}"; GroupDescription: "{cm:Shortcuts}"; Flags: unchecked

[Files]
Source: "{#DistDir}\Basma\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Basma"; ValueData: """{app}\{#AppExe}"" --background"; Tasks: startup; Flags: uninsdeletevalue

[Run]
; بعد التثبيت العادي: خيار «تشغيل بصمة الآن»
Filename: "{app}\{#AppExe}"; Description: "{cm:RunNow}"; Flags: nowait postinstall skipifsilent runasoriginaluser
; بعد التحديث التلقائي الصامت (/RELAUNCH=1): بنفتح البرنامج من جديد
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: IsRelaunch

[UninstallRun]
Filename: "{app}\{#AppExe}"; Parameters: "--unregister"; Flags: runhidden; RunOnceId: "DelShell"
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Remove-NetFirewallRule -Group Basma -ErrorAction SilentlyContinue"""; Flags: runhidden; RunOnceId: "DelFw"
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""Basma Scheduled Clean"" /F"; Flags: runhidden; RunOnceId: "DelTask"
Filename: "reg.exe"; Parameters: "delete ""HKCU\Software\Microsoft\Windows\CurrentVersion\Run"" /v Basma /f"; Flags: runhidden; RunOnceId: "DelRun"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
function IsRelaunch: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if Pos('/RELAUNCH', Uppercase(ParamStr(I))) = 1 then
      Result := True;
end;

{ إغلاق بصمة إذا كان قيد التشغيل حتى لا تبقى ملفاته مقفلة }
procedure CloseBasma;
var
  Rc: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Basma.exe', '', SW_HIDE, ewWaitUntilTerminated, Rc);
  Sleep(1000);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseBasma;
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usUninstall then
    CloseBasma;
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\Basma');
    if DirExists(DataDir) and not UninstallSilent then
      if MsgBox(CustomMessage('KeepData'), mbConfirmation, MB_YESNO) = IDNO then
        DelTree(DataDir, True, True, True);
  end;
end;
