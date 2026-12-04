---
title: Fixing sync problems
audience: public
area: technical
---

## Sync is stuck on "Syncing…"

Check the Brightvault icon in the menu bar or system tray. If it shows a pause symbol, click it and choose **Resume sync**. Check your internet connection, and check that your account is not over its storage limit: when it is, uploads stop until you free space or upgrade.

## Conflicted copies

When the same file is edited on two devices before they sync, Brightvault keeps both. The second one is renamed, for example `report (conflicted copy from Anna's laptop).docx`. Open both, keep the right one and delete the other.

## Files that never sync

Some files are skipped on purpose: temporary files (such as `~$report.docx`), system files (such as `.DS_Store` and `desktop.ini`), and single files larger than 50 GB. Files with characters that are invalid on another operating system, such as `:` on Windows, sync but show a warning.

## Selective sync

To save disk space, choose which folders appear on a device in **Preferences → Sync → Selective sync**. Folders you untick stay in your account and on other devices.
