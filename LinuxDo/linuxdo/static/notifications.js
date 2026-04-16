/**
 * Browser Notification Manager
 * 
 * Handles browser notification permissions, sending notifications,
 * and notification click handling.
 */

class BrowserNotificationManager {
    constructor() {
        this.permission = 'default';
        this.isSupported = 'Notification' in window;
        this.updatePermissionStatus();
    }

    /**
     * Check if browser notifications are supported
     */
    isNotificationSupported() {
        return this.isSupported;
    }

    /**
     * Update the current permission status
     */
    updatePermissionStatus() {
        if (this.isSupported) {
            this.permission = Notification.permission;
        }
    }

    /**
     * Request notification permission from the user
     * @returns {Promise<string>} The permission status ('granted', 'denied', or 'default')
     */
    async requestPermission() {
        if (!this.isSupported) {
            console.warn('Browser notifications are not supported');
            return 'denied';
        }

        if (this.permission === 'granted') {
            return 'granted';
        }

        try {
            const permission = await Notification.requestPermission();
            this.permission = permission;
            return permission;
        } catch (error) {
            console.error('Error requesting notification permission:', error);
            return 'denied';
        }
    }

    /**
     * Send a browser notification
     * @param {Object} options - Notification options
     * @param {string} options.title - Notification title
     * @param {string} options.body - Notification body text
     * @param {string} options.url - URL to navigate to when clicked
     * @param {string} [options.icon] - Notification icon URL
     * @param {string} [options.tag] - Notification tag for grouping
     * @param {boolean} [options.requireInteraction] - Keep notification visible until user interacts
     * @returns {Promise<Notification|null>} The notification object or null if failed
     */
    async sendNotification(options) {
        if (!this.isSupported) {
            console.warn('Browser notifications are not supported');
            return null;
        }

        // Check permission
        if (this.permission !== 'granted') {
            console.warn('Notification permission not granted');
            return null;
        }

        const {
            title,
            body,
            url,
            icon = '/static/favicon.ico',
            tag = 'linuxdo-notification',
            requireInteraction = false
        } = options;

        if (!title || !body) {
            console.error('Notification title and body are required');
            return null;
        }

        try {
            const notification = new Notification(title, {
                body: body,
                icon: icon,
                tag: tag,
                requireInteraction: requireInteraction,
                data: { url: url } // Store URL in notification data
            });

            // Handle notification click
            notification.onclick = (event) => {
                event.preventDefault();
                
                // Close the notification
                notification.close();
                
                // Navigate to the URL
                if (url) {
                    window.focus();
                    window.location.href = url;
                }
            };

            // Auto-close after 10 seconds if not requireInteraction
            if (!requireInteraction) {
                setTimeout(() => {
                    notification.close();
                }, 10000);
            }

            return notification;
        } catch (error) {
            console.error('Error sending notification:', error);
            return null;
        }
    }

    /**
     * Send a notification for a new message/post
     * @param {Object} message - Message object
     * @param {string} message.title - Message title
     * @param {string} message.site - Site name
     * @param {number} message.id - Message ID
     * @param {string} [message.excerpt] - Message excerpt
     * @returns {Promise<Notification|null>}
     */
    async sendMessageNotification(message) {
        const title = `新消息来自 ${message.site}`;
        const body = message.title;
        const url = `/notifications?highlight=${message.id}`;
        
        return this.sendNotification({
            title: title,
            body: body,
            url: url,
            tag: `message-${message.id}`
        });
    }

