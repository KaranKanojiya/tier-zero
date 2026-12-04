---
title: Admin audit log
audience: business
area: admin
---

## What is recorded

The audit log records sign-ins, failed sign-ins, file sharing and unsharing, shared link creation, admin actions (adding members, changing roles, changing security settings) and large deletions.

## Retention and export

Events are kept for **1 year**. Filter by person, event type or date in **Admin console → Audit log**, then choose **Export CSV**. For longer retention, export monthly or stream events to your security tools with the audit log API.

## Investigating a departed member

Filter by the member's email and the event types "file shared externally" and "file downloaded" to see what they shared or downloaded before leaving.
