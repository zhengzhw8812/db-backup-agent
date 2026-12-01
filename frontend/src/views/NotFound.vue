<script setup lang="ts">
import { NButton } from 'naive-ui'
import { useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'

const router = useRouter()
</script>

<template>
  <div class="nf-wrap">
    <div class="nf-card ops-card">
      <div class="nf-badge">
        <AppIcon name="alert-circle" :size="28" />
      </div>
      <div class="nf-code mono">404</div>
      <h2>页面不存在</h2>
      <p>你要访问的页面不存在或已被移动。</p>
      <n-button type="primary" size="large" @click="router.push('/dashboard')">返回仪表盘</n-button>
    </div>
  </div>
</template>

<style scoped>
.nf-wrap {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: var(--bg-canvas);
}

.nf-card {
  max-width: 420px;
  width: 100%;
  padding: 40px 28px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.nf-badge {
  width: 56px;
  height: 56px;
  border-radius: 14px;
  background: var(--accent-soft);
  color: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 14px;
}

.nf-code {
  font-size: 36px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.1;
}

h2 {
  margin: 8px 0 6px;
  font-size: 18px;
  color: var(--text-primary);
}

p {
  margin: 0 0 22px;
  font-size: 13.5px;
  color: var(--text-muted);
}
</style>
