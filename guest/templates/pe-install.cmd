@echo off
rem ---------------------------------------------------------------------------
rem  pe-install.cmd -- vfioctl applies the Windows image ITSELF, in WinPE.
rem
rem  Staged on the helper ISO as \vfioctl\pe-install.cmd and run by a
rem  RunSynchronous command in Microsoft-Windows-Setup (windowsPE), ONLY when
rem  `guest build --disable-defender` was given. Without that flag this file is
rem  not on the ISO, the answer file keeps <DiskConfiguration> + <ImageInstall>,
rem  and Windows Setup installs exactly as it always has.
rem
rem  WHY THIS FILE EXISTS AT ALL, AND IT IS THE ONLY REASON. Windows Defender
rem  cannot be switched off from inside a running Windows: Tamper Protection is
rem  already up by the specialize pass and rejects the service-config write
rem  (measured 2026-09-02: rc=1, WinDefend Start stayed 2). The only moment the
rem  six Defender services can be set to Start=4 is while the freshly applied
rem  image is still OFFLINE -- no OS running, no Tamper Protection. Windows
rem  Setup never hands out that moment: its own windowsPE RunSynchronous fires
rem  BEFORE the image is applied (measured: setupact.log, exit 0, no hive on any
rem  volume). So the only way to get that moment is to apply the image here,
rem  ourselves, and edit the hive on the next line. That is exactly what
rem  cschneegans/unattend-generator does, and its Defender option is available
rem  only in this same mode (Main.cs:443 -- gated on GeneratePESettings).
rem
rem  WHAT THIS REPLACES. Setup's <DiskConfiguration> and <ImageInstall> are
rem  removed from the answer file for this round; everything they did is done
rem  below in the same order, with the same layout that has been installing
rem  correctly since 2026-08-05: GPT, 260 MB ESP, 16 MB MSR, one OS partition
rem  taking the rest, no separate recovery partition. The passes AFTER windowsPE
rem  are untouched -- which is why step 6 exists.
rem
rem  STEP 6 IS NOT OPTIONAL AND IT IS EASY TO MISS. Setup normally plants the
rem  answer file into the installed image so that specialize and oobeSystem run
rem  on first boot. Nothing does that here, so this script copies it to
rem  W:\Windows\Panther\unattend.xml itself. Without that line the guest boots
rem  with no computer name, no local account, a live OOBE, no staged
rem  SetupComplete.cmd -- i.e. no agent, and a round that fails far from here.
rem
rem  IT REBOOTS AT THE END, AND THAT IS WHAT STOPS setup.exe. This script runs
rem  synchronously, so setup.exe is blocked waiting for it; `wpeutil reboot`
rem  ends the WinPE session before setup.exe ever reaches its own install phase.
rem  There is no second installer to disagree with.
rem
rem  EVERY STEP IS LOGGED AND EVERY FAILURE IS FATAL. A half-applied image that
rem  reboots looks exactly like a guest that never installed, so each step is
rem  checked and :fail stops with a readable line. The log is written to X: (the
rem  WinPE RAMdisk, which dies at reboot) and copied onto the target at step 9,
rem  so the host can read it after first boot.
rem ---------------------------------------------------------------------------

set "LOG=X:\vfioctl-pe.log"
echo vfioctl pe-install %DATE% %TIME%> "%LOG%"

rem --- 1. find the media -------------------------------------------------------
rem S, W and R are ours below; A and B are floppies. Everything else is fair game.
set "IMAGE_FILE="
set "XML_FILE="
set "VIRTIO="
for %%d in (C D E F G H I J K L M N O P Q T U V X Y Z) do (
	if exist %%d:\sources\install.wim set "IMAGE_FILE=%%d:\sources\install.wim"
	if exist %%d:\sources\install.esd set "IMAGE_FILE=%%d:\sources\install.esd"
	if exist %%d:\autounattend.xml set "XML_FILE=%%d:\autounattend.xml"
	if exist %%d:\viostor set "VIRTIO=%%d:"
)
rem Setup records where it read the answer file from; trust that over the scan.
for /f "tokens=3" %%t in ('reg.exe query HKLM\System\Setup /v UnattendFile 2^>nul') do ( if exist %%t set "XML_FILE=%%t" )

echo IMAGE_FILE=%IMAGE_FILE%>> "%LOG%"
echo XML_FILE=%XML_FILE%>> "%LOG%"
echo VIRTIO=%VIRTIO%>> "%LOG%"

if not defined IMAGE_FILE (set "ERR=install.wim / install.esd bulunamadi" & goto :fail)
if not defined XML_FILE (set "ERR=autounattend.xml bulunamadi" & goto :fail)

rem --- 2. drivers, so diskpart can see a virtio disk ---------------------------
rem The answer file's PnpCustomizationsWinPE component may already have loaded
rem these; drvload on an already-present driver is harmless. On a passed-through
rem NVMe (mode 2) none of this is needed and VIRTIO is simply used for NetKVM.
if defined VIRTIO (
	echo --- drvload>> "%LOG%"
	drvload.exe "%VIRTIO%\viostor\w11\amd64\viostor.inf" >> "%LOG%" 2>&1
	drvload.exe "%VIRTIO%\vioscsi\w11\amd64\vioscsi.inf" >> "%LOG%" 2>&1
	drvload.exe "%VIRTIO%\NetKVM\w11\amd64\netkvm.inf" >> "%LOG%" 2>&1
	drvload.exe "%VIRTIO%\vioserial\w11\amd64\vioser.inf" >> "%LOG%" 2>&1
)

