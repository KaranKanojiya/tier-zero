---
title: Desktop app advanced settings
audience: customer
area: technical
---

## Finding the logs

The desktop app writes logs to `~/Library/Logs/Brightvault` on macOS and `%LOCALAPPDATA%\Brightvault\logs` on Windows. Support may ask you to send the latest log file.

## Rebuilding the sync index

If files are missing or sync loops endlessly, choose **Preferences → Advanced → Rebuild index**. The app rescans your Brightvault folder and compares it with your account. No files are deleted; large folders can take an hour.

## Proxy and bandwidth settings

**Preferences → Network** lets you set a proxy (automatic, manual HTTP or SOCKS) and limit upload and download speed, which helps on slow connections.

## LAN sync

With **LAN sync** on, devices on the same local network copy files directly between each other instead of downloading them again, which is faster for large shared folders. It is on by default and can be turned off in **Preferences → Network**.
