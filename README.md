# DriveNest

**A home for all your cloud storage and drives.**

Open-source Windows cloud-drive manager built with Python, PySide6, Rclone and WinFsp.

**Status: development build.** See "What is and is not tested" before using real data.

## Get DriveNestSetup.exe

### Option A: let GitHub build it (no tools needed on your PC)
1. Create a GitHub repository and upload everything in this folder, including the hidden `.github` folder.
2. Open the **Actions** tab, choose **build-windows**, then **Run workflow**.
3. When the build step succeeds, download the **DriveNestSetup** artifact.
4. Check that the later "Real rclone, encryption and drive mount test" step is also green.
   The installer is uploaded before that test, so a download alone does not mean it passed.

### Option B: build on Windows 10/11 x64
Install Python 3.11+ (added to PATH) and Inno Setup 6.3+. In PowerShell, in this folder:

    Set-ExecutionPolicy -Scope Process Bypass
    .\scripts\build_windows.ps1

Output: `dist-installer\DriveNestSetup.exe`. People installing it need no Python or Rclone, and
WinFsp is installed automatically (Windows asks for administrator approval). It is unsigned, so
Windows SmartScreen may warn about it.

## Using it
1. **Add cloud account**: pick a provider, drive letter and cache mode, then **Connect**.
   Answer any setup questions; the defaults suit most accounts. Browser sign-in opens when needed.
2. Closing the window keeps drives connected in the tray. **Quit** disconnects them, and warns first
   if uploads are unfinished or cannot be checked.
3. **Settings** can start DriveNest in the tray when you sign in. Auto-mount accounts then reconnect.
4. Other providers: **Advanced setup** (rclone's own wizard), then **Import remote**.

Before shutting down or signing out of Windows, use **Quit** so you see any upload warning.

## Google sign-in for all users (one-time, by the project owner)
Add the repository secrets `DRIVENEST_GOOGLE_CLIENT_ID` and `DRIVENEST_GOOGLE_CLIENT_SECRET`
(Settings > Secrets and variables > Actions), then run the build again. Users do not need their own ID.
Never commit these values. A secret shipped in a desktop app can be extracted from it.
Google's limits and verification rules apply: https://rclone.org/drive/#making-your-own-client-id

## Architecture
| Module | File in `app/core/` |
|---|---|
| Cloud Manager | `cloud_manager.py` |
| Mount Manager | `mount_manager.py` |
| Process Manager | `process_manager.py`, `rclone_manager.py` |
| Configuration | `config_manager.py` |
| Security | `security_manager.py` |
| Updates (notify only) | `update_manager.py` |

Mounts run in the signed-in user's session (not a Windows service). One rclone process per drive.

## Data and security
- Settings: `%APPDATA%\DriveNest`. Cache and logs: `%LOCALAPPDATA%\DriveNest`.
- `rclone.conf` is encrypted by rclone; its random password is stored in `config.key`, protected with
  Windows DPAPI. Other programs running as the same Windows user can still decrypt it.
- If Windows can no longer decrypt the key (for example after a forced password reset), sign in to your accounts again.
- Each rclone control API listens only on localhost with a random password.
- Passwords are not placed on command lines. SQLite holds no credentials.
- Uninstalling keeps your settings and cache, and leaves WinFsp installed.

## What is and is not tested
- `pytest` unit tests cover the core logic using stand-ins for rclone and Windows.
- The Windows integration test (real rclone, encryption, WinFsp mount, file write) runs in the GitHub build.
- Not covered automatically: real Google/OneDrive/Dropbox sign-in, the installer wizard, tray,
  startup after reboot, sleep/network recovery, large files, Office apps and file locking.
- No code signing and no automatic installation of updates; both need a signing certificate.

## License
GPL-3.0-or-later. See `LICENSE` and `THIRD_PARTY_NOTICES.md`.
