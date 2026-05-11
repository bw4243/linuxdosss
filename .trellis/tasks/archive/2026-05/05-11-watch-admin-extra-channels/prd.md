# Additional Notification Channels

## Goal

Add Telegram, Discord, and Bark notification channels to the watch push system, and support per-rule channel routing.

## Requirements

1. **New channels** (in `content_watch/notifier.py`)
   - `TelegramChannel` — sends via Telegram Bot API (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`)
   - `DiscordChannel` — sends via Discord webhook URL (`DISCORD_WEBHOOK_URL`)
   - `BarkChannel` — sends via Bark push URL (`BARK_SERVER_URL`, `BARK_DEVICE_KEY`)
   - All channels implement existing `NotifyChannel` protocol.

2. **Channel configuration via settings**
   - New settings: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `DISCORD_WEBHOOK_URL`, `BARK_SERVER_URL`, `BARK_DEVICE_KEY`
   - `build_channels_from_settings` updated to include new channels when configured.
   - Channels hot-reloadable via existing `update_channels` mechanism.

3. **Per-rule channel routing**
   - Add optional `notify_channels` field to `WatchRule` (list of channel names, empty = all).
   - When dispatching a hit, if rule has `notify_channels` set, only send to those channels.
   - `PushStrategy.dispatch_one` filters notifier channels by rule preference.

## Acceptance Criteria

- [ ] Telegram/Discord/Bark channels send when configured.
- [ ] Unconfigured channels are skipped gracefully.
- [ ] Per-rule routing filters channels correctly.
- [ ] New settings exposed and hot-reloadable.
- [ ] Tests cover channel send, routing, and missing-config skip.

## Out of Scope

- Channel-specific message formatting/templates.
- Quiet hours / rate limiting.
- Channel health monitoring.
