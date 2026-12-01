# 数据库备份代理 (db-backup-agent)

一个轻量级、易部署的自部署数据库备份与灾难恢复管理平台。单容器运行，提供 **Modern Ops Console** 风格的 Web 控制台，一站式完成 **PostgreSQL / MySQL / MongoDB / Redis / SQLite** 的连接管理、定时调度、多库备份集打包、完整性校验、一键恢复、云端同步与多渠道告警通知，全程无需命令行。

> 🆕 **最新优化亮点**：全面重设计 **Modern Ops Console** 浅/深双色控制台 UI（统一线性 SVG 图标、等宽数据排版、深色 ECharts 图表、全移动端适配）；接入备份成功后自动云同步；修复子进程 >64 KiB 管道死锁、MongoDB 多库备份集与跨连接恢复目标库覆盖问题；新增数据库部分唯一索引防并发锁冲突与 SQLite/NFS/SMB/Webhook 全链路安全沙盒。

---

## ✨ 核心功能与技术特性

### 1. 现代运维控制台 UI（Modern Ops Console）
- **浅 / 深双主题系统**：Slate + Indigo/Emerald 专业配色，1px 细腻描边卡片层次，登录页、404 页、ECharts 图表与文件上传控件完整适配深色模式。
- **统一线性 SVG 图标与等宽排版**：全面移除跨平台不一致的原生 Emoji，采用统一 24px 线性 SVG 图标；数字、文件大小、耗时、Cron 表达式及时间统一采用 `tabular-nums` 等宽排版。
- **高效交互体验**：
  - **仪表盘**：4 张核心 KPI 卡片（总备份数、成功率、本地存储占用、实时运行中任务脉冲指示）+ 近 30 天趋势柱状图 + 按数据库类型分布环形图 + 最近备份记录表。
  - **数据库连接**：支持搜索与库类型过滤、一键「测试连接」、按类型自动切换默认端口、自动探测账号可备份库权限列表。
  - **备份与恢复中心**：「备份文件 / 备份计划 / 数据恢复」三合一标签页，支持实时 SSE 进度抽屉（区分备份与校验两套竖向步骤条）、多库备份集提示与目标连接按源数据库类型自动过滤。
  - **云端同步**：支持 S3 / MinIO / NFS / SMB 协议切换，编辑态一键测试连接与手动补传选择。
  - **系统日志 & 设置**：支持日志级别过滤、关键字搜索与上下文 JSON 详情弹窗；支持通知渠道批量测试与自备份 SQL 一键导入暂存。
- **全响应式移动端适配**：卡片式列表视图与抽屉式侧边栏，手机/平板端同样流畅操作。

### 2. 多数据库引擎支持
| 数据库 | 备份方式 | 恢复支持 | 多库备份集 | 亮点与安全保障 |
|---|---|---|---|---|
| **PostgreSQL** | `pg_dump` | ✅ `psql` (`ON_ERROR_STOP=1`) | ✅ 逐库 SQL + `manifest.json` → `.tar.gz` | 兼容 PG ≤ 13 与 14+ 权限探测；`PGPASSWORD` 环境变量传密 |
| **MySQL / MariaDB** | `mysqldump` | ✅ `mysql` | ✅ 流式 `--databases` → `.sql.gz` | 临时 `.cnf` 选项值转义防 `#` 截断密码；流式落盘防 >64 KiB 管道死锁 |
| **MongoDB** | `mongodump` | ✅ `mongorestore --gzip` | ✅ 逐库归档 + `manifest.json` → `.tar.gz` | 支持按库还原与部分成功（`partial`）语义；`mongosh` 权限库探测 |
| **Redis** | `redis-cli --rdb` | ⚠️ 需停写替换 `dump.rdb` | — | 支持 Redis 6+ ACL 用户名（`--user`）与 `REDISCLI_AUTH` 环境变量 |
| **SQLite** | 文件级一致性拷贝 | ✅ 原子替换 + 清理 `-wal`/`-shm` | — | 严格沙盒限制于 `data_dir` 内（禁止访问 `keys/` 与 `sqlite/` 系统目录） |

### 3. 自动化调度、并发互斥与灾难恢复
- **Cron 自动调度与看门狗**：基于 APScheduler（默认 `Asia/Shanghai` 时区），支持计划行内一键「立即执行」；每小时看门狗检测超过 `2 × Cron 周期` 未成功备份的连接并触发失联告警（24 小时去重）。
- **并发互斥与崩溃恢复**：SQLite 部分唯一索引（`WHERE status = 'running'`）+ `arq` 任务队列，杜绝同一连接并发备份/恢复冲突；Worker 启动时自动清理异常中断残留的 `running` 状态，防止连接永久锁死。
- **完整性校验与保留清理**：支持单文件与多段拼接 gzip 流（RFC 1952）CRC + SHA-256 校验，可开启每周一 03:30 自动复检；按保留天数自动清理过期备份并联动删除云端副本（跳过正在恢复/校验的归档）。

