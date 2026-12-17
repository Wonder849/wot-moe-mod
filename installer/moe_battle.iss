; Інсталятор MoE Battle. Потрібен Inno Setup 6: https://jrsoftware.org/isdl.php
; Поруч із цим файлом має лежати .wotmod від GUIFlash, а в папці вище - зібраний мод.

#define Version "0.2.0"

[Setup]
AppId=ua.moe_battle
AppName=MoE Battle
AppVersion={#Version}
DefaultDirName={code:GuessGameDir}
AppendDefaultDirName=no
DirExistsWarning=no
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallFilesDir={app}\mods\configs\moe_battle\uninstall
OutputDir=.
OutputBaseFilename=moe_battle_{#Version}_setup
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "uk"; MessagesFile: "compiler:Languages\Ukrainian.isl"

[Messages]
uk.SelectDirLabel3=Вибери папку, у якій встановлено World of Tanks.

[InstallDelete]
; Старі версії мода, щоб гра не завантажила дві одразу.
Type: files; Name: "{code:ModsDir}\ua.moe_battle_*.wotmod"

[Files]
Source: "..\ua.moe_battle_{#Version}.wotmod"; DestDir: "{code:ModsDir}"; Flags: ignoreversion
; GUIFlash ставимо, лише якщо його ще немає, і не видаляємо разом із модом: він може бути потрібен іншим.
Source: "*guiflash*.wotmod"; DestDir: "{code:ModsDir}"; Flags: ignoreversion uninsneveruninstall; Check: NeedGuiFlash
; Ліцензія GUIFlash (MIT) вимагає додавати її текст до кожної копії.
Source: "GUIFlash_LICENSE.txt"; DestDir: "{app}\mods\configs\moe_battle"; Flags: ignoreversion

[Code]
var
  GuiFlashChecked, GuiFlashNeeded: Boolean;

function GuessGameDir(Param: String): String;
begin
  if not RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\WOT.EU.PRODUCTION',
                             'InstallLocation', Result) then
    Result := 'C:\Games\World_of_Tanks_EU';
end;

{ Версія гри з version.xml: "v.2.4.2.2 #1018" -> "2.4.2.2". Порожньо, якщо це не папка гри. }
function GameVersion(Dir: String): String;
var
  Raw: AnsiString;
  S: String;
  P: Integer;
begin
  Result := '';
  if not LoadStringFromFile(AddBackslash(Dir) + 'version.xml', Raw) then
    Exit;
  S := String(Raw);
  P := Pos('<version>', S);
  if P = 0 then
    Exit;
  Delete(S, 1, P + 8);
  P := Pos('v.', S);
  if P = 0 then
    Exit;
  Delete(S, 1, P + 1);
  P := 1;
  while (P <= Length(S)) and (((S[P] >= '0') and (S[P] <= '9')) or (S[P] = '.')) do
    P := P + 1;
  Result := Copy(S, 1, P - 1);
end;

function ModsDir(Param: String): String;
begin
  Result := ExpandConstant('{app}\mods\') + GameVersion(ExpandConstant('{app}'));
end;

{ Відповідь запам'ятовуємо: після копіювання GUIFlash вона б змінилася. }
function NeedGuiFlash: Boolean;
var
  Found: TFindRec;
begin
  if not GuiFlashChecked then
  begin
    GuiFlashChecked := True;
    GuiFlashNeeded := not FindFirst(ModsDir('') + '\*guiflash*.wotmod', Found);
    if not GuiFlashNeeded then
      FindClose(Found);
  end;
  Result := GuiFlashNeeded;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpSelectDir) and (GameVersion(WizardDirValue) = '') then
  begin
    SuppressibleMsgBox('У цій папці немає World of Tanks (не знайдено version.xml).', mbError, MB_OK, IDOK);
    Result := False;
  end;
end;
