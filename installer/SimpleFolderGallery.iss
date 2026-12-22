; Simple Folder Gallery - per-user installer.
; Compile after the installer build mode has generated the one-directory distribution.
#ifndef AppVersion
  #define AppVersion "source"
#endif
#define AppName "Simple Folder Gallery"
#define AppExe "Simple Folder Gallery.exe"

[Setup]
AppId={{A4C7B2E1-6D38-4F9B-91C5-8E2F70A346D1}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=ActuallyLinkhe
AppPublisherURL=https://github.com/ActuallyLinkhe/SimpleFolderGallery
AppSupportURL=https://github.com/ActuallyLinkhe/SimpleFolderGallery/issues
AppUpdatesURL=https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases
DefaultDirName={localappdata}\SimpleFolderGallery\app
DefaultGroupName={#AppName}
DisableDirPage=no
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
UsePreviousTasks=yes
UsePreviousGroup=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=..\assets\logo.ico
OutputDir=..\dist
OutputBaseFilename=Simple Folder Gallery Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "startmenu"; Description: "Create a Start menu shortcut"; GroupDescription: "Shortcuts:"
Name: "desktop"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

Name: "contextfolder"; Description: "Add context menu entry for folders"; GroupDescription: "Windows Explorer integration:"
Name: "contextfile"; Description: "Add context menu entry for supported files"; GroupDescription: "Windows Explorer integration:"; Flags: unchecked

[Files]
Source: "..\dist\Simple Folder Gallery\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: startmenu
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktop

[InstallDelete]
Type: files; Name: "{userprograms}\{#AppName}.lnk"; Tasks: not startmenu
Type: files; Name: "{userdesktop}\{#AppName}.lnk"; Tasks: not desktop

[Registry]
; Own only our named verb, never the file association itself.
Root: HKCU; Subkey: "Software\Classes\Directory\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfolder
Root: HKCU; Subkey: "Software\Classes\Directory\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfolder
Root: HKCU; Subkey: "Software\Classes\Directory\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfolder
Root: HKCU; Subkey: "Software\Classes\Directory\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfolder
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfolder
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfolder
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfolder
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%V"""; Tasks: contextfolder
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpe\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpe\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpe\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpe\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.bmp\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.dib\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.dib\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.dib\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.dib\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tif\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.tiff\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.gif\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.ico\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apng\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apng\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apng\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apng\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.psd\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.psd\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.psd\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.psd\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mp4\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.m4v\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mkv\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webm\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mov\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.avi\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.wmv\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpeg\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\SimpleFolderGallery.Open"; Flags: deletekey; Tasks: not contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: ""; ValueData: "Open with {#AppName}"; Flags: uninsdeletekey; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\SimpleFolderGallery.Open"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#AppExe}"",0"; Tasks: contextfile
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.mpg\shell\SimpleFolderGallery.Open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: contextfile

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{A4C7B2E1-6D38-4F9B-91C5-8E2F70A346D1}_is1';

function NormalDir(Value: String): String;
begin
  Result := RemoveBackslashUnlessRoot(ExpandFileName(Value));
end;

function IsEmptyDir(const Dir: String): Boolean;
var
  FindRec: TFindRec;
begin
  Result := True;
  if FindFirst(AddBackslash(Dir) + '*', FindRec) then
  begin
    try
      repeat
        if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
        begin
          Result := False;
          Exit;
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  PreviousDir, TargetDir, Command, OldExe, OldName: String;
  ExitCode, I: Integer;
begin
  Result := '';
  PreviousDir := GetPreviousData('InstallDir', '');
  TargetDir := NormalDir(WizardDirValue);
  if PreviousDir <> '' then
    PreviousDir := NormalDir(PreviousDir);

  { A dedicated destination prevents overwriting unrelated files. }
  if CompareText(PreviousDir, TargetDir) <> 0 then
  begin
    if (PreviousDir <> '') and
       ((Pos(Lowercase(AddBackslash(PreviousDir)), Lowercase(AddBackslash(TargetDir))) = 1) or
        (Pos(Lowercase(AddBackslash(TargetDir)), Lowercase(AddBackslash(PreviousDir))) = 1)) then
    begin
      Result := 'Choose a destination outside the previous installation directory (not a parent or child of it).';
      Exit;
    end;
    if DirExists(TargetDir) and not IsEmptyDir(TargetDir) then
    begin
      Result := 'Choose an empty installation directory to avoid overwriting unrelated files.';
      Exit;
    end;
  end;
  if PreviousDir = '' then
  begin
    if RegKeyExists(HKCU64, UninstallKey) then
      Result := 'An existing installation was found but its saved location is missing. Uninstall it using Windows Settings before continuing.';
    Exit;
  end;

  { Use the previous installer manifest, not recursive directory deletion.
    This removes obsolete dependencies and leaves untracked files alone. }
  if not RegQueryStringValue(HKCU64, UninstallKey, 'UninstallString', Command) then
  begin
    Result := 'The previous uninstaller could not be located. Repair or uninstall the previous installation first.';
    Exit;
  end;
  OldExe := RemoveQuotes(Trim(Command));
  OldName := Lowercase(ExtractFileName(OldExe));
  if (CompareText(NormalDir(ExtractFileDir(OldExe)), PreviousDir) <> 0) or
     (Length(OldName) <> 12) or (Copy(OldName, 1, 5) <> 'unins') or
     (Copy(OldName, 9, 4) <> '.exe') then
  begin
    Result := 'The previous uninstaller path is unexpected. Uninstall the previous installation manually.';
    Exit;
  end;
  for I := 6 to 8 do
    if (OldName[I] < '0') or (OldName[I] > '9') then
    begin
      Result := 'The previous uninstaller name is unexpected.';
      Exit;
    end;
  if not FileExists(OldExe) or not FileExists(ChangeFileExt(OldExe, '.dat')) then
  begin
    Result := 'The previous uninstaller or its manifest is missing. Repair the previous installation first.';
    Exit;
  end;

  if not WizardSilent then
    if MsgBox('Setup will uninstall the previous program files before installing this version. Your application settings and selected installation tasks will be retained. Close all installed Simple Folder Gallery windows before continuing. If installation fails, you may need to run Setup again. Continue?', mbConfirmation, MB_YESNO) <> IDYES then
    begin
      Result := 'Upgrade cancelled before removing the previous installation.';
      Exit;
    end;

  if not Exec(OldExe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', PreviousDir,
              SW_HIDE, ewWaitUntilTerminated, ExitCode) then
  begin
    Result := 'Could not start the previous uninstaller.';
    Exit;
  end;
  if (ExitCode <> 0) or RegKeyExists(HKCU64, UninstallKey) or
     FileExists(AddBackslash(PreviousDir) + '{#AppExe}') then
  begin
    Result := 'The previous installation could not be completely removed. Close the application and resolve the uninstall error before retrying.';
    Exit;
  end;
  Log('Previous installation removed using its uninstall manifest.');
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'InstallDir', ExpandConstant('{app}'));
end;
