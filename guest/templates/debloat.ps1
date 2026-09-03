<#
  debloat.ps1 -- strip the guest at install time, in the specialize pass.

  Staged onto the helper ISO as \vfioctl\debloat.ps1 only when `guest build
  --debloat` was given, copied by the specialize pass to
  C:\Windows\Setup\Scripts\debloat.ps1 and run there as SYSTEM, before any user
  profile exists. Without the flag this file is not on the ISO and nothing in
  the answer file names it.

  WHERE THE SELECTORS COME FROM. cschneegans/unattend-generator, head f1ce9a9,
  resource/Bloatware.json (60 entries) and modifier/Bloatware.cs -- read, not
  remembered, because a wrong Appx name does not fail: it is "not installed",
  rc 0, and the app stays. The one thing the generator's RemoveBloatware.ps1
  expects from its caller -- the get/filter/remove triple per mechanism -- is
  written out below, one loop per mechanism, with the same cmdlets and the same
  three verdicts (removed / not removed / not installed). The `applies` field
  carries the catalog's AppliesTo verbatim so that "not installed" can be read
  as "expected on this media" or as a finding.

  IT LOGS BECAUSE IT CANNOT REPORT, AND IT LOGS JSON BECAUSE THE HOST PARSES IT.
  Setup discards this script's console and ignores its exit code; the only
  channel out is a file. One JSON object per line goes to
  C:\Windows\Setup\Scripts\vfioctl-debloat.jsonl (UTF-8, no BOM), and
  guest/build.py reads it back over guest-exec once the agent is up. Every
  registry write is READ BACK in the same record: a `reg add` that returned 0
  is a claim, the value that `reg query` prints afterwards is the evidence, and
  `ok` is the comparison of the two. The host re-reads the same keys after the
  first logon, because "written in specialize" and "still there after OOBE" are
  different sentences.

  IT NEVER EXITS NON-ZERO. A RunSynchronous command that fails stops Setup with
  "the settings specified in the answer file cannot be applied" -- an
  eight-minute install thrown away over a cosmetic tweak. So the whole body is
  wrapped, a failure is a `fatal` record in the log, and the exit code is 0
  either way; the caller in the answer file adds `& exit /b 0` on top.

  DEFENDER CANNOT BE DISABLED AT INSTALL ON 25H2, AND THAT IS MEASURED, NOT
  ASSUMED (2026-09-02, win11-test). The generator turns it off by editing the
  installed image's SYSTEM hive OFFLINE from WinPE (six services -> Start=4);
  Tamper Protection cannot object because the edit happens before any OS is
  running. It can do that only because ITS OWN PE script partitions and applies
  the image, then edits the hive in the same WinPE session. This tool lets Setup
  apply the image, and neither in-band window that leaves works:

    * Setup's own `Microsoft-Windows-Setup | RunSynchronous` in windowsPE runs
      BEFORE the image is applied (setupact.log, 21:52:29, exit 0, no hive on
      any volume yet), so there is nothing to edit offline.
    * By the specialize pass the OS is up and Tamper Protection with it
      (IsTamperProtected=True at entry), so a live-hive write is rejected
      (rc=1, WinDefend Start stayed 2, service Running after boot).

  So this script does not fight a battle it has measured itself losing: it
  RECORDS Defender's state and, only if Tamper Protection is somehow off (an
  unmeasured config, e.g. LTSC), attempts the live-hive edit. On a default 25H2
  it records "left on" and the host reports it. SmartScreen and Smart App
  Control are a different story -- their keys are not service configs, Tamper
  Protection does not guard them, and they DID stick.

  THE DEFAULT USER HIVE IS EDITED IN A CHILD PROCESS. C:\Users\Default\NTUSER.DAT
  is loaded as HKU\DefaultUser, written, and unloaded; `reg unload` refuses
  while any handle to the hive is open, and PowerShell's registry provider
  keeps handles it does not give back on request. Running the DefaultUser half
  as a second powershell.exe (`-Phase DefaultUser`) means the handles die with
  the process before the unload runs. This is also why the parent never touches
  Registry::HKU\DefaultUser itself.

  WHAT IS DELIBERATELY NOT HERE. HideSystray and DisableNotifications for the
  Windows Security app: the generator gates the second on Defender being
  disabled, and a machine with Defender running, its tray icon hidden and its
  notifications silenced is the worst of the three states. Both are written by
  the host after it has read the service's real state (guest/build.py,
  report_debloat). Firefox and the default browser: separate work. Anything
  whose registry path could not be read from a Microsoft page or from the
  generator's source: not written, and the host's report says so.
