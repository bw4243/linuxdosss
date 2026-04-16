# Browser Notifications Quick Start Guide

## For End Users

### Enabling Notifications

1. **Visit the application** - Navigate to any page
2. **Grant permission** - When prompted, click "启用" to allow notifications
3. **Done!** - You'll now receive notifications for new messages

### Testing Notifications

1. Navigate to `/notification-test`
2. Click "发送测试通知" to send a test notification
3. Verify you see the notification appear

### Disabling Notifications

1. Go to Settings (`/settings`)
2. Find the "通知设置" section
3. Toggle off "浏览器通知"

## For Developers

### Quick Integration

```javascript
// Send a notification
await window.notificationManager.sendNotification({
    title: 'New Message',
    body: 'You have a new message',
    url: '/notifications'
});
```

### Check Permission

```javascript
// Check if notifications are supported and enabled
if (window.notificationManager.isNotificationSupported()) {
    const permission = window.notificationManager.permission;
    console.log('Permission:', permission); // 'granted', 'denied', or 'default'
}
```

### Request Permission

```javascript
// Request permission from user
const permission = await window.notificationManager.requestPermission();
if (permission === 'granted') {
    console.log('Notifications enabled!');
}
```

## API Endpoints

### Send Test Notification
```bash
curl -X POST http://localhost:8080/api/notifications/test \
  -H "Content-Type: application/json" \
  -d '{"title": "Test", "body": "Test message", "url": "/notifications"}'
```

### Update Notification Settings
```bash
curl -X PUT http://localhost:8080/api/user/preferences/notifications \
  -H "Content-Type: application/json" \
  -d '{"browser_notifications": true}'
```

## Common Issues

### Notifications Not Showing?

1. **Check browser support**: Visit `/notification-test`
2. **Check permission**: Look for "Permission: granted" status
3. **Check user settings**: Ensure notifications are enabled in preferences
4. **Check browser settings**: Notifications might be blocked at browser level

### Permission Denied?

Users must manually enable in browser settings:
- **Chrome**: Settings → Site Settings → Notifications
- **Firefox**: Settings → Permissions → Notifications
- **Safari**: Preferences → Websites → Notifications

## Test Page

Visit `/notification-test` for an interactive testing interface with:
- Real-time status display
- Permission request button
- Test notification buttons
- Custom notification form

## Browser Support

✅ Chrome, Firefox, Safari, Edge, Opera
⚠️ Limited mobile browser support

## More Information

See [BROWSER_NOTIFICATIONS_USAGE.md](./BROWSER_NOTIFICATIONS_USAGE.md) for complete documentation.