### 4. 云端同步、多渠道通知与配置库自备份
- **备份自动上云**：每次备份成功后自动同步至已绑定的启用目标（S3 / MinIO / AWS S3 / Cloudflare R2 / Backblaze B2，以及容器内挂载的 NFSv3/v4 / SMB3 共享目录）。
- **多渠道消息通知**：支持 **邮件（SMTP SSL/STARTTLS）**、**企业微信**、**飞书机器人（加签 + SSRF 防护）**、**Server酱**，同类型可配置多个账号，支持单渠道测试与「测试全部」。
- **配置库自备份**：每日 04:00 通过 SQLite `VACUUM INTO` 生成一致性快照（本地保留 7 份 + 云端轮转 30 份），支持 `.db.gz` 快照与纯文本 `.sql` 导出/导入，重启容器自动应用并留底旧库。
- **凭据安全**：数据库连接密码、云存储密钥、通知密钥均通过 Fernet 对称加密持久化（密钥位于 `data/keys/keys.json`），登录密码使用 Argon2 哈希。

## 📦 镜像标签

**Docker Hub**: https://hub.docker.com/r/tony5188/db-backup-agent

| 标签 | 说明 |
|------|------|
| `latest` | amd64 + arm64 多架构镜像,Docker 自动识别设备架构 |

## 🚀 快速开始

### 1. 创建 docker-compose.yml

```yaml
services:
  db-backup:
    image: tony5188/db-backup-agent:latest
    container_name: db-backup-agent
    restart: unless-stopped
    # NFS/SMB 备份目的地需要在容器内挂载文件系统,必须特权模式
    privileged: true
    ports:
      - "8000:8000"
    volumes:
      - ./data:/data          # 配置数据库、备份文件、密钥、日志都在这里持久化
    environment:
      - TZ=Asia/Shanghai
      # 首次启动创建管理员账号(仅在账号表为空时生效)
      - APP_INITIAL_ADMIN_USER=admin
      - APP_INITIAL_ADMIN_PASSWORD=change-me-on-first-login
```

### 2. 启动

```bash
docker-compose up -d
```

### 3. 访问

浏览器打开 `http://<你的服务器IP>:8000`,用上面设置的管理员账号登录。

> 💡 容器自带健康检查(访问 `/api/v1/health`),`docker ps` 可直接看到健康状态。

## ⚙️ 配置说明

所有配置经 `APP_` 前缀环境变量注入(完整清单见仓库 `.env.example`):

| 变量 | 说明 | 默认 |
|------|------|------|
| `APP_DATA_DIR` | 数据持久化目录(挂载卷) | `/data` |
| `APP_REDIS_URL` | 任务队列 Redis(容器内自带) | `redis://127.0.0.1:6379/0` |
| `APP_SECRET_KEY` / `APP_FERNET_KEY` | 会话与凭据加密密钥,**必须成对提供**;不提供则首次启动自动生成到 `data/keys/` | 自动生成 |
| `APP_INITIAL_ADMIN_USER` / `APP_INITIAL_ADMIN_PASSWORD` | 首启管理员账号(仅账号表为空时生效) | `admin` / 无 |
| `APP_TZ` | cron 计划时区(“每天 02:00”按此时区触发) | `Asia/Shanghai` |
| `APP_SCHEDULER_ENABLED` | 是否在本进程启动定时调度(多进程部署时只允许一个进程开启) | `true` |
| `APP_COOKIE_SECURE` | 会话 Cookie 是否加 Secure 标记(TLS 终结代理后置 true) | `false` |

> ⚠️ **备份密钥**: `data/keys/keys.json` 用于加密数据库连接密码,请连同 `data/` 一起备份。丢失后将无法解密已保存的连接凭据。

## 🔀 反向代理部署(SSE 实时进度)

经 nginx 系反代访问时,需关闭对 `/api/v1/*/events` 的响应缓冲,否则备份进度会攒批不实时(应用已自动下发 `X-Accel-Buffering: no`,多数情况下无需额外配置)。若仍不实时,在代理层补:

```nginx
location /api/v1/ {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_buffering off;          # 关键:SSE 不攒批
    proxy_read_timeout 3600s;     # 长连接备份期间不掐断
}
```

其他代理等价配置:Caddy/Traefik 默认不缓冲流式响应,通常无需处理。

## 🛠️ 本地开发

后端(FastAPI + SQLAlchemy + APScheduler + arq)、前端(Vue 3 + Naive UI + Vite)的目录结构、开发命令与备份数据流说明,见 [AGENTS.md](AGENTS.md)。

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 开源。

## 📋 更新日志

### v3.4.2 (最新加固与控制台重设计)

#### 🎨 前端视觉重设计 & 交互修复
- **Modern Ops Console 视觉升级** - 全新 Slate + Indigo/Emerald 浅/深双主题系统，去除浏览器默认边距与原生 Emoji，统一 24px 线性 SVG 图标与等宽数据排版
- **完整深色模式与响应式适配** - 修复登录页、ECharts 图表、自备份上传控件深色模式破版及移动端卡片样式缺失
- **交互与功能修复** - 修复仪表盘快捷按钮与云存储协议切换（S3/NFS/SMB）失效、备份校验进度抽屉卡死、连接表单自动切端口与测试连接、恢复目标连接按库类型过滤、日志上下文详情弹窗及设置页批量测试

#### 🛡️ 后端逻辑与安全加固
- **备份/恢复稳定性** - 接入备份成功后自动云同步；修复子进程 >64 KiB 管道死锁与 MySQL `.cnf` 特殊字符截断；重构 MongoDB 多库备份集（逐库打包 + `--gzip` 还原）；兼容 PostgreSQL ≤ 13 列库与 Redis 6+ ACL
- **数据安全与沙盒** - 封堵 SQLite 路径穿越与 NFS/SMB `prefix` 越界；修复跨连接恢复目标库错写；增加数据库部分唯一索引根治并发互斥竞态；修复飞书 Webhook SSRF 与 API 错误码静默吞没；支持多段 gzip 验证

#### 🐛 早期 v3.4.2 修复
- **修复时间显示差 8 小时** - 后端时间为 UTC,页面统一按浏览器本地时区显示
- **新增 APP_TZ 时区配置(默认北京时间)** - cron 计划"每天 02:00"按所配时区触发;docker-compose 模板已带 TZ
- **备份/恢复失败与取消写入系统日志** - 日志页可直接查到失败原因,不再只藏在备份记录里
- **SSE 进度流防缓冲** - 响应下发 X-Accel-Buffering: no,反向代理场景不再攒批;README 补反代配置指引
- **云存储目标支持编辑与保存前测试** - 凭据留空保留密文，S3 报错给出中文排查指引

### v3.4.1

#### 🐛 问题修复
- **修复 MySQL 多库备份必然失败** - v3.3.1 集文件唯一命名重构漏改 `dump_set_mysql` 签名,多库 MySQL 备份报 `takes 3 positional arguments but 4 were given`(v3.3.0 起即存在);同时 mysql 集文件名恢复按唯一命名生成(原硬编码 `set.sql.gz`)

### v3.4.0

#### ✨ 用户体验批量改进
- **备份四页合一** - 备份/备份历史/备份计划/恢复 合并为「备份」页三个标签页(备份文件/备份计划/恢复),文件表每行可直接「恢复」并自动预选,旧路由自动跳转对应标签页
- **通知渠道列表化** - 邮箱/企业微信/飞书/Server酱 改为渠道列表,同一渠道可配多个账号逐一推送;旧配置首次启动自动迁移
- **备份计划「立即执行」** - 计划行内一键按该计划立即备份,自动跳转进度页
- **自备份上云与删除** - 配置库自备份快照自动上传所有启用的云存储目标(云端轮转保留 30 份),快照支持删除(本地+云端)
- **表单弹窗防误关** - 连接/计划/云目标/通知渠道等表单弹窗禁止遮罩点击与 ESC 误关闭,避免填写的内容丢失
- **连接表单优化** - 用户名/密码移至数据库字段之前,信息填齐前「检测」按钮不可点
- **版本号统一** - 侧栏/后端/包版本统一为 v3.4.0

### v3.0.0