#>
[CmdletBinding()]
param(
    [ValidateSet('All', 'DefaultUser')]
    [string]$Phase = 'All'
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$script:Log = 'C:\Windows\Setup\Scripts\vfioctl-debloat.jsonl'
$script:Utf8 = New-Object System.Text.UTF8Encoding($false)
$script:Started = Get-Date

function Emit($record) {
    $record.Insert(0, 't', (Get-Date).ToString('HH:mm:ss.fff'))
    $line = $record | ConvertTo-Json -Compress -Depth 4
    [System.IO.File]::AppendAllText($script:Log, $line + "`n", $script:Utf8)
}

function Get-RegData([string]$Key, [string]$Name) {
    # `reg query` prints "    <name>    REG_TYPE    <data>" with four spaces
    # between the columns; the name column is localised for the default value
    # ("(Varsayılan)" on tr-TR), so the match anchors on the type column.
    $q = @('query', $Key)
    if ($Name -eq '') { $q += '/ve' } else { $q += @('/v', $Name) }
    $lines = & reg.exe @q 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    foreach ($l in @($lines)) {
        if ($l -match '^\s{2,}.+?\s{2,}(REG_[A-Z_]+)\s{2,}(.*)$') { return $matches[2].TrimEnd() }
        if ($l -match '^\s{2,}.+?\s{2,}(REG_[A-Z_]+)\s*$') { return '' }
    }
    return $null
}

function Test-RegData([string]$Type, [string]$Want, $Got) {
    if ($null -eq $Got) { return $false }
    if ($Type -eq 'REG_DWORD') {
        try { return ([Convert]::ToInt64($Got, 16) -eq [int64]$Want) } catch { return $false }
    }
    return ($Got -eq $Want)
}

function Set-Reg {
    # One registry value: written with reg.exe (the generator's own tool, so
    # the commands stay diffable against its source), read back with reg.exe,
    # and logged as one record whose `ok` is the comparison.
    param(
        [string]$Group,
        [string]$Key,
        [string]$Name = '',
        [string]$Type = 'REG_DWORD',
        [string]$Data = ''
    )
    $a = @('add', $Key)
    if ($Name -eq '') { $a += '/ve' } else { $a += @('/v', $Name) }
    $a += @('/t', $Type)
    if ($Data -ne '') { $a += @('/d', $Data) }
    $a += '/f'
    $out = (& reg.exe @a 2>&1 | Out-String).Trim()
    $rc = $LASTEXITCODE
    $got = Get-RegData -Key $Key -Name $Name
    $ok = ($rc -eq 0) -and (Test-RegData -Type $Type -Want $Data -Got $got)
    $r = [ordered]@{ step = 'reg'; group = $Group; key = $Key; name = $Name; type = $Type; want = $Data; got = $got; rc = $rc; ok = $ok }
    if (-not $ok) { $r.err = $out }
    Emit $r
    return $ok
}

function Remove-RegKey([string]$Group, [string]$Key) {
    # Existence before, rc of the delete, existence after. A key that was not
    # there is `absent`, not a failure -- the generator uses SilentlyContinue
    # for exactly these two orchestrator keys.
    & reg.exe query $Key 2>$null | Out-Null
    $before = ($LASTEXITCODE -eq 0)
    $rc = $null
    if ($before) {
        & reg.exe delete $Key /f 2>&1 | Out-Null
        $rc = $LASTEXITCODE
    }
    & reg.exe query $Key 2>$null | Out-Null
    $after = ($LASTEXITCODE -eq 0)
    Emit ([ordered]@{ step = 'regkey-delete'; group = $Group; key = $Key; existed = $before; rc = $rc; gone = (-not $after); ok = (-not $after) })
}

function Get-ServiceStart([string]$Name) {
    $s = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if ($null -eq $s) { return $null }
    return [ordered]@{ status = "$($s.Status)"; start = "$($s.StartType)" }
}

# --------------------------------------------------------------------------- #
# the catalog: selector -> AppliesTo, read from resource/Bloatware.json.
#
# NOT the whole file, and the word "verbatim" used to stand here and was wrong
# (measured 2026-09-03: upstream carries 75 selectors, this catalog 63 --
# 46 packages + 15 capabilities + 2 features). NEITHER NUMBER IS MAINTAINED BY
# HAND: the catalog's own is what the run reports, and both are one command
# apart -- `grep -c "^    '"` over each of the three tables below. A count
# written into prose froze here once already, on the same day it was measured,
# because selectors were added after it. What is
# left out is left out on purpose -- Calculator, Store, Terminal, Snipping Tool,
# OpenSSH, Remote Desktop, Maps, Media Features, classic Notepad are things a
# guest is likelier to want than not. Selector strings themselves stay verbatim;
# only the choice of which ones to carry is ours.
# --------------------------------------------------------------------------- #

$Packages = [ordered]@{
    'Microsoft.Microsoft3DViewer'            = 'Windows 10'
    'Microsoft.BingSearch'                   = 'Windows 11 24H2'
    'Microsoft.WindowsCamera'                = 'Windows 10, Windows 11'
    'Clipchamp.Clipchamp'                    = 'Windows 11'
    'Microsoft.Copilot'                      = 'Windows 11 25H2'
    'Microsoft.549981C3F5F10'                = 'Windows 10, Windows 11'
    'Microsoft.Windows.DevHome'              = 'Windows 11 24H2'
    'MicrosoftCorporationII.MicrosoftFamily' = 'Windows 11'
    'Microsoft.WindowsFeedbackHub'           = 'Windows 10, Windows 11'
    'Microsoft.Edge.GameAssist'              = 'Windows 11 27902.1000'
    'Microsoft.GetHelp'                      = 'Windows 10, Windows 11'
    'microsoft.windowscommunicationsapps'    = 'Windows 10, Windows 11'
    'Microsoft.MixedReality.Portal'          = 'Windows 10'
    'Microsoft.ZuneVideo'                    = 'Windows 10, Windows 11'
    'Microsoft.BingNews'                     = 'Windows 11'
    'Microsoft.WindowsNotepad'               = 'Windows 11'
    'Microsoft.MicrosoftOfficeHub'           = 'Windows 10, Windows 11'
    'Microsoft.Office.OneNote'               = 'Windows 10'
    'Microsoft.OutlookForWindows'            = 'Windows 11 24H2'
    'Microsoft.Paint'                        = 'Windows 11'
    'Microsoft.MSPaint'                      = 'Windows 10'
    'Microsoft.People'                       = 'Windows 10, Windows 11'
    'Microsoft.Windows.Photos'               = 'Windows 10, Windows 11'
    'Microsoft.PowerAutomateDesktop'         = 'Windows 11'
    'MicrosoftCorporationII.QuickAssist'     = 'Windows 11'
    'Microsoft.SkypeApp'                     = 'Windows 10'
    'Microsoft.MicrosoftSolitaireCollection' = 'Windows 10, Windows 11'
    'Microsoft.Getstarted'                   = 'Windows 10, Windows 11'
    'Microsoft.Todos'                        = 'Windows 11'
    'Microsoft.WindowsSoundRecorder'         = 'Windows 10, Windows 11'
    'Microsoft.Wallet'                       = 'Windows 10'
    'Microsoft.BingWeather'                  = 'Windows 10, Windows 11'
    'Microsoft.ZuneMusic'                    = 'Windows 10, Windows 11'
    'Microsoft.YourPhone'                    = 'Windows 10, Windows 11'
    # Added 2026-09-03 after a guest was walked by hand and these were still
    # there. Selectors and AppliesTo are upstream's, verbatim; only the decision
    # to carry them is this repo's (user's call: Xbox, Teams, Sticky Notes,
    # Clock). Upstream's "Xbox Apps" is seven selectors, not one -- removing
    # only GamingApp leaves the overlay and the identity provider behind.
    'Microsoft.GamingApp'                    = 'Windows 11'
    'Microsoft.XboxApp'                      = 'Windows 10'
    'Microsoft.XboxGameOverlay'              = 'Windows 10, Windows 11'
    'Microsoft.XboxGamingOverlay'            = 'Windows 10, Windows 11'
    'Microsoft.XboxIdentityProvider'         = 'Windows 10, Windows 11'
    'Microsoft.XboxSpeechToTextOverlay'      = 'Windows 10, Windows 11'
    'Microsoft.Xbox.TCUI'                    = 'Windows 10, Windows 11'
    'MSTeams'                                = 'Windows 11'
    'MicrosoftTeams'                         = 'Windows 11'
    'Microsoft.MicrosoftStickyNotes'         = 'Windows 10, Windows 11'
    'Microsoft.WindowsAlarms'                = 'Windows 10, Windows 11'
    # NOT upstream's -- Bloatware.json has no CrossDevice entry. Added on the
    # user's call, and unlike the rest of this block it was MEASURED first
    # (2026-09-03, win11-nvme 25H2, package 1.26071.84.0), because "close to a
    # system component" was the reason it had been left out: provisioned with
    # DisplayName exactly 'MicrosoftWindows.CrossDevice' so the loop's -eq test
    # hits it, NonRemovable=False, and the loop's own call
    # (Remove-AppxProvisionedPackage -AllUsers -Online) took both the
    # provisioned entry and the per-user install 1 -> 0. Guest stayed healthy
    # afterwards: explorer and StartMenuExperienceHost alive, zero System-log
    # errors in the following ten minutes.
    'MicrosoftWindows.CrossDevice'           = 'Windows 11'
}

$Capabilities = [ordered]@{
    'Hello.Face.18967'                 = 'Windows 10'
    'Hello.Face.Migration.18967'       = 'Windows 10'
    'Hello.Face.20134'                 = 'Windows 11'
    'Language.Handwriting'             = 'Windows 10, Windows 11'
    'Browser.InternetExplorer'         = 'Windows 10, Windows 11'
    'MathRecognizer'                   = 'Windows 10, Windows 11'
    'OneCoreUAP.OneSync'               = 'Windows 10, Windows 11'
    'Microsoft.Windows.MSPaint'        = 'Windows 10'
    'Microsoft.Windows.PowerShell.ISE' = 'Windows 10, Windows 11'
    'App.Support.QuickAssist'          = 'Windows 10'
    'Language.Speech'                  = 'Windows 10, Windows 11'
    'Language.TextToSpeech'            = 'Windows 10, Windows 11'
    'App.StepsRecorder'                = 'Windows 10, Windows 11'
    'Media.WindowsMediaPlayer'         = 'Windows 10, Windows 11'
    'Microsoft.Windows.WordPad'        = 'Windows 10, Windows 11'
}

$Features = [ordered]@{
    'MicrosoftWindowsPowerShellV2Root' = 'Windows 10, Windows 11'
    'Recall'                           = 'Windows 11 24H2'
}

# --------------------------------------------------------------------------- #
# the three removal loops -- modifier/Bloatware.cs, one Remover<T> each
# --------------------------------------------------------------------------- #

function Invoke-Removal([string]$Type, $Catalog, [scriptblock]$Get, [scriptblock]$Test, [scriptblock]$Remove) {
    $installed = @()
    try { $installed = @(& $Get) }
    catch { Emit ([ordered]@{ step = 'fatal'; where = "$Type get"; error = "$_" }); return }
    foreach ($selector in $Catalog.Keys) {
        $r = [ordered]@{ step = $Type; selector = $selector; applies = $Catalog[$selector] }
        $found = @($installed | Where-Object { & $Test $_ $selector })
        if ($found.Count -gt 0) {
            $Error.Clear()
            $null = $found | & $Remove
            if ($? -and $Error.Count -eq 0) { $r.result = 'removed' }
            else { $r.result = 'not removed'; $r.error = "$($Error[0])" }
        } else {
            $r.result = 'not installed'
        }
        Emit $r
    }
}

function Invoke-Bloatware {
    Invoke-Removal -Type 'package' -Catalog $Packages `
        -Get { Get-AppxProvisionedPackage -Online } `
        -Test { param($p, $s) $p.DisplayName -eq $s } `
        -Remove { process { $_ | Remove-AppxProvisionedPackage -AllUsers -Online -ErrorAction Continue } }

    Invoke-Removal -Type 'capability' -Catalog $Capabilities `
        -Get { Get-WindowsCapability -Online | Where-Object -Property 'State' -NotIn -Value @('NotPresent', 'Removed') } `
        -Test { param($c, $s) ($c.Name -split '~')[0] -eq $s } `
        -Remove { process { $_ | Remove-WindowsCapability -Online -ErrorAction Continue } }

    Invoke-Removal -Type 'feature' -Catalog $Features `
        -Get { Get-WindowsOptionalFeature -Online | Where-Object -Property 'State' -NotIn -Value @('Disabled', 'DisabledWithPayloadRemoved') } `
        -Test { param($f, $s) $f.FeatureName -eq $s } `
        -Remove { process { $_ | Disable-WindowsOptionalFeature -Online -Remove -NoRestart -ErrorAction Continue } }
}

# --------------------------------------------------------------------------- #
# the custom steps -- Bloatware.cs, the CustomBloatwareStep cases, specialize half
# --------------------------------------------------------------------------- #

function Invoke-CustomSteps {
    # RemoveOneDrive: the installer stub and the Default profile's shortcut.
    foreach ($p in @(
            'C:\Users\Default\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\OneDrive.lnk',
            'C:\Windows\System32\OneDriveSetup.exe',
            'C:\Windows\SysWOW64\OneDriveSetup.exe')) {
        $existed = [System.IO.File]::Exists($p)
        if ($existed) { Remove-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue }
        Emit ([ordered]@{ step = 'file-delete'; group = 'onedrive'; path = $p; existed = $existed; gone = (-not [System.IO.File]::Exists($p)) })
    }
    # RemoveNotepad: hand .txt back to the classic notepad.exe.
    Set-Reg -Group 'notepad' -Key 'HKCR\.txt\ShellNew' -Name 'ItemName' -Type 'REG_EXPAND_SZ' -Data '@C:\Windows\system32\notepad.exe,-470' | Out-Null
    Set-Reg -Group 'notepad' -Key 'HKCR\.txt\ShellNew' -Name 'NullFile' -Type 'REG_SZ' | Out-Null
    Set-Reg -Group 'notepad' -Key 'HKCR\txtfilelegacy' -Name 'FriendlyTypeName' -Type 'REG_EXPAND_SZ' -Data '@C:\Windows\system32\notepad.exe,-469' | Out-Null
    Set-Reg -Group 'notepad' -Key 'HKCR\txtfilelegacy' -Type 'REG_SZ' -Data 'Text Document' | Out-Null
    # RemoveOutlook / RemoveDevHome: the OOBE update orchestrator's re-install hooks.
    Remove-RegKey -Group 'outlook' -Key 'HKLM\Software\Microsoft\WindowsUpdate\Orchestrator\UScheduler_Oobe\OutlookUpdate'
    Remove-RegKey -Group 'devhome' -Key 'HKLM\Software\Microsoft\WindowsUpdate\Orchestrator\UScheduler_Oobe\DevHomeUpdate'
}

# --------------------------------------------------------------------------- #
# B. system tweaks -- modifier/Optimizations.cs, the specialize-pass lines
# --------------------------------------------------------------------------- #

$MoveActiveHoursXml = @'
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
	<Triggers>
		<BootTrigger>
			<Repetition>
				<Interval>PT4H</Interval>
				<StopAtDurationEnd>false</StopAtDurationEnd>
			</Repetition>
			<Enabled>true</Enabled>
		</BootTrigger>
		<RegistrationTrigger>
			<Repetition>
				<Interval>PT4H</Interval>
				<StopAtDurationEnd>false</StopAtDurationEnd>
			</Repetition>
			<Enabled>true</Enabled>
		</RegistrationTrigger>
	</Triggers>
	<Principals>
		<Principal id="Author">
			<UserId>S-1-5-19</UserId>
			<RunLevel>LeastPrivilege</RunLevel>
		</Principal>
	</Principals>
	<Settings>
		<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
		<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
		<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
		<AllowHardTerminate>true</AllowHardTerminate>
		<StartWhenAvailable>false</StartWhenAvailable>
		<RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
		<IdleSettings>
			<StopOnIdleEnd>true</StopOnIdleEnd>
			<RestartOnIdle>false</RestartOnIdle>
		</IdleSettings>
		<AllowStartOnDemand>true</AllowStartOnDemand>
		<Enabled>true</Enabled>
		<Hidden>false</Hidden>
		<RunOnlyIfIdle>false</RunOnlyIfIdle>
		<WakeToRun>false</WakeToRun>
		<ExecutionTimeLimit>PT72H</ExecutionTimeLimit>
		<Priority>7</Priority>
	</Settings>
	<Actions Context="Author">
		<Exec>
			<Command>%windir%\System32\conhost.exe</Command>
			<Arguments>--headless %windir%\System32\WindowsPowerShell\v1.0\powershell.exe -WindowStyle Hidden -NoProfile -NonInteractive -Command "$p = @{ LiteralPath = 'Registry::HKLM\Software\Microsoft\WindowsUpdate\UX\Settings'; Type = 'DWord'; }; $h = [datetime]::Now.Hour; Set-ItemProperty @p -Name 'ActiveHoursStart' -Value (($h + 23) % 24); Set-ItemProperty @p -Name 'ActiveHoursEnd' -Value (($h + 11) % 24); Set-ItemProperty @p -Name 'SmartActiveHoursState' -Value 0;"</Arguments>
		</Exec>
	</Actions>
</Task>
'@

function Invoke-Tweaks {
    # Smart App Control -- one way: the generator warns it cannot be turned back
    # on without a reinstall, and this is the reinstall.
    Set-Reg -Group 'sac' -Key 'HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy' -Name 'VerifiedAndReputablePolicyState' -Data 0 | Out-Null
    # SmartScreen (Explorer + the Windows Security "app & browser control" half).
    # HideSystray sits in this block upstream; here it waits for the Defender
    # verdict on the host -- see the header.
    Set-Reg -Group 'smartscreen' -Key 'HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer' -Name 'SmartScreenEnabled' -Type 'REG_SZ' -Data 'Off' | Out-Null
    foreach ($n in 'ServiceEnabled', 'NotifyMalicious', 'NotifyPasswordReuse', 'NotifyUnsafeApp') {
        Set-Reg -Group 'smartscreen' -Key 'HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\WTDS\Components' -Name $n -Data 0 | Out-Null
    }
    Set-Reg -Group 'longpaths' -Key 'HKLM\SYSTEM\CurrentControlSet\Control\FileSystem' -Name 'LongPathsEnabled' -Data 1 | Out-Null
    # Device encryption. Microsoft, "BitLocker overview" (ms.date 2026-08-24),
    # "Disable device encryption": HKLM\SYSTEM\CurrentControlSet\Control\BitLocker
    # PreventDeviceEncryption REG_DWORD 0x1. Measured need on this machine
    # 2026-09-02: the fresh --secure-boot install came up encrypted with a clear
    # key, born during OOBE, and the same page says a later Secure Boot turn-on
    # triggers it too -- which is what happened to win11-test.
    Set-Reg -Group 'bitlocker' -Key 'HKLM\SYSTEM\CurrentControlSet\Control\BitLocker' -Name 'PreventDeviceEncryption' -Data 1 | Out-Null
    Set-Reg -Group 'wpbt' -Key 'HKLM\System\CurrentControlSet\Control\Session Manager' -Name 'DisableWpbtExecution' -Data 1 | Out-Null
    # Policy CSP "Experience/AllowWindowsConsumerFeatures" lists this as
    # Enterprise/Education only (Pro: no). Written because the generator writes
    # it and it costs nothing; its effect on Pro is not claimed.
    Set-Reg -Group 'consumer' -Key 'HKLM\Software\Policies\Microsoft\Windows\CloudContent' -Name 'DisableWindowsConsumerFeatures' -Data 1 | Out-Null
    Set-Reg -Group 'faststartup' -Key 'HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Power' -Name 'HiberbootEnabled' -Data 0 | Out-Null
    # Windows Update: no automatic reboot with a user logged on, and the
    # generator's task that keeps active hours around the current hour.
    Set-Reg -Group 'wu-reboot' -Key 'HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name 'AUOptions' -Data 4 | Out-Null
    Set-Reg -Group 'wu-reboot' -Key 'HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name 'NoAutoRebootWithLoggedOnUsers' -Data 1 | Out-Null
    $task = $null
    try { $task = Register-ScheduledTask -TaskName 'MoveActiveHours' -Xml $MoveActiveHoursXml -ErrorAction Stop } catch { Emit ([ordered]@{ step = 'task-register'; name = 'MoveActiveHours'; ok = $false; error = "$_" }) }
    if ($task) {
        $back = Get-ScheduledTask -TaskName 'MoveActiveHours' -ErrorAction SilentlyContinue
        Emit ([ordered]@{ step = 'task-register'; name = 'MoveActiveHours'; ok = ($null -ne $back); state = "$($back.State)" })
    }
    # Windows Update: feature updates deferred, drivers left to nvidia.ps1.
    # Values from Microsoft, "Configure Windows Update client policies"
    # (registry, HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate).
    Set-Reg -Group 'wu-defer' -Key 'HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate' -Name 'DeferFeatureUpdates' -Data 1 | Out-Null
    Set-Reg -Group 'wu-defer' -Key 'HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate' -Name 'DeferFeatureUpdatesPeriodInDays' -Data 365 | Out-Null
    Set-Reg -Group 'wu-defer' -Key 'HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate' -Name 'ExcludeWUDriversInQualityUpdate' -Data 1 | Out-Null
    # System sounds, the machine half; the per-user half is in the DefaultUser phase.
    Set-Reg -Group 'sounds' -Key 'HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\LogonUI\BootAnimation' -Name 'DisableStartupSound' -Data 1 | Out-Null
    Set-Reg -Group 'sounds' -Key 'HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\EditionOverrides' -Name 'UserSetting_DisableStartupSound' -Data 1 | Out-Null
    # Last access time stamps: written with fsutil, read back with fsutil.
    & fsutil.exe behavior set disableLastAccess 1 2>&1 | Out-Null
    $rc = $LASTEXITCODE
    $q = (& fsutil.exe behavior query disableLastAccess 2>&1 | Out-String)
    Emit ([ordered]@{ step = 'cmd'; group = 'lastaccess'; rc = $rc; got = $q.Trim(); ok = ($q -match '=\s*1') })
    # Device-associated apps.
    Set-Reg -Group 'deviceapps' -Key 'HKLM\Software\Microsoft\Windows\CurrentVersion\Device Metadata' -Name 'PreventDeviceMetadataFromNetwork' -Data 1 | Out-Null
    Set-Reg -Group 'deviceapps' -Key 'HKLM\Software\Microsoft\Windows\CurrentVersion\Device Installer' -Name 'DisableCoInstallers' -Data 1 | Out-Null
    # Process creation auditing with command lines: the one cheap trail left
    # when three reputation-based protections are off.
    & auditpol.exe /set /subcategory:"{0CCE922B-69AE-11D9-BED3-505054503030}" /success:enable /failure:enable 2>&1 | Out-Null
    $rc = $LASTEXITCODE
    $q = (& auditpol.exe /get /subcategory:"{0CCE922B-69AE-11D9-BED3-505054503030}" /r 2>&1 | Out-String)
    Emit ([ordered]@{ step = 'cmd'; group = 'audit'; rc = $rc; got = ($q -split "`n" | Select-Object -Last 2 | Out-String).Trim(); ok = ($q -match 'Success and Failure') })
    Set-Reg -Group 'audit' -Key 'HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit' -Name 'ProcessCreationIncludeCmdLine_Enabled' -Data 1 | Out-Null
    # Start's pinned grid, emptied. Removing an app does NOT remove its pin:
    # the tile survives as a "download from the Store" stub, so a guest whose
    # apps are gone still LOOKS full -- measured 2026-09-03, a user read the
    # pinned grid as the app list and every name on it was already uninstalled.
    #
    # NOT Set-Reg, and the exception is measured (2026-09-03, this machine):
    # reg.exe EATS the double quotes out of the value. Asked for
    # {"pinnedList":[]} it stores {pinnedList:[]} and exits 0 -- invalid JSON,
    # no error, and the policy is silently dead. Upstream uses Set-ItemProperty
    # for this one value and that is why. Readback stays, because the whole
    # point of Set-Reg is the readback and this path must not lose it.
    #
    # MEASURED 2026-09-03, AND IT DOES NOT WORK. The stamp that stood here
    # asked the next install round whether the pins come up empty. That round
    # ran (win11-test, --secure-boot --debloat --disable-defender, fresh
    # install, 6m21s rc=0) and the answer is no: the value landed byte for byte
    # ($spGot -ceq $spWant came back True, so reg.exe's quote-eating is not in
    # play), specialize wrote it BEFORE the profile existed (C:\Users\pars
    # created 11:08:12, after the pass), and Start still came up with twelve
    # tiles -- among them XBOX and Clock, both uninstalled by this very script.
    # So the readback below reports ok=True for a policy that changes nothing,
    # which is the one thing a reader has to know before trusting that line.
    #
    # WHAT WAS SEEN NEXT TO IT, AND IS NOT A MECHANISM CLAIM. Under
    # PolicyManager\current\device there are two areas: knobs, holding 98
    # values Windows put there, and Start, holding only this one value. None of
    # the seven enrollments under PolicyManager\providers registers a Start
    # area. Whether that registration is what is missing was NOT measured --
    # what was observed is only its absence.
    #
    # WE ARE NOT ALONE IN THIS, AND UPSTREAM HAS A ONE-LINE CANDIDATE. Reading
    # upstream settled that the copy here is faithful -- resource/SetStartPins.ps1
    # writes this path, this value, with Set-ItemProperty, invoked from
    # SpecializeScript.InvokeFile, i.e. the same pass. Nothing was left out. What
    # upstream also has is PR #411, "Fix start menu pins not working on
    # 26200.8521 and newer", open and mergeable, adding one value next to it:
    # ConfigureStartPins_ProviderSet = 1 (DWORD). The image measured above is
    # 26200.8875, past that boundary. That suffix is PolicyManager's marker that
    # a provider set the policy, which is the same gap the observation above ran
    # into from the other side.
    #
    # MEASURED THE SAME DAY, AND IT WORKS. The line went in as someone else's
    # claim from an unmerged PR, so it was stamped rather than believed; the
    # round that settles it ran an hour later. Same guest, same flags, same
    # image, one DWORD of difference: registry writes 70 -> 71 with all 71 read
    # back, and Start opened with NO pinned section at all -- straight to
    # Recommended and All -- where the round before it had twelve tiles, seven
    # of them stubs for apps this script had removed. So the grid is empty
    # because of this line, and the readback on the value above is worth
    # trusting again.
    #
    # Scope, since one image is not every image: 25H2 26200.8875 Professional,
    # one machine, n=1 per arm -- but the arms were BUILT, not found, and no
    # other difference between them has a name.
    #
    # Two things remain known from before: the sibling path
    # HKLM\Software\Policies\Microsoft\Windows\Explorer\ConfigureStartPins is
    # NOT the one Start reads (written live, Explorer restarted, pins stayed),
    # and this is a provisioning-time lever -- applied to a profile that
    # already exists it changes nothing, which is why upstream runs it in
    # specialize and so do we.
    $spKey = 'Registry::HKLM\SOFTWARE\Microsoft\PolicyManager\current\device\Start'
    $spWant = '{"pinnedList":[]}'
    New-Item -Path $spKey -ItemType 'Directory' -Force -ErrorAction SilentlyContinue | Out-Null
    Set-ItemProperty -LiteralPath $spKey -Name 'ConfigureStartPins' -Value $spWant -Type 'String' -ErrorAction SilentlyContinue
    $spGot = (Get-ItemProperty -LiteralPath $spKey -Name 'ConfigureStartPins' -ErrorAction SilentlyContinue).ConfigureStartPins
    Emit ([ordered]@{ step = 'reg'; group = 'startpins'; key = $spKey; name = 'ConfigureStartPins';
        type = 'REG_SZ'; want = $spWant; got = $spGot; rc = 0; ok = ($spGot -ceq $spWant) })
    # The DWORD has no quotes, so it goes through Set-Reg and keeps the readback.
    Set-Reg -Group 'startpins' -Key 'HKLM\SOFTWARE\Microsoft\PolicyManager\current\device\Start' -Name 'ConfigureStartPins_ProviderSet' -Data 1 | Out-Null
    # Edge: kept, quieted.
    Set-Reg -Group 'edge' -Key 'HKLM\Software\Policies\Microsoft\Edge' -Name 'HideFirstRunExperience' -Data 1 | Out-Null
    Set-Reg -Group 'edge' -Key 'HKLM\Software\Policies\Microsoft\Edge\Recommended' -Name 'BackgroundModeEnabled' -Data 0 | Out-Null
    Set-Reg -Group 'edge' -Key 'HKLM\Software\Policies\Microsoft\Edge\Recommended' -Name 'StartupBoostEnabled' -Data 0 | Out-Null
    # Windows.old: only an empty one goes (rmdir refuses a non-empty directory).
    $existed = Test-Path -LiteralPath 'C:\Windows.old'
    if ($existed) { & cmd.exe /c 'rmdir C:\Windows.old' 2>&1 | Out-Null }
    Emit ([ordered]@{ step = 'cmd'; group = 'windows.old'; existed = $existed; gone = (-not (Test-Path -LiteralPath 'C:\Windows.old')) })
    # Hidden junction points, the machine-wide half (the generator does this at
    # first logon; nothing here needs a profile). rmdir removes a junction and
    # never its target, which is why it is used instead of Remove-Item.
    $links = @(
        Get-ChildItem -LiteralPath 'C:\' -Force -ErrorAction SilentlyContinue
        Get-ChildItem -LiteralPath 'C:\Users' -Force -ErrorAction SilentlyContinue
        Get-ChildItem -LiteralPath 'C:\Users\Default' -Force -Recurse -Depth 2 -ErrorAction SilentlyContinue
        Get-ChildItem -LiteralPath 'C:\Users\Public' -Force -Recurse -Depth 2 -ErrorAction SilentlyContinue
        Get-ChildItem -LiteralPath 'C:\ProgramData' -Force -ErrorAction SilentlyContinue
    ) | Where-Object { $_.PSIsContainer -and $_.Attributes.HasFlag([System.IO.FileAttributes]::ReparsePoint) }
    $removed = 0
    foreach ($l in $links) {
        & cmd.exe /c "rmdir `"$($l.FullName)`"" 2>&1 | Out-Null
        if (-not (Test-Path -LiteralPath $l.FullName)) { $removed++ }
    }
    Emit ([ordered]@{ step = 'cmd'; group = 'junctions'; found = @($links).Count; removed = $removed; ok = ($removed -eq @($links).Count) })
}

# --------------------------------------------------------------------------- #
# C. telemetry -- Microsoft's pages, not the generator (which has none of this)
# --------------------------------------------------------------------------- #

function Invoke-Telemetry {
    # Policy CSP "System": AllowTelemetry / LimitDumpCollection /
    # LimitDiagnosticLogCollection, all under
    # Software\Policies\Microsoft\Windows\DataCollection (ms.date 2026-02-27).
    # 1 = Required: 0 is Enterprise/Education/Server only and "equivalent to 1"
    # elsewhere, per the same page.
    $dc = 'HKLM\Software\Policies\Microsoft\Windows\DataCollection'
    Set-Reg -Group 'telemetry' -Key $dc -Name 'AllowTelemetry' -Data 1 | Out-Null
    Set-Reg -Group 'telemetry' -Key $dc -Name 'LimitDumpCollection' -Data 1 | Out-Null
    Set-Reg -Group 'telemetry' -Key $dc -Name 'LimitDiagnosticLogCollection' -Data 1 | Out-Null
    # Policy CSP "Experience/DoNotShowFeedbackNotifications": same key, value
    # DoNotShowFeedbackNotifications (ms.date 2026-06-22).
    Set-Reg -Group 'telemetry' -Key $dc -Name 'DoNotShowFeedbackNotifications' -Data 1 | Out-Null
    # Policy CSP "Privacy/DisableAdvertisingId": Software\Policies\Microsoft\
    # Windows\AdvertisingInfo, DisabledByGroupPolicy.
    Set-Reg -Group 'telemetry' -Key 'HKLM\Software\Policies\Microsoft\Windows\AdvertisingInfo' -Name 'DisabledByGroupPolicy' -Data 1 | Out-Null
    # Policy CSP "Privacy/EnableActivityFeed": Software\Policies\Microsoft\
    # Windows\System, EnableActivityFeed, 0 = apps cannot publish activities.
    Set-Reg -Group 'telemetry' -Key 'HKLM\Software\Policies\Microsoft\Windows\System' -Name 'EnableActivityFeed' -Data 0 | Out-Null
    # Delivery Optimization: key from Policy CSP "DeliveryOptimization"
    # (SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization), value name in
    # the DO reference's own example (…\DeliveryOptimization\DORestrictPeer
    # SelectionBy) -- the ADMX values carry the DO prefix. 0 = HTTP only, no
    # peering. Consumption is read back on the host with Get-DOConfig.
    Set-Reg -Group 'telemetry' -Key 'HKLM\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization' -Name 'DODownloadMode' -Data 0 | Out-Null
    # The Connected User Experiences and Telemetry service itself. Read back as
    # a service, not as a registry value.
    try {
        Stop-Service -Name 'DiagTrack' -Force -ErrorAction SilentlyContinue
        Set-Service -Name 'DiagTrack' -StartupType Disabled -ErrorAction Stop
    } catch { Emit ([ordered]@{ step = 'service'; name = 'DiagTrack'; ok = $false; error = "$_" }); return }
    $s = Get-ServiceStart 'DiagTrack'
    Emit ([ordered]@{ step = 'service'; name = 'DiagTrack'; want = 'Disabled'; got = $s; ok = ($s.start -eq 'Disabled') })
    # CEIP scheduled tasks: whatever is in the folder of that name, disabled
    # and read back. The folder name is the source; the task list is the guest's.
    $tasks = @(Get-ScheduledTask -TaskPath '\Microsoft\Windows\Customer Experience Improvement Program\' -ErrorAction SilentlyContinue)
    foreach ($t in $tasks) {
        $null = $t | Disable-ScheduledTask -ErrorAction SilentlyContinue
        $back = Get-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName -ErrorAction SilentlyContinue
        Emit ([ordered]@{ step = 'task-disable'; path = $t.TaskPath; name = $t.TaskName; got = "$($back.State)"; ok = ("$($back.State)" -eq 'Disabled') })
    }
    if ($tasks.Count -eq 0) { Emit ([ordered]@{ step = 'task-disable'; path = '\Microsoft\Windows\Customer Experience Improvement Program\'; name = ''; got = 'no tasks'; ok = $true }) }
}

# --------------------------------------------------------------------------- #
# the Default User hive -- runs in the child process, HKU\DefaultUser loaded
# --------------------------------------------------------------------------- #

function Invoke-DefaultUser {
    $hku = 'HKU\DefaultUser'
    if (-not (Test-Path -LiteralPath "Registry::$hku")) {
        Emit ([ordered]@{ step = 'fatal'; where = 'defaultuser'; error = 'HKU\DefaultUser is not loaded' }); return
    }
    # SmartScreen, the per-user half (Edge and the Store apps' web content check).
    Set-Reg -Group 'smartscreen' -Key "$hku\Software\Microsoft\Edge\SmartScreenEnabled" -Data 0 | Out-Null
    Set-Reg -Group 'smartscreen' -Key "$hku\Software\Microsoft\Edge\SmartScreenPuaEnabled" -Data 0 | Out-Null
    Set-Reg -Group 'smartscreen' -Key "$hku\Software\Microsoft\Windows\CurrentVersion\AppHost" -Name 'EnableWebContentEvaluation' -Data 0 | Out-Null
    Set-Reg -Group 'smartscreen' -Key "$hku\Software\Microsoft\Windows\CurrentVersion\AppHost" -Name 'PreventOverride' -Data 0 | Out-Null
    # App suggestions / Content Delivery Manager (Optimizations.cs, the 17 names).
    foreach ($n in 'ContentDeliveryAllowed', 'FeatureManagementEnabled', 'OEMPreInstalledAppsEnabled',
        'PreInstalledAppsEnabled', 'PreInstalledAppsEverEnabled', 'SilentInstalledAppsEnabled',
        'SoftLandingEnabled', 'SubscribedContentEnabled', 'SubscribedContent-310093Enabled',
        'SubscribedContent-338387Enabled', 'SubscribedContent-338388Enabled',
        'SubscribedContent-338389Enabled', 'SubscribedContent-338393Enabled',
        'SubscribedContent-353694Enabled', 'SubscribedContent-353696Enabled',
        'SubscribedContent-353698Enabled', 'SystemPaneSuggestionsEnabled') {
        Set-Reg -Group 'cdm' -Key "$hku\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager" -Name $n -Data 0 | Out-Null
    }
    # Enhance pointer precision off (three REG_SZ zeros, as the generator writes them).
    foreach ($n in 'MouseSpeed', 'MouseThreshold1', 'MouseThreshold2') {
        Set-Reg -Group 'mouse' -Key "$hku\Control Panel\Mouse" -Name $n -Type 'REG_SZ' -Data '0' | Out-Null
    }
    # RemoveOneDrive, the per-user half: the Run entry that would re-launch the stub.
    $key = "$hku\Software\Microsoft\Windows\CurrentVersion\Run"
    $had = (Get-RegData -Key $key -Name 'OneDriveSetup')
    if ($null -ne $had) { & reg.exe delete $key /v OneDriveSetup /f 2>&1 | Out-Null }
    $now = (Get-RegData -Key $key -Name 'OneDriveSetup')
    Emit ([ordered]@{ step = 'regvalue-delete'; group = 'onedrive'; key = $key; name = 'OneDriveSetup'; existed = ($null -ne $had); gone = ($null -eq $now); ok = ($null -eq $now) })
    # RemoveNotepad / RemoveCopilot / RemoveInternetExplorer, per-user halves.
    Set-Reg -Group 'notepad' -Key "$hku\Software\Microsoft\Notepad" -Name 'ShowStoreBanner' -Data 0 | Out-Null
    Set-Reg -Group 'copilot' -Key "$hku\Software\Policies\Microsoft\Windows\WindowsCopilot" -Name 'TurnOffWindowsCopilot' -Data 1 | Out-Null
    & reg.exe add "$hku\Software\Microsoft\Internet Explorer\LowRegistry\Audio\PolicyConfig\PropertyStore" /f 2>&1 | Out-Null
    $rc = $LASTEXITCODE
    & reg.exe query "$hku\Software\Microsoft\Internet Explorer\LowRegistry\Audio\PolicyConfig\PropertyStore" 2>$null | Out-Null
    Emit ([ordered]@{ step = 'regkey-add'; group = 'ie'; key = "$hku\Software\Microsoft\Internet Explorer\LowRegistry\Audio\PolicyConfig\PropertyStore"; rc = $rc; ok = ($LASTEXITCODE -eq 0) })
    # Tailored experiences: Policy CSP "Experience/AllowTailoredExperiences
    # WithDiagnosticData" is USER scope -- Software\Policies\Microsoft\Windows\
    # CloudContent, DisableTailoredExperiencesWithDiagnosticData -- so it goes
    # into the profile template, not HKLM.
    Set-Reg -Group 'telemetry' -Key "$hku\Software\Policies\Microsoft\Windows\CloudContent" -Name 'DisableTailoredExperiencesWithDiagnosticData' -Data 1 | Out-Null
    # System sounds, the per-user half: resource/TurnOffSystemSounds.ps1 against
    # the template hive, plus the scheme name the generator sets at first logon.
    # The provider is fine here -- this is the child process, whose handles die
    # before the parent unloads the hive.
    $excludes = @(Get-ChildItem -LiteralPath "Registry::$hku\AppEvents\EventLabels" -ErrorAction SilentlyContinue |
        Where-Object { ($_ | Get-ItemProperty).ExcludeFromCPL -eq 1 } |
        Select-Object -ExpandProperty PSChildName)
    $current = @(Get-ChildItem -Path "Registry::$hku\AppEvents\Schemes\Apps\*\*" -ErrorAction SilentlyContinue |
        Where-Object -Property PSChildName -NotIn $excludes |
        Get-ChildItem -Include '.Current' -ErrorAction SilentlyContinue)
    foreach ($c in $current) { Set-ItemProperty -LiteralPath $c.PSPath -Name '(Default)' -Value '' -ErrorAction SilentlyContinue }
    $left = @($current | Where-Object { (Get-ItemProperty -LiteralPath $_.PSPath).'(default)' })
    Emit ([ordered]@{ step = 'sounds'; group = 'sounds'; excluded = $excludes.Count; cleared = $current.Count; left = $left.Count; ok = ($left.Count -eq 0) })
    Set-Reg -Group 'sounds' -Key "$hku\AppEvents\Schemes" -Type 'REG_SZ' -Data '.None' | Out-Null
}

function Invoke-DefaultUserPhase {
    # Load, run the child, unload -- and read the unload back, because a hive
    # left loaded is a Default profile every later logon copies in a locked state.
    $out = (& reg.exe load HKU\DefaultUser C:\Users\Default\NTUSER.DAT 2>&1 | Out-String).Trim()
    $rc = $LASTEXITCODE
    Emit ([ordered]@{ step = 'hive'; action = 'load'; rc = $rc; ok = ($rc -eq 0); err = $(if ($rc -ne 0) { $out } else { $null }) })
    if ($rc -ne 0) { return }
    $child = Start-Process -FilePath "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
        -ArgumentList @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Phase', 'DefaultUser') `
        -Wait -PassThru -WindowStyle Hidden
    Emit ([ordered]@{ step = 'hive'; action = 'child'; rc = $child.ExitCode; ok = ($child.ExitCode -eq 0) })
    $rc = 1
    for ($i = 0; $i -lt 5 -and $rc -ne 0; $i++) {
        [GC]::Collect(); [GC]::WaitForPendingFinalizers()
        $out = (& reg.exe unload HKU\DefaultUser 2>&1 | Out-String).Trim()
        $rc = $LASTEXITCODE
        if ($rc -ne 0) { Start-Sleep -Seconds 2 }
    }
    Emit ([ordered]@{ step = 'hive'; action = 'unload'; rc = $rc; attempts = $i; ok = ($rc -eq 0); err = $(if ($rc -ne 0) { $out } else { $null }) })
}

# --------------------------------------------------------------------------- #
# Defender -- record, and attempt only where Tamper Protection is off. Header.
# --------------------------------------------------------------------------- #

function Invoke-Defender {
    $tp = $null
    try { $tp = (Get-MpComputerStatus -ErrorAction Stop).IsTamperProtected } catch { $tp = "unreadable: $_" }
    $before = Get-RegData -Key 'HKLM\SYSTEM\CurrentControlSet\Services\WinDefend' -Name 'Start'
    if ($tp -eq $true) {
        # Measured: on a default 25H2 the write is rejected and WinDefend stays
        # up. Recording that is honest; making six doomed writes is noise.
        Emit ([ordered]@{ step = 'defender'; action = 'skip'; reason = 'tamper-protection-active';
                WinDefend = (Get-ServiceStart 'WinDefend'); start_value = $before; tamper = $tp })
        return
    }
    # Tamper Protection off or unreadable -- an unmeasured config. Attempt the
    # offline-style edit against the live hive and read every write back.
    foreach ($s in 'Sense', 'WdBoot', 'WdFilter', 'WdNisDrv', 'WdNisSvc', 'WinDefend') {
        Set-Reg -Group 'defender' -Key "HKLM\SYSTEM\CurrentControlSet\Services\$s" -Name 'Start' -Data 4 | Out-Null
    }
    Emit ([ordered]@{ step = 'defender'; action = 'attempt'; reason = "tamper=$tp";
            WinDefend = (Get-ServiceStart 'WinDefend');
            start_value = (Get-RegData -Key 'HKLM\SYSTEM\CurrentControlSet\Services\WinDefend' -Name 'Start') })
}

# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

try {
    if ($Phase -eq 'DefaultUser') {
        Invoke-DefaultUser
        exit 0
    }
    $cv = Get-ItemProperty -LiteralPath 'Registry::HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue
    Emit ([ordered]@{ step = 'begin'; version = "$($cv.DisplayVersion) $($cv.CurrentBuild).$($cv.UBR)"; edition = "$($cv.EditionID)";
            packages = $Packages.Count; capabilities = $Capabilities.Count; features = $Features.Count })
    Invoke-Defender
    Invoke-Bloatware
    Invoke-CustomSteps
    Invoke-Tweaks
    Invoke-Telemetry
    Invoke-DefaultUserPhase
} catch {
    Emit ([ordered]@{ step = 'fatal'; where = 'main'; error = "$_"; at = "$($_.InvocationInfo.PositionMessage)" })
} finally {
    if ($Phase -eq 'All') {
        $elapsed = [int]((Get-Date) - $script:Started).TotalSeconds
        Emit ([ordered]@{ step = 'end'; seconds = $elapsed })
        Copy-Item -LiteralPath $script:Log -Destination 'C:\Users\Public\vfioctl-debloat.jsonl' -Force -ErrorAction SilentlyContinue
    }
}
exit 0
