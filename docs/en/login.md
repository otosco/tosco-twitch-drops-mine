← [README](../../README.en.md)

# Twitch login and recovery

## Signing in
Click **Sign in to Twitch**. A clean Chrome, Edge or Brave window opens. Log in (password and 2FA) **on Twitch's own page**; the window closes by itself. The app stores only the token, never the password.

## No compatible browser
Use manual mode: log in, copy the final URL (`...#access_token=...`) and paste it into the dashboard.

## Switching accounts
Use **⇄ Accounts** at the top: switch, add another account, sign in with a different Twitch account, or disconnect.

## Login expired
The dashboard shows "Sign in to Twitch" again. Sign in; history and settings stay.

## Why not device-code login?
The device-code (TV) token authenticates, but Twitch returns `dropCampaigns: null`. Only the Android app flow lists campaigns.