#### ✨ 重大更新 - 全栈重写
- **后端重写为 FastAPI** - SQLAlchemy 2 ORM + Pydantic 校验,替代 v2 的 Flask 单体
- **前端重写为 Vue 3 单页应用** - TypeScript + Naive UI + Pinia + ECharts,替代 v2 的 Jinja2 模板
- **数据库适配器架构** - 新增 MongoDB / Redis / SQLite 备份与恢复支持(原有 PostgreSQL / MySQL 保留)
- **备份恢复功能** - 新增从历史备份一键恢复到目标连接
- **云同步功能** - 新增 S3 兼容对象存储同步(MinIO / AWS S3 / R2 / B2)
- **任务队列** - 备份/恢复/同步经 arq + Redis 队列异步执行,与 Web 进程隔离
- **实时进度** - SSE 推送备份各阶段进度,支持任务取消
- **安全升级** - 登录密码 SHA-256 → argon2,连接密码 Fernet 加密,密钥原子持久化
- **部署升级** - supervisor 管理多进程(Web / Worker / Redis),镜像多架构

#### ⚠️ 不兼容变更
- v2 的多用户与两步验证(2FA)功能在 v3 中暂未保留,当前为单管理员账号
- 数据目录结构变更为 `/data`(SQLite 库、备份文件、密钥分目录存放),与 v2 的 `/backups` 卷不通用

### v2.4.0 (2026-01-12)

#### ✨ 新功能
- **多用户数据隔离** - 完整的多用户支持，每个用户的备份任务、配置和历史完全独立
- **用户注册功能** - 支持用户自主注册，注册成功后自动引导设置两步验证
- **两步验证（2FA）** - 新增 TOTP 一次性密码认证功能，增强账户安全
- **OTP 设置向导** - 友好的二维码扫描和验证码输入界面
- **安全管理页面** - 统一的安全设置入口，支持启用/禁用两步验证
- **忘记密码功能** - 新增密码重置功能，支持通过 OTP 验证重置密码
- **智能登录流程** - 登录页面 OTP 输入框始终显示，支持可选填写

#### ⚡ 优化改进
- **注册流程优化** - 注册成功后自动登录并引导到 OTP 设置页面
- **登录页面优化** - OTP 输入框始终显示，"如未设置可留空"提示，详细的使用说明
- **密码重置流程** - 提供实时的密码强度指示器，根据用户 OTP 状态自动调整流程
- **统一配色方案** - 采用统一的蓝色主题，界面更加专业美观
- **主页导航优化** - 新增"🔐 安全设置"入口

#### 🔒 安全增强
- **数据库级隔离** - 所有业务表增加 user_id 外键，确保数据安全隔离
- **文件系统隔离** - 备份文件按用户分目录存储（/backups/user_{user_id}/）
- **TOTP 算法** - 使用标准 TOTP 算法（RFC 6238），每 30 秒生成新的 6 位验证码
- **密钥安全存储** - 密钥使用 Base32 编码存储，安全可靠
- **验证时间窗口** - 允许前后 1 个周期（30秒），避免时钟偏差问题
- **密码确认机制** - 两步验证启用/禁用操作需要密码确认，防止误操作

#### 🗄️ 数据库变更
- 新增 user_otp_config 表（OTP 配置表）
- backup_history 表新增 user_id 字段
- database_connections 表新增 user_id 字段
- backup_schedules 表新增 user_id 字段
- password_reset_tokens 表新增 user_id 字段
- 为所有 user_id 字段创建索引，优化查询性能

#### 🎯 验证器应用支持
- Google Authenticator (iOS/Android)
- Microsoft Authenticator (iOS/Android)
- Authy (iOS/Android/Desktop)
- 1Password, LastPass 等密码管理器的内置功能

### v2.3.0 (2026-01-06)

#### ✨ 新功能
- **并发备份控制** - 添加备份锁机制，防止同一类型的数据库同时执行多个备份任务
- **智能锁管理** - 基于数据库的持久化锁，支持自动过期（2小时）和崩溃恢复
- **通知页面优化** - 改进通知设置页面的交互体验和视觉反馈
- **调试支持** - 新增通知调试页面，方便排查通知配置问题

#### ⚡ 优化改进
- 优化通知设置页面的 JavaScript 初始化逻辑，页面加载时正确显示配置状态
- 改进禁用状态的视觉反馈，输入框和测试按钮半透明，保存按钮保持正常颜色
- 添加多层浏览器缓存控制，确保配置状态实时同步
- 备份锁支持内存缓存和数据库双重存储，提高性能和可靠性

#### 🐛 问题修复
- 修复通知开关刷新后状态显示不正确的问题
- 修复关闭通知后保存按钮无法点击的问题
- 修复邮件/企业微信配置区域在禁用状态下的样式显示问题
- 修复并发备份可能导致的资源冲突和数据不一致问题

