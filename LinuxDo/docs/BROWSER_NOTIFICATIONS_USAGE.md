# Browser Notifications Usage Guide

This guide explains how to use the browser notification feature in the LinuxDo monitoring system.

## Overview

The browser notification system allows users to receive real-time notifications about new messages directly in their browser, even when the tab is not active.

## Features

- **Permission Management**: Request and manage browser notification permissions
- **User Preferences**: Enable/disable notifications in user settings
- **Custom Notifications**: Send test notifications with custom content
- **Click-to-Navigate**: Click notifications to jump directly to the relevant page
- **Auto-dismiss**: Notifications automatically close after 10 seconds

## Components

### 1. JavaScript Library (`notifications.js`)

The `BrowserNotificationManager` class provides all notification functionality:

```javascript
// Global instance available as window.notificationManager
const notifManager = window.notificationManager;

// Check if browser supports notifications
if (notifManager.isNotificationSupported()) {
    console.log('Notifications are supported!');
}

// Request permission
const permission = await notifManager.requestPermission();
if (permission === 'granted') {
    console.log('Permission granted!');
}

// Send a notification
await notifManager.sendNotification({
    title: 'New Message',
    body: 'You have a new message from linux.do',
    url: '/notifications',
    icon: '/static/favicon.ico'
});

// Send a message notification (convenience method)
await notifManager.sendMessageNotification({
    title: 'Important Update',
    site: 'linux.do',
    id: 12345
});
```

### 2. API Endpoints

#### Update Notification Settings
```http
PUT /api/user/preferences/notifications
Content-Type: application/json

{
    "browser_notifications": true,
    "email_notifications": false
}
```

#### Send Test Notification
```http
POST /api/notifications/test
Content-Type: application/json

{
    "title": "Test Notification",
    "body": "This is a test message",
    "url": "/notifications"
}
```

### 3. Test Page

Access the notification test page at `/notification-test` to:
- Check browser support status
- Request notification permissions
- Enable/disable notifications in user preferences
- Send test notifications
- Send custom notifications with your own content

## Usage Examples

### Basic Setup

1. **Include the script in your HTML**:
```html
<script src="/static/notifications.js"></script>
```

2. **Request permission on page load** (optional):
```javascript
document.addEventListener('DOMContentLoaded', async () => {
    if (window.notificationManager.shouldShowPermissionPrompt()) {
        window.notificationManager.setupPermissionUI(document.body);
    }
});
```

### Sending Notifications

#### Simple Notification
```javascript
await window.notificationManager.sendNotification({
    title: 'Hello!',
    body: 'This is a notification',
    url: '/notifications'
});
```

#### Notification with Custom Icon
```javascript
await window.notificationManager.sendNotification({
    title: 'New Message',
    body: 'You have 3 unread messages',
    url: '/notifications',
    icon: '/static/icon-message.png',
    tag: 'messages',  // Groups notifications with same tag
    requireInteraction: true  // Keeps notification visible until clicked
});
```

#### Message Notification (Convenience Method)
```javascript
await window.notificationManager.sendMessageNotification({
    title: 'Important security update',
    site: 'linux.do',
    id: 12345,
    excerpt: 'A new security patch has been released...'
});
```

### Managing User Preferences

#### Check if Notifications are Enabled
```javascript
const enabled = await window.notificationManager.isEnabledInPreferences();
if (enabled) {
    console.log('User has enabled notifications');
}
```

#### Enable Notifications
```javascript
const success = await window.notificationManager.enableInPreferences();
if (success) {
    console.log('Notifications enabled successfully');
}
```

#### Disable Notifications
```javascript
const success = await window.notificationManager.disableInPreferences();
if (success) {
    console.log('Notifications disabled successfully');
}
```

### Permission Prompt UI

The library includes a built-in permission prompt that can be displayed automatically:

```javascript
// Show permission prompt if needed
if (window.notificationManager.shouldShowPermissionPrompt()) {
    window.notificationManager.setupPermissionUI(document.body);
}
```

The prompt will:
- Only show if browser supports notifications
- Only show if permission is not already granted or denied
- Not show again for 7 days if user dismisses it
- Automatically enable notifications in user preferences when granted

## Browser Compatibility

Browser notifications are supported in:
- Chrome 22+
- Firefox 22+
- Safari 6+
- Edge 14+
- Opera 25+

Mobile browsers:
- Chrome for Android 42+
- Firefox for Android 22+
- Safari for iOS 16.4+ (limited support)

## Permission States

- **granted**: User has allowed notifications
- **denied**: User has blocked notifications
- **default**: User hasn't made a decision yet

## Best Practices

1. **Request Permission at the Right Time**: Don't request permission immediately on page load. Wait for user interaction or show the value first.

2. **Provide Context**: Explain why notifications are useful before requesting permission.

3. **Respect User Choice**: If user denies permission, don't repeatedly ask. Provide instructions for enabling in browser settings.

4. **Use Meaningful Content**: Make notification titles and bodies clear and actionable.

5. **Handle Errors Gracefully**: Always check if notifications are supported and permission is granted before sending.

6. **Group Related Notifications**: Use the `tag` parameter to group related notifications and prevent spam.

7. **Test Thoroughly**: Use the `/notification-test` page to test different scenarios.

## Troubleshooting

### Notifications Not Showing

1. **Check Browser Support**:
```javascript
if (!window.notificationManager.isNotificationSupported()) {
    console.error('Notifications not supported in this browser');
}
```

2. **Check Permission Status**:
```javascript
console.log('Permission:', window.notificationManager.permission);
```

3. **Check User Preferences**:
```javascript
const enabled = await window.notificationManager.isEnabledInPreferences();
console.log('Enabled in preferences:', enabled);
```

4. **Check Browser Settings**: Ensure notifications are not blocked at the browser level.

### Permission Denied

If permission is denied, users must manually enable it in browser settings:

- **Chrome**: Settings → Privacy and security → Site Settings → Notifications
- **Firefox**: Settings → Privacy & Security → Permissions → Notifications
- **Safari**: Preferences → Websites → Notifications

### Notifications Not Clickable

Ensure the `url` parameter is provided and valid:
```javascript
await window.notificationManager.sendNotification({
    title: 'Test',
    body: 'Click me!',
    url: '/notifications'  // Must be provided
});
```

## Security Considerations

1. **HTTPS Required**: Most browsers require HTTPS for notifications (except localhost).

2. **User Consent**: Always require explicit user consent before enabling notifications.

3. **Content Validation**: Validate notification content on the server side to prevent XSS.

4. **Rate Limiting**: Implement rate limiting to prevent notification spam.

## Integration with Backend

The notification system integrates with the backend through the `NotificationManager` class:

```python
from linuxdo.notification_manager import NotificationManager

notification_manager = NotificationManager()

# Check if user has notifications enabled
settings = notification_manager.get_notification_settings(user_id)
if settings['browser_notifications']:
    # Prepare notification for frontend
    message = {
        'title': 'New Message',
        'body': 'You have a new message',
        'url': '/notifications'
    }
    notification_manager.send_browser_notification(user_id, message)
```

## Future Enhancements

Planned features for future releases:
- Web Push API integration for notifications when browser is closed
- Notification history and management
- Custom notification sounds
- Notification grouping and batching
- Rich notifications with images and actions

## Related Documentation

- [User Preferences Management](./USER_PREFERENCES_USAGE.md)
- [Notification Manager API](./NOTIFICATION_MANAGER_API.md)
- [Web API Endpoints](./WEB_API_ENDPOINTS.md)
