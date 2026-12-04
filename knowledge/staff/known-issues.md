---
title: Known issues (internal)
audience: staff
area: technical
---

## KI-412: macOS sync stalls after sleep

Desktop app 5.3.0 and 5.3.1 on macOS sometimes stop syncing after the Mac wakes from sleep; the icon keeps showing "Up to date". Workaround: choose **Pause sync**, then **Resume sync**, or quit and reopen the app. Fixed in 5.3.2, which is rolling out. Don't give customers a release date.

## KI-418: password-protected links fail in private browsing

Password-protected shared links show a blank page in some browsers' private mode. Workaround: open the link in a normal window or another browser. Engineering is investigating.

## KI-420: wrong VAT number on older EU invoices

Invoices for EU Business teams created before March show the company's VAT number from signup, even after it was changed. The billing team reissues corrected invoices on request; tag the ticket `vat-reissue`.
