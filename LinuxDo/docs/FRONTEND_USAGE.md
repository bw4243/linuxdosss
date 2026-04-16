# Frontend Usage Guide

## Overview
This guide explains how to use the new frontend features added to the LinuxDo monitoring system.

---

## 📱 Message List Page (`/`)

### Search Messages
1. **Basic Search:**
   - Type keywords in the search box at the top
   - Results update as you type
   - Searches in message titles and content

2. **Advanced Search:**
   - Click "🔎 高级搜索" button
   - Fill in any combination of:
     - Keyword
     - Start date
     - End date
     - Site filter
   - Click "搜索" to apply filters

### Mark Important Messages
- Click the star icon (☆) on any message card
- Star turns gold (⭐) when marked as important
- Click again to unmark

### Filter Important Messages
- Click "⭐ 重要消息" button in toolbar
- Button turns purple when active
- Shows only messages you've marked as important
- Click again to show all messages

### Export Messages
1. Click "📥 导出" button
2. Choose format:
   - **CSV:** For Excel/spreadsheet analysis
   - **JSON:** For programmatic processing
3. File downloads automatically with current date in filename
4. Export includes all currently filtered messages

---

## 📊 Dashboard Page (`/dashboard`)

### View Analytics
- Access via navigation: Click "📊 仪表板" in header
- Or visit: `http://your-server:port/dashboard`

### Time Range Selection
- Click time range buttons at top:
  - **最近7天** (Last 7 days)
  - **最近30天** (Last 30 days)
  - **最近90天** (Last 90 days)
- All charts update automatically

### Charts Available

#### 1. Message Trends (消息趋势)
- Line chart showing daily message counts
- Hover over points to see exact numbers
- Helps identify activity patterns

#### 2. Site Distribution (站点分布)
- Doughnut chart showing messages per site
- Hover over segments for percentages
- Legend shows site names

#### 3. 24-Hour Heatmap (24小时活跃热力图)
- Bar chart showing hourly activity
- Darker bars = more messages
- Identifies peak activity hours

#### 4. Word Cloud (热门关键词)
- Shows most frequent keywords
- Larger text = more frequent
- Click any keyword to search for it

---

## ⚙️ Settings Page (`/settings`)

### Access Settings
- Click "⚙️ 个人设置" in navigation
- Or visit: `http://your-server:port/settings`

### Filter Rules (过滤规则)

#### Blacklist Keywords (关键词黑名单)
- Messages containing these keywords will be hidden
- To add:
  1. Type keyword in input box
  2. Press Enter or click "添加"
- To remove: Click × on keyword tag

#### Whitelist Keywords (关键词白名单)
- Only show messages containing these keywords
- Leave empty to show all messages
- Add/remove same as blacklist

#### Minimum Score Threshold (最低评分阈值)
- Set minimum score (0-10)
- Messages below this score are hidden
- Default: 0 (show all)

#### Enable/Disable Filters
- Toggle "启用过滤规则" checkbox
- Quickly turn all filters on/off

### Notification Settings (通知设置)

#### Browser Notifications
- Enable to receive browser notifications
- Browser will ask for permission first
- Works when page is open or in background

#### Email Notifications
- Enable to receive email notifications
- Enter your email address
- Choose frequency:
  - **实时** (Realtime): Immediate emails
  - **每小时** (Hourly): Digest every hour
  - **每天** (Daily): Daily summary

### Interface Settings (界面设置)

#### Items Per Page (每页显示数量)
- Choose: 10, 20, 50, or 100 messages per page
- Default: 20

#### Default Sort (默认排序方式)
- **时间降序** (Time descending): Newest first
- **时间升序** (Time ascending): Oldest first
- **评分降序** (Score descending): Highest score first
- **按站点** (By site): Group by site

#### View Mode (视图模式)
- **列表视图** (List): Traditional list
- **卡片视图** (Card): Card-based layout
- **紧凑视图** (Compact): Minimal spacing

### Save Settings
- Click "保存设置" button at bottom
- Success message appears
- Automatically redirects to home page

---

## 👥 Admin Panel (`/admin`)

### User Management Tab

#### View Users
- See all users with their:
  - Username, nickname, role
  - Status (active/inactive)
  - Site permissions
  - Last login time

