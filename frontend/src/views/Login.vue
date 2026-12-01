<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useTheme } from '../composables/useTheme'
import { NButton, NForm, NFormItem, NInput, useMessage } from 'naive-ui'
import AppIcon from '../components/AppIcon.vue'

const auth = useAuthStore()
const router = useRouter()
const msg = useMessage()
const { dark, toggle } = useTheme()

const username = ref('')
const password = ref('')
const loading = ref(false)
const errorMsg = ref('')

const FEATURES = [
  { icon: 'database', title: '多引擎支持', desc: 'PostgreSQL · MySQL · MongoDB · Redis · SQLite' },
  { icon: 'clock', title: 'Cron 自动调度', desc: '按计划自动执行与保留期清理，失联自动告警' },
  { icon: 'cloud', title: '加密云端同步', desc: 'Fernet 凭据加密，支持 S3 / MinIO / NFS / SMB' },
  { icon: 'shield-check', title: '完整性校验恢复', desc: 'SHA-256 与 gzip CRC 校验，支持一键恢复' },
] as const

async function submit() {
  errorMsg.value = ''
  if (!username.value.trim() || !password.value) {
    errorMsg.value = '请输入用户名和密码'
    return
  }
  loading.value = true
  try {
    await auth.doLogin(username.value, password.value)
    msg.success('登录成功')
    router.push('/')
  } catch {
    errorMsg.value = '用户名或密码错误，请重试'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-shell">
    <!-- Left Brand Showcase -->
    <div class="brand-pane">
      <div class="brand-grid" />
      <div class="brand-inner">
        <div class="brand-mark">
          <AppIcon name="brand" :size="26" />
        </div>
        <h1 class="brand-title">DB Backup Agent</h1>
        <p class="brand-sub">高可靠自部署数据库备份与灾难恢复运维控制台</p>

        <div class="feature-list">
          <div v-for="f in FEATURES" :key="f.title" class="feature-item">
            <div class="feature-icon">
              <AppIcon :name="f.icon" :size="17" />
            </div>
            <div>
              <div class="feature-title">{{ f.title }}</div>
              <div class="feature-desc">{{ f.desc }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Right Form Pane -->
    <div class="form-pane">
      <div class="theme-corner">
        <n-button quaternary circle size="small" :title="dark ? '切换浅色' : '切换深色'" @click="toggle">
          <template #icon><AppIcon :name="dark ? 'sun' : 'moon'" :size="18" /></template>
        </n-button>
      </div>

      <div class="login-card ops-card">
        <div class="card-head">
          <h2>欢迎回来</h2>
          <p>请使用管理员账号登录控制台</p>
        </div>

        <div v-if="errorMsg" class="error-banner">
          <AppIcon name="alert-circle" :size="16" />
          <span>{{ errorMsg }}</span>
        </div>

        <n-form label-placement="top" @submit.prevent="submit">
          <n-form-item label="用户名">
            <n-input
              v-model:value="username"
              placeholder="admin"
              size="large"
              autofocus
              @keyup.enter="submit"
            />
          </n-form-item>
          <n-form-item label="密码">
            <n-input
              v-model:value="password"
              type="password"
              show-password-on="click"
              placeholder="请输入密码"
              size="large"
              @keyup.enter="submit"
            />
          </n-form-item>
          <n-button
            type="primary"
            block
            size="large"
            :loading="loading"
            style="margin-top: 6px; font-weight: 600"
            @click="submit"
          >
            登 录
          </n-button>
        </n-form>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-shell {
  display: flex;
  min-height: 100vh;
  background: var(--bg-canvas);
}

.brand-pane {
  flex: 1.15;
  position: relative;
  overflow: hidden;
  padding: 56px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #f8fafc;
  background: radial-gradient(circle at 15% 20%, rgba(99, 102, 241, 0.35), transparent 45%),
    radial-gradient(circle at 85% 80%, rgba(16, 185, 129, 0.18), transparent 45%),
    linear-gradient(145deg, #0b1120 0%, #111827 55%, #1e1b4b 100%);
}

.brand-grid {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(148, 163, 184, 0.14) 1px, transparent 1px);
  background-size: 24px 24px;
  mask-image: radial-gradient(ellipse at center, black 45%, transparent 85%);
}

.brand-inner {
  position: relative;
  z-index: 1;
  max-width: 440px;
}

.brand-mark {
  width: 50px;
  height: 50px;
  border-radius: 13px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%);
  box-shadow: 0 8px 24px rgba(79, 70, 229, 0.45);
  margin-bottom: 22px;
}

.brand-title {
  margin: 0;
  font-size: 32px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.brand-sub {
  margin: 10px 0 32px;
  font-size: 14.5px;
  color: #94a3b8;
  line-height: 1.6;
}

.feature-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.feature-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(148, 163, 184, 0.14);
}

.feature-icon {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: rgba(99, 102, 241, 0.2);
  color: #a5b4fc;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.feature-title {
  font-size: 13.5px;
  font-weight: 600;
  color: #f1f5f9;
}

.feature-desc {
  font-size: 12px;
  color: #94a3b8;
  margin-top: 2px;
}

.form-pane {
  flex: 1;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 20px;
  background: var(--bg-canvas);
}

.theme-corner {
  position: absolute;
  top: 18px;
  right: 18px;
}

.login-card {
  width: 100%;
  max-width: 390px;
  padding: 30px 28px;
}

.card-head h2 {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
}

.card-head p {
  margin: 6px 0 24px;
  font-size: 13.5px;
  color: var(--text-muted);
}

.error-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 8px;
  margin-bottom: 16px;
  font-size: 13px;
  color: var(--rose);
  background: var(--rose-soft);
  border: 1px solid rgba(239, 68, 68, 0.25);
}

@media (max-width: 900px) {
  .login-shell {
    flex-direction: column;
  }

  .brand-pane {
    flex: none;
    padding: 32px 24px;
  }

  .feature-list {
    display: none;
  }

  .brand-sub {
    margin-bottom: 0;
  }
}
</style>
