# Run on Windows (PyInstaller cannot cross-compile). Produces dist\PyProctor\ and the installer.
param([string]$Version = "0.1.0")
$ErrorActionPreference = "Stop"

python -m pip install -r requirements.txt -r requirements-build.txt

# --onedir (not --onefile): faster start-up and far fewer antivirus false positives.
pyinstaller --noconfirm --clean --onedir --windowed --name PyProctor `
  --collect-submodules keyring run.py

& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" "/DAppVersion=$Version" installer\pyproctor.iss
Get-FileHash "dist-installer\PyProctor-Setup-$Version.exe" -Algorithm SHA256
