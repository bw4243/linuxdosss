# Discourse 帖子发布请求分析报告

> 分析日期：2025-10-24  
> 分析文件：reply.js  
> Chrome 调用栈起点：chunk.0564504….d41d8cd9.js:93504

---

## 📋 目录

- [完整调用链路](#完整调用链路)
- [关键代码分析](#关键代码分析)
- [验证机制详解](#验证机制详解)
- [请求数据结构](#请求数据结构)
- [安全机制总结](#安全机制总结)

---

## 🔗 完整调用链路

```
用户点击发送
    ↓
Composer Service.save()
    ↓
Composer Model.createPost() (reply.js 第93504行)
    ↓
store.createRecord("post", {...})
    ↓
Post Model.save()
    ↓
Post Model._saveNew()
    ↓
Adapter.createRecord(store, "post", data)
    ↓
ajax({ url: "/posts", type: "POST", data: {...} })
    ↓
jQuery.ajax() 
    ↓
jQuery.ajaxPrefilter() → 注入 X-CSRF-Token
    ↓
XMLHttpRequest.send()
    ↓
服务器响应
```

---

## 🔍 关键代码分析

### 1. createPost 函数（约93504行）

```javascript
async createPost(e) {
    // 清除topic引用（针对特定操作）
    (F === this.action || O === this.action) && this.set("topic", null);
    
    let t = this.post,        // 当前回复的帖子
        i = this.topic,       // 所属主题
        n = this.user,        // 当前用户
        r = this.get("topic.postStream"),
        s = this.site.post_types,
        o = this.whisper ? s.whisper : s.regular;  // 判断是否为悄悄话
    
    // 创建Post记录
    let a = this.store.createRecord("post", {
        imageSizes: e.imageSizes,         // 图片尺寸
        cooked: this.getCookedHtml(),     // 渲染后的HTML（用于前端预览）
        reply_count: 0,
        name: n.name,
        username: n.username,
        user_id: n.id,
        avatar_template: n.avatar_template,
        post_type: o,                      // regular或whisper
        moderator: n.moderator,
        admin: n.admin,
        yours: !0,
        read: !0,
        wiki: !1,
        typingTime: this.typingTime,       // 打字耗时（反机器人）
        composerTime: this.composerTime,   // 编辑器打开时长（反机器人）
        metaData: this.metaData,           // 元数据
        locale: this.siteSettings.content_localization_enabled ? 
                this.locale : null
    });
    
    // 序列化数据
    this.serialize(G, a);
    
    // 设置回复关系
    t && a.setProperties({
        reply_to_post_number: t.post_number,
        reply_to_user: t.getProperties("username", "avatar_template")
    });
    
    // 调用save保存
    try {
        let e = await a.save();
        return e;
    } catch (e) {
        // 错误处理
        throw (0, m.extractError)(e);
    }
}
```

**关键点**：
- `getCookedHtml()` - 从 `.d-editor-preview` 获取渲染后的HTML
- `typingTime` / `composerTime` - 反自动化检测
- `whisper` - 悄悄话模式（仅版主/管理员可见）

---

### 2. Model.save() → _saveNew()

```javascript
save(e) {
    // 判断是新建还是更新
    return this.isNew ? this._saveNew(e) : this.update(e);
}

_saveNew(e) {
    if (this.isSaving) 
        return l.Promise.reject();
    
    // 获取要提交的数据
    e = e || this.createProperties();
    this.beforeCreate(e);
    
    // 获取Adapter并设置保存状态
    let t = this.store.adapterFor(this.__type);
    this.set("isSaving", !0);
    
    // 调用Adapter的createRecord方法
    return t.createRecord(this.store, this.__type, e)
        .then(e => {
            if (!e)
                throw Error("Received no data back from createRecord");
            
            // 处理返回的payload
            e.payload && (
                this.setProperties(this.__munge(e.payload)),
                this.set("__state", "created")
            );
            
            this.afterCreate(e);
            e.target = this;
            return e;
        })
        .finally(() => this.set("isSaving", !1));
}
```

---

### 3. createProperties() - 构建请求数据

```javascript
createProperties() {
    // 获取预定义的序列化字段
    let e = this.getProperties(T.default.serializedFieldsForCreate());
    
    // 添加回复关系
    e.reply_to_post_number = this.reply_to_post_number;
    
    // 添加图片尺寸信息
    e.image_sizes = this.imageSizes;
    
    // 添加元数据
    let t = this.metaData;
    if (t) {
        e.meta_data = {};
        Object.keys(t).forEach(i => e.meta_data[i] = t[i]);
    }
    
    return e;
}
```

**serializedFieldsForCreate** 包含的字段：
- `raw` - 原始Markdown内容
- `title` - 标题（仅新主题）
- `category` - 分类ID
- `tags` - 标签列表（字符串数组或逗号分隔）
- `archetype` - 帖子类型（regular/private_message）
- `reply_to_post_number` - 回复的帖子编号
- `whisper` - 是否为悄悄话
- `typing_duration_msecs` - 打字时长（毫秒）
- `composer_open_duration_msecs` - 编辑器打开时长（毫秒）
- `image_sizes` - 图片尺寸信息（JSON对象）
- `meta_data` - 元数据对象
- `featured_link` - 特色链接（如果有）
- `locale` - 语言代码（如果启用多语言）

---

## 🔐 验证机制详解

### 1. CSRF Token（核心验证）

#### 获取过程
```javascript
// 初始化器中从HTML meta标签读取
initialize(e) {
    let t = e.lookup("service:session");
    t.set("csrfToken", 
        document.head.querySelector("meta[name=csrf-token]")?.content
    );
    
    // 注册ajaxPrefilter
    r().ajaxPrefilter(o.fire);
    s = !0;
    
    // 添加CSRF Token注入逻辑
    o.add(function(e, i, n) {
        e.crossDomain || n.setRequestHeader("X-CSRF-Token", t.get("csrfToken"));
    });
}
```

#### HTML中的CSRF Token
```html
<meta name="csrf-token" content="xxxxxxxxxxxxxxxxxxxxxx">
```

#### 自动注入流程
1. 页面加载时，从 `<meta name="csrf-token">` 读取Token
2. 存储在 `session.csrfToken` 服务中
3. jQuery `ajaxPrefilter` **自动**为所有非跨域请求添加请求头
4. 每次Ajax请求都会携带 `X-CSRF-Token` 请求头

---

### 2. Session Cookie

```
Cookie: _forum_session=xxxxxxxxxx; path=/; secure; httponly
```

**特点**：
- 由服务器自动验证
- HttpOnly 标志防止 JavaScript 访问
- Secure 标志确保仅HTTPS传输
- 包含用户身份和会话信息

---

### 3. 反自动化机制

```javascript
typingTime: this.typingTime,           // 打字总时长
composerTime: this.composerTime,       // 编辑器打开总时长
```

**检测原理**：
- 记录用户在编辑器中的实际打字时间
- 记录编辑器从打开到提交的总时长
- 服务器端可判断：
  - 打字速度是否异常（过快可能是机器人）
  - 编辑时间是否合理（秒发可能是脚本）

---

## 📦 请求数据结构

### 完整的HTTP请求示例

```http
POST /posts HTTP/1.1
Host: linux.do
Content-Type: application/x-www-form-urlencoded; charset=UTF-8
X-CSRF-Token: xxxxxxxxxxxxxxxxxxxxx
X-Requested-With: XMLHttpRequest
Cookie: _forum_session=xxxxxxxx; _t=xxxxxxxx
Referer: https://linux.do/t/topic/123456

raw=这是帖子的Markdown内容&
title=新帖子标题&
category=5&
tags=讨论,技术&
reply_to_post_number=10&
typing_duration_msecs=15234&
composer_open_duration_msecs=45678&
image_sizes={"https://example.com/image.png":{"width":800,"height":600}}&
archetype=regular&
whisper=false&
meta_data={}
```

### URL端点

| 操作 | 端点 | 方法 |
|------|------|------|
| 创建帖子/回复 | `/posts` 或 `/posts.json` | POST |
| 更新帖子 | `/posts/{id}` | PUT |
| 删除帖子 | `/posts/{id}` | DELETE |
| 恢复帖子 | `/posts/{id}/recover` | PUT |

---

### 请求头详解

```javascript
headers: {
    "X-CSRF-Token": "...",                      // CSRF防护（必需）
    "X-Requested-With": "XMLHttpRequest",       // AJAX标识
    "Content-Type": "application/x-www-form-urlencoded",
    "Accept": "application/json, text/javascript"
}
```

---

### image_sizes 结构

```javascript
image_sizes = {
    "https://example.com/image1.png": {
        "width": 1920,
        "height": 1080
    },
    "https://example.com/image2.jpg": {
        "width": 800,
        "height": 600
    }
}
```

**用途**：
- 服务器端优化图片处理
- 生成响应式图片标签
- 计算图片加载性能

---

## 🛡️ 安全机制总结

### 已实现的安全机制

| 机制 | 实现方式 | 作用 |
|------|----------|------|
| ✅ **CSRF防护** | X-CSRF-Token请求头 | 防止跨站请求伪造 |
| ✅ **Session验证** | Cookie中的_forum_session | 验证用户身份 |
| ✅ **反自动化** | typing_duration + composer_open_duration | 检测机器人行为 |
| ✅ **内容转义** | 服务器端HTML转义 | 防止XSS攻击 |
| ✅ **HTTPS** | 强制HTTPS连接 | 防止中间人攻击 |
| ✅ **HttpOnly Cookie** | Cookie标志 | 防止Cookie被JavaScript窃取 |

### 未发现的机制

| 机制 | 状态 |
|------|------|
| ❌ 请求签名 | 未实现 |
| ❌ Payload加密 | 未实现（明文传输） |
| ❌ 时间戳验证 | 未实现 |
| ❌ Nonce值 | 未实现 |
| ❌ IP限制 | 未在前端体现 |
| ❌ 设备指纹 | 未在前端体现 |

**结论**：主要依靠 **CSRF Token + Session Cookie** 的经典Web安全模式。

---

## 📊 关键代码位置索引

| 功能 | 文件位置 | 说明 |
|------|----------|------|
| createPost入口 | reply.js:93504 | 创建帖子的主函数 |
| _saveNew方法 | reply.js:搜索"_saveNew" | 保存新记录的逻辑 |
| createProperties | reply.js:搜索"createProperties" | 构建请求数据 |
| CSRF注入 | reply.js:搜索"X-CSRF-Token" | ajaxPrefilter添加Token |
| MessageBus轮询 | reply.js:51610 | 长轮询接收服务器消息 |
| serializedFieldsForCreate | reply.js:搜索"serializedFieldsForCreate" | 定义序列化字段 |

---

## 🔧 实用命令

### 搜索关键代码

```bash
# 搜索CSRF相关
grep -n "X-CSRF-Token" reply.js

# 搜索createPost
grep -n "createPost" reply.js

# 搜索序列化字段
grep -n "serializedFieldsForCreate" reply.js
```

---

## 📝 附录：Chrome 调用栈

```
send @ chunk.0564504….d41d8cd9.js:201
ajax @ chunk.0564504….d41d8cd9.js:201
o @ chunk.0564504….d41d8cd9.js:145
C @ chunk.0564504….d41d8cd9.js:145
createRecord @ chunk.0564504….d41d8cd9.js:334
createRecord @ discourse-bcc-eec66f08.js:12
_saveNew @ chunk.0564504….d41d8cd9.js:38
save @ chunk.0564504….d41d8cd9.js:38
createPost @ chunk.0564504….d41d8cd9.js:210 (93504行)
(anonymous) @ chunk.0564504….d41d8cd9.js:210
k @ chunk.0564504….d41d8cd9.js:348
```

---

## ⚙️ 相关技术栈

- **框架**: Ember.js (Discourse基于此构建)
- **Ajax库**: jQuery.ajax
- **状态管理**: Ember Data Store
- **前端路由**: Ember Router
- **实时通信**: MessageBus (长轮询)

---

## 🎯 总结

Discourse的帖子发布机制采用了**标准的Web安全实践**：

1. **CSRF Token** 通过meta标签传递，jQuery自动注入到所有Ajax请求
2. **Session Cookie** 由浏览器自动管理，服务器端验证
3. **反自动化** 通过记录用户行为时间戳来检测异常
4. **无复杂加密** 依赖HTTPS保证传输安全

这是一个**平衡安全性和性能**的经典方案，适合大多数Web应用。

---

**文档版本**: 1.0  
**最后更新**: 2025-10-24