    /**
     * Check if user has enabled browser notifications in their preferences
     * @returns {Promise<boolean>}
     */
    async isEnabledInPreferences() {
        try {
            const response = await fetch('/api/user/preferences', {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json'
                },
                credentials: 'include'
            });

            if (!response.ok) {
                return false;
            }

            const data = await response.json();
            return data.data?.browser_notifications === true;
        } catch (error) {
            console.error('Error checking notification preferences:', error);
            return false;
        }
    }

    /**
     * Enable browser notifications in user preferences
     * @returns {Promise<boolean>} Success status
     */
    async enableInPreferences() {
        try {
            const response = await fetch('/api/user/preferences/notifications', {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json'
                },
                credentials: 'include',
                body: JSON.stringify({
                    browser_notifications: true
                })
            });

            return response.ok;
        } catch (error) {
            console.error('Error enabling notifications in preferences:', error);
            return false;
        }
    }

    /**
     * Disable browser notifications in user preferences
     * @returns {Promise<boolean>} Success status
     */
    async disableInPreferences() {
        try {
            const response = await fetch('/api/user/preferences/notifications', {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json'
                },
                credentials: 'include',
                body: JSON.stringify({
                    browser_notifications: false
                })
            });

            return response.ok;
        } catch (error) {
            console.error('Error disabling notifications in preferences:', error);
            return false;
        }
    }

    /**
     * Setup notification permission UI
     * Shows a prompt to request permission if not already granted
     * @param {HTMLElement} container - Container element to show the prompt in
     */
    setupPermissionUI(container) {
        if (!this.isSupported) {
            return;
        }

        if (this.permission === 'granted') {
            return;
        }

        // Create permission prompt
        const prompt = document.createElement('div');
        prompt.className = 'notification-permission-prompt';
        prompt.innerHTML = `
            <div class="notification-prompt-content">
                <span class="notification-prompt-icon">🔔</span>
                <span class="notification-prompt-text">启用浏览器通知以接收新消息提醒</span>
                <button class="notification-prompt-btn notification-prompt-enable">启用</button>
                <button class="notification-prompt-btn notification-prompt-dismiss">稍后</button>
            </div>
        `;

        // Add styles
        const style = document.createElement('style');
        style.textContent = `
            .notification-permission-prompt {
                position: fixed;
                top: 20px;
                right: 20px;
                background: var(--card-bg, #fff);
                border: 1px solid var(--border-color, #ddd);
                border-radius: 8px;
                padding: 16px;
                box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
                z-index: 10000;
                max-width: 400px;
                animation: slideIn 0.3s ease-out;
            }

            @keyframes slideIn {
                from {
                    transform: translateX(100%);
                    opacity: 0;
                }
                to {
                    transform: translateX(0);
                    opacity: 1;
                }
            }

            .notification-prompt-content {
                display: flex;
                align-items: center;
                gap: 12px;
            }

            .notification-prompt-icon {
                font-size: 24px;
            }

            .notification-prompt-text {
                flex: 1;
                font-size: 14px;
                color: var(--text-color, #333);
            }

            .notification-prompt-btn {
                padding: 6px 12px;
                border: none;
                border-radius: 4px;
                cursor: pointer;
                font-size: 13px;
                transition: background-color 0.2s;
            }

            .notification-prompt-enable {
                background: var(--primary-color, #007bff);
                color: white;
            }

            .notification-prompt-enable:hover {
                background: var(--primary-hover, #0056b3);
            }

            .notification-prompt-dismiss {
                background: var(--secondary-bg, #f0f0f0);
                color: var(--text-color, #333);
            }

            .notification-prompt-dismiss:hover {
                background: var(--secondary-hover, #e0e0e0);
            }
        `;

        document.head.appendChild(style);
        container.appendChild(prompt);

        // Handle enable button
        const enableBtn = prompt.querySelector('.notification-prompt-enable');
        enableBtn.addEventListener('click', async () => {
            const permission = await this.requestPermission();
            
            if (permission === 'granted') {
                await this.enableInPreferences();
                prompt.remove();
                
                // Show success notification
                this.sendNotification({
                    title: '通知已启用',
                    body: '您将收到新消息的浏览器通知',
                    url: '/notifications'
                });
            } else {
                alert('无法启用通知。请检查浏览器设置。');
            }
        });

        // Handle dismiss button
        const dismissBtn = prompt.querySelector('.notification-prompt-dismiss');
        dismissBtn.addEventListener('click', () => {
            prompt.remove();
            // Store dismissal in localStorage to not show again for a while
            localStorage.setItem('notification-prompt-dismissed', Date.now().toString());
        });
    }

    /**
     * Check if we should show the permission prompt
     * @returns {boolean}
     */
    shouldShowPermissionPrompt() {
        if (!this.isSupported || this.permission === 'granted' || this.permission === 'denied') {
            return false;
        }

        // Check if user dismissed the prompt recently (within 7 days)
        const dismissed = localStorage.getItem('notification-prompt-dismissed');
        if (dismissed) {
            const dismissedTime = parseInt(dismissed);
            const sevenDaysAgo = Date.now() - (7 * 24 * 60 * 60 * 1000);
            if (dismissedTime > sevenDaysAgo) {
                return false;
            }
        }

        return true;
    }
}

// Create global instance
window.notificationManager = new BrowserNotificationManager();

// Auto-setup permission UI on page load if needed
document.addEventListener('DOMContentLoaded', () => {
    if (window.notificationManager.shouldShowPermissionPrompt()) {
        // Wait a bit before showing the prompt to not be too intrusive
        setTimeout(() => {
            window.notificationManager.setupPermissionUI(document.body);
        }, 3000);
    }
});