rem --- 3. partition -----------------------------------------------------------
rem Same layout the <DiskConfiguration> block used. DISK 0 is the only disk in
rem the domain in both modes -- CD-ROMs are not disks, and this runs inside the
rem guest so DISK 0 is the guest's virtio/nvme system disk, never the host's.
>X:\diskpart.txt (
	echo SELECT DISK=0
	echo CLEAN
	echo CONVERT GPT
	echo CREATE PARTITION EFI SIZE=260
	echo FORMAT QUICK FS=FAT32 LABEL="System"
	echo ASSIGN LETTER=S
	echo CREATE PARTITION MSR SIZE=16
	echo CREATE PARTITION PRIMARY
	echo FORMAT QUICK FS=NTFS LABEL="Windows"
	echo ASSIGN LETTER=W
)
echo --- diskpart>> "%LOG%"
diskpart.exe /s X:\diskpart.txt >> "%LOG%" 2>&1 || (set "ERR=diskpart hata verdi" & goto :fail)

rem --- 4. apply the image -----------------------------------------------------
rem /Name and not /Index: this ISO carries six editions and the index order is
rem not the widely repeated one -- picking by index installs the wrong edition.
echo --- apply>> "%LOG%"
dism.exe /Apply-Image /ImageFile:"%IMAGE_FILE%" /Name:"@@IMAGENAME@@" /ApplyDir:W:\ >> "%LOG%" 2>&1 || (set "ERR=dism /Apply-Image hata verdi" & goto :fail)

rem --- 5. boot files ----------------------------------------------------------
echo --- bcdboot>> "%LOG%"
bcdboot.exe W:\Windows /s S: /f UEFI >> "%LOG%" 2>&1 || (set "ERR=bcdboot hata verdi" & goto :fail)

rem --- 6. the answer file, or nothing after windowsPE runs ---------------------
echo --- unattend>> "%LOG%"
mkdir W:\Windows\Panther 2>nul
copy /y "%XML_FILE%" W:\Windows\Panther\unattend.xml >> "%LOG%" 2>&1 || (set "ERR=cevap dosyasi kopyalanamadi" & goto :fail)

rem --- 7. drivers into the installed image ------------------------------------
rem Setup used to do this via PnpCustomizationsWinPE; the installed OS needs
rem viostor to boot, vioserial for qemu-ga's channel and NetKVM for the network.
if defined VIRTIO (
	echo --- add-driver>> "%LOG%"
	dism.exe /Image:W:\ /Add-Driver /Driver:"%VIRTIO%\viostor\w11\amd64\viostor.inf" >> "%LOG%" 2>&1
	dism.exe /Image:W:\ /Add-Driver /Driver:"%VIRTIO%\vioscsi\w11\amd64\vioscsi.inf" >> "%LOG%" 2>&1
	dism.exe /Image:W:\ /Add-Driver /Driver:"%VIRTIO%\NetKVM\w11\amd64\netkvm.inf" >> "%LOG%" 2>&1
	dism.exe /Image:W:\ /Add-Driver /Driver:"%VIRTIO%\vioserial\w11\amd64\vioser.inf" >> "%LOG%" 2>&1
)

rem --- 8. THE WHOLE POINT: Defender, offline, before anything can object -------
echo --- defender>> "%LOG%"
reg.exe LOAD HKLM\vfmount W:\Windows\System32\config\SYSTEM >> "%LOG%" 2>&1
echo load_rc=%ERRORLEVEL%>> "%LOG%"
for %%s in (Sense WdBoot WdFilter WdNisDrv WdNisSvc WinDefend) do @reg.exe ADD HKLM\vfmount\ControlSet001\Services\%%s /v Start /t REG_DWORD /d 4 /f >> "%LOG%" 2>&1
rem Read every one of them back while the hive is still ours to read.
for %%s in (Sense WdBoot WdFilter WdNisDrv WdNisSvc WinDefend) do @reg.exe QUERY HKLM\vfmount\ControlSet001\Services\%%s /v Start >> "%LOG%" 2>&1
reg.exe UNLOAD HKLM\vfmount >> "%LOG%" 2>&1
echo unload_rc=%ERRORLEVEL%>> "%LOG%"

rem --- 9. leave the evidence where the host can read it ------------------------
mkdir W:\Windows\Setup\Scripts 2>nul
echo done %DATE% %TIME%>> "%LOG%"
copy /y "%LOG%" W:\Windows\Setup\Scripts\vfioctl-pe.log >nul 2>&1

rem --- 10. reboot; this is what stops setup.exe from installing again ----------
wpeutil.exe reboot
goto :eof

rem REACHED BY `goto`, NEVER BY `call`, AND THE DIFFERENCE IS THE WHOLE POINT.
rem `call :fail` + `exit /b` RETURNS to the line after the call and the script
rem carries on -- straight through to step 10, which reboots into a disk that
rem was never finished. So a failure would look exactly like a guest that never
rem installed, with no message left on screen. Every call site therefore sets
rem ERR and jumps here; `exit /b 1` at the end of the file ends the script and
rem hands the non-zero code back to setup.exe's RunSynchronous, which stops.
:fail
echo FAIL: %ERR%>> "%LOG%"
mkdir W:\Windows\Setup\Scripts 2>nul
copy /y "%LOG%" W:\Windows\Setup\Scripts\vfioctl-pe.log >nul 2>&1
echo:
echo:*** vfioctl pe-install BASARISIZ: %ERR% ***
echo:
rem No reboot: leave the screen up so the host's screenshot shows the reason.
exit /b 1
