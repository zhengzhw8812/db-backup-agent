# 🗄️ DB Backup Agent — 自部署数据库备份管理平台

单容器运行的数据库备份管理工具：通过现代化的 Web 运维控制台完成 **PostgreSQL / MySQL / MongoDB / Redis / SQLite** 的定时备份、一键恢复、云端同步与多渠道消息通知，全程无需命令行，数据全部留在你自己的服务器上。

> 🆕 **v3.4.2 最新升级**：全新 Modern Ops Console 浅/深双色控制台 UI（线性 SVG 图标 + 深色图表 + 全移动端适配）；备份成功自动云同步；修复多库备份集管道死锁与 MongoDB 多库备份/恢复；强化 SQLite/NFS/SMB 路径沙盒、数据库部分唯一索引并发锁与 Webhook SSRF 防护。

## ✨ 功能亮点

- **五种数据库** — PostgreSQL（兼容 ≤13 与 14+）/ MySQL / MongoDB / Redis（支持 ACL）/ SQLite 备份与恢复
- **多库备份集 & 一键恢复** — 支持勾选多库打包，恢复前强制类型匹配与 SHA-256 完整性校验
- **计划备份 & 失联看门狗** — cron 定时 + 手动触发 + 数据库部分唯一索引防并发冲突，超时失联自动告警
- **实时进度** — 备份 / 恢复 / 校验各阶段经 SSE 实时推送，支持中途取消
- **云端同步** — 备份成功后自动上传至 S3 兼容存储（MinIO / AWS S3 / Cloudflare R2 / B2）或 NFS / SMB 共享目录
- **多渠道通知** — 邮箱（SMTP）/ 企业微信 / 飞书机器人 / Server酱，支持同渠道多账号与一键/批量测试
- **完整性校验** — 支持多段拼接 gzip CRC + SHA-256 校验，支持每周自动复检
- **配置库自备份** — 每日 `VACUUM INTO` 一致性快照（本地保留 7 份 + 云端轮转 30 份），支持 SQL 导入还原
- **安全加密** — 数据库凭据与通知密钥 Fernet 加密存储，登录密码 argon2 哈希
- **多架构支持** — `amd64` + `arm64`（Apple Silicon / 树莓派 / ARM 服务器）

## 🚀 快速开始

```yaml
# docker-compose.yml
services:
  db-backup:
    image: tony5188/db-backup-agent:latest
    container_name: db-backup-agent
    restart: unless-stopped
    privileged: true          # NFS/SMB 挂载需要；纯 S3 可去掉
    ports:
      - "8000:8000"
    volumes:
      - ./data:/data          # 配置库、备份文件、密钥全在这里持久化
    environment:
      - TZ=Asia/Shanghai
      - APP_INITIAL_ADMIN_USER=admin
      - APP_INITIAL_ADMIN_PASSWORD=change-me-on-first-login
```

```bash
docker compose up -d
# 浏览器打开 http://<服务器IP>:8000 登录
```

> 💡 容器自带健康检查（`/api/v1/health`），`docker ps` 直接可见健康状态。

## ⚙️ 主要环境变量

| 变量 | 说明 | 默认 |
|---|---|---|
| `APP_DATA_DIR` | 数据目录（挂载卷） | `/data` |
| `APP_INITIAL_ADMIN_USER` / `APP_INITIAL_ADMIN_PASSWORD` | 首启管理员账号（仅账号表为空时生效） | `admin` / 无 |
| `APP_SECRET_KEY` / `APP_FERNET_KEY` | 会话与凭据加密密钥（成对；不配则首启自动生成到 `data/keys/`） | 自动生成 |
| `APP_TZ` | Cron 计划时区 | `Asia/Shanghai` |
| `APP_SCHEDULER_ENABLED` | 定时调度开关（多进程部署只允许一个进程开启） | `true` |
| `APP_COOKIE_SECURE` | TLS 反代后置 `true` | `false` |

> ⚠️ `data/keys/keys.json` 用于加密数据库连接密码与渠道密钥，请连同 `data/` 一起备份。

## 🏷️ 镜像标签

| 标签 | 说明 |
|---|---|
| `latest` | 最新稳定版（amd64 + arm64 多架构） |
| `3.4.2` / `3.4.1` / `3.4.0` | 按版本号固定 |

## 🔗 相关链接

- 源码与文档：[github.com/zhengzhw8812/db-backup-agent](https://github.com/zhengzhw8812/db-backup-agent)
- 详细更新日志：[README Changelog](https://github.com/zhengzhw8812/db-backup-agent#-更新日志)
- 开源协议：MIT
