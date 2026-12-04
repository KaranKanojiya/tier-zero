---
title: Setting up single sign-on (SAML)
audience: business
area: admin
---

## Connecting your identity provider

In the admin console, open **Security → Single sign-on** and choose **SAML 2.0**. Paste your identity provider's metadata URL, or upload its metadata file. Brightvault needs the user's email address as the NameID; first and last name attributes are optional.

## Enforcing SSO

After testing with a few users, set SSO to **Required**. Members then sign in only through your identity provider. Keep at least one **break-glass admin** who can still sign in with a password and two-step verification, in case the identity provider is down.

## Automatic provisioning with SCIM

Under **Security → Provisioning**, generate a SCIM token and add it to your identity provider. New users are created, and removed users are suspended, automatically. Rotate the token every 12 months or whenever an admin who had it leaves.

## Troubleshooting sign-in

The most common error, "NameID does not match", means the identity provider sends a username instead of an email address. Change the NameID format to email address.