#### 📚 文档更新
- 新增浏览器缓存问题解决方案文档
- 新增 Docker Compose 使用指南
- 新增缓存修复技术说明文档

### v2.2.0 (2026-01-05)

#### ✨ 新功能
- **数据库自动迁移** - 新增数据库版本自动检测和迁移功能
- **完整性检查** - 应用启动时自动检查并修复数据库表和索引
- **表结构验证** - 自动检测表结构是否完整，缺失或不完整的表会自动重建
- **数据保护** - 表重建时自动备份和恢复兼容列的数据
- **索引管理** - 自动创建缺失的数据库索引，优化查询性能

#### ⚡ 优化改进
- 简化数据库升级流程，无需手动执行迁移脚本
- 支持从 v2.0.0、v2.1.0 自动升级到 v2.2.0
- 改进错误处理和日志输出，便于问题排查
- 优化迁移脚本，支持跨版本升级

#### 🐛 问题修复
- 修复数据库表结构不完整导致的功能异常
- 修复索引缺失导致的查询性能问题
- 修复版本升级时表结构不一致的问题

### v2.1.0 (2026-01-05)

#### ✨ 新功能
- 添加企业微信通知支持，可在备份成功/失败时接收通知
- 添加邮件通知支持，支持 SMTP 配置和多个收件人
- 通知类型支持配置（成功时通知、失败时通知）
- 添加备份历史记录功能，可查看所有备份任务的执行历史
- 添加系统日志功能，记录系统运行状态和错误信息
- Web 界面添加版本更新说明页面

#### ⚡ 优化改进
- 优化通知消息格式，使用纯文本格式以兼容微信手机端
- 企业微信 Token 缓存机制优化，支持配置变更自动检测
- Token 失效时自动重试机制，提高通知发送成功率
- 备份脚本优化，支持在后台异步发送通知，不阻塞备份流程
- 数据库配置管理优化，支持动态加载配置

#### 🐛 问题修复
- 修复企业微信通知在手机端显示"暂不支持此消息类型"的问题
- 修复配置变更后 Token 缓存未更新导致的通知发送失败问题
- 修复模块导入路径问题，提高容器内运行的兼容性
- 修复日志文件路径处理问题

### v2.0.0 (2025-12-25)

#### ✨ 重大更新 - 前端页面重构
- 全新的现代化 UI 设计，采用渐变色背景和卡片式布局
- 响应式设计优化，支持移动端和平板设备访问
- 添加备份文件列表页面，支持文件预览、下载和删除
- 添加备份计划配置界面，可视化设置定时任务
- 添加备份历史记录页面，展示所有备份任务的执行状态
- 添加系统日志页面，可查看系统运行日志和错误信息
- 优化表单交互体验，使用模态框替代原生弹窗
- 添加实时状态更新，无需刷新页面即可看到最新状态

### v1.1.0 (2025-12-20)

#### ✨ 新功能
- 支持 MySQL 和 PostgreSQL 数据库备份
- 支持多种备份计划（每天、每周、每月）
- 支持手动立即备份功能
- 支持多个数据库配置同时管理
- Web 界面管理，支持数据库配置的增删改查
- 自动清理过期备份文件
- 备份文件下载和删除功能

### v1.0.0 (2025-12-01)

#### ✨ 初始版本
- 基础数据库备份功能
- Docker 容器化部署
- 用户认证系统
- 基本的备份文件管理

### v2.5.0 (2026-01-12)

> 以下条目来自旧版英文更新日志,按原文保留。

#### ✨ New Features
- **Two-Factor Authentication (2FA)** - Added TOTP-based one-time password authentication for enhanced account security
- **OTP Setup Wizard** - User-friendly QR code scanning and verification code input interface
- **Security Management Page** - Unified security settings entry point for enabling/disabling 2FA
- **Authenticator App Support** - Compatible with Google Authenticator, Microsoft Authenticator, Authy, and other mainstream apps
- **Smart Login Flow** - Automatically enables or skips two-step verification based on user configuration

#### ⚡ Improvements
- Added "🔐 Security Settings" entry point in main page navigation
- Login page dynamically displays OTP verification code input field
- Two-step verification requires confirmation before enabling, ensuring correct configuration
- Security operations require password confirmation to prevent accidental changes

#### 🔒 Security Enhancements
- Uses standard TOTP algorithm (RFC 6238), generating new 6-digit codes every 30 seconds
- Secret keys stored using Base32 encoding for security
- Verification time window allows ±1 period (30 seconds) to avoid clock skew issues
- Enabling/disabling 2FA requires password confirmation
- Session intermediate state management ensures secure login flow