#### Create User
1. Click "➕ 新建用户"
2. Fill in:
   - Username (required)
   - Password (required, min 8 chars)
   - Nickname (optional)
   - Role (user/admin)
   - Site permissions (check boxes)
3. Click "保存"

#### Edit User
1. Click "✏️ 编辑" on user row
2. Modify:
   - Nickname
   - Role
   - Status
   - Site permissions
3. Click "保存"

#### Reset Password
1. Click "🔑 重置密码"
2. Enter new password
3. Click "确认重置"

#### Delete User
1. Click "🗑️ 删除"
2. Confirm deletion
3. User and all data removed

### Site Management Tab

#### View Sites
- See all configured sites with:
  - Site ID, display name, URL
  - Type (linuxdo, zuanke8, etc.)
  - Health status (online/offline)
  - Active status

#### Create Site
1. Click "➕ 新建站点"
2. Fill in:
   - Site ID (lowercase, no spaces)
   - Site Name (technical name)
   - Display Name (user-friendly name)
   - Site URL (full URL)
   - Site Type (select from dropdown)
3. Click "保存"

#### Edit Site
1. Click "✏️ 编辑" on site row
2. Modify any field except Site ID
3. Click "保存"

#### View Health Status
1. Click on health status badge
2. Modal shows:
   - Current status
   - Response time
   - Error messages (if any)
   - Recent check history

#### Delete Site
1. Click "🗑️ 删除"
2. Confirm deletion
3. Site and all related data removed

---

## 🔐 Authentication

### Login Required
- All pages except `/login` require authentication
- If not logged in, automatically redirected to login page
- Session token stored in cookie

### Session Management
- Sessions expire after inactivity
- Click "退出登录" to logout manually
- Logout clears session and redirects to login

---

## 📱 Mobile Usage

### Responsive Design
- All pages work on mobile devices
- Touch-friendly buttons (minimum 44x44px)
- Optimized layouts for small screens

### Mobile Tips
- Use landscape mode for dashboard charts
- Swipe to scroll through long lists
- Tap and hold for additional options

---

## 🎨 UI Features

### Color Coding
- **Purple gradient:** Primary actions, important items
- **Green:** Active, online, success
- **Red:** Inactive, offline, errors
- **Orange:** Warnings, pending actions
- **Blue:** Information, secondary actions

### Icons
- 📱 Message list
- 📊 Dashboard/Analytics
- ⚙️ Settings
- 👥 Users
- 🌐 Sites
- ⭐ Important/Priority
- 🔍 Search
- 📥 Export
- 🔔 Notifications

### Animations
- Smooth transitions on hover
- Loading spinners for async operations
- Toast notifications for feedback
- Modal slide-up animations

---

## 🐛 Troubleshooting

### Charts Not Loading
- Check browser console for errors
- Ensure Chart.js CDN is accessible
- Try refreshing the page

### Search Not Working
- Clear search box and try again
- Check if filters are too restrictive
- Verify you have messages in the system

### Export Fails
- Check browser's download settings
- Ensure you have messages to export
- Try different format (CSV vs JSON)

### Settings Not Saving
- Check for error messages
- Verify you're logged in
- Check browser console for errors

### Site Health Shows "Checking"
- Health checks run every 5 minutes
- Wait a moment and refresh
- Check if site URL is accessible

---

## 💡 Tips & Best Practices

### Search Tips
- Use specific keywords for better results
- Combine keyword + date range for precision
- Use advanced search for complex queries

### Filter Tips
- Start with whitelist for focused monitoring
- Use blacklist to remove noise
- Adjust score threshold gradually

### Dashboard Tips
- Check trends weekly to spot patterns
- Use word cloud to discover new topics
- Compare different time ranges

### Admin Tips
- Assign minimal necessary site permissions
- Regularly check site health status
- Keep user list organized with nicknames

---

## 🔗 Quick Links

- **Home:** `/`
- **Dashboard:** `/dashboard`
- **Settings:** `/settings`
- **Admin:** `/admin`
- **Login:** `/login`

---

## 📞 Support

For issues or questions:
1. Check this guide first
2. Review error messages in browser console
3. Check server logs for backend issues
4. Refer to main README.md for setup help
