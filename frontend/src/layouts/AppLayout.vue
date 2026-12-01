<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NDropdown,
  NIcon,
  NLayout,
  NLayoutContent,
  NLayoutHeader,
  NLayoutSider,
  NMenu,
  type MenuOption,
} from 'naive-ui'
import { useAuthStore } from '../stores/auth'
import { useTheme } from '../composables/useTheme'
import { useBreakpoint } from '../composables/useBreakpoint'
import AppIcon, { type IconName } from '../components/AppIcon.vue'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { dark, toggle } = useTheme()
const { isMobile } = useBreakpoint()

const NAV_ITEMS: Array<{ label: string; key: string; icon: IconName }> = [
  { label: '仪表盘', key: 'dashboard', icon: 'dashboard' },
  { label: '数据库连接', key: 'connections', icon: 'connections' },
  { label: '备份与恢复', key: 'backups', icon: 'backups' },
  { label: '云端同步', key: 'cloud', icon: 'cloud' },
  { label: '系统日志', key: 'logs', icon: 'logs' },
  { label: '系统设置', key: 'settings', icon: 'settings' },
]

function renderIcon(name: IconName) {
  return () => h(NIcon, { size: 18 }, { default: () => h(AppIcon, { name, size: 18 }) })
}

const MENU: MenuOption[] = NAV_ITEMS.map((item) => ({
  label: item.label,
  key: item.key,
  icon: renderIcon(item.icon),
}))

const collapsed = ref(localStorage.getItem('sider-collapsed') === '1')
const drawerOpen = ref(false)
const activeKey = ref(route.path.slice(1) || 'dashboard')

const currentNav = computed(() => NAV_ITEMS.find((m) => m.key === activeKey.value))
const userInitial = computed(() => (auth.user?.username || 'A').slice(0, 1).toUpperCase())

const userMenuOptions = [
  { label: '系统设置', key: 'settings', icon: renderIcon('settings') },
  { type: 'divider' as const, key: 'd1' },
  { label: '退出登录', key: 'logout', icon: renderIcon('logout') },
]

watch(
  () => route.path,
  (p) => {
    activeKey.value = p.slice(1) || 'dashboard'
    drawerOpen.value = false
  },
)
watch(collapsed, (v) => localStorage.setItem('sider-collapsed', v ? '1' : '0'))

function onSelect(key: string) {
  router.push(`/${key}`)
}

async function onUserAction(key: string) {
  if (key === 'settings') {
    router.push('/settings')
  } else if (key === 'logout') {
    await auth.doLogout()
    router.push('/login')
  }
}
</script>

<template>
  <n-layout has-sider style="height: 100vh">
    <!-- Desktop Sidebar -->
    <n-layout-sider
      v-if="!isMobile"
      bordered
      collapse-mode="width"
      :collapsed="collapsed"
      :collapsed-width="68"
      :width="232"
      show-trigger="bar"
      @update:collapsed="(v: boolean) => (collapsed = v)"
    >
      <div class="sider-inner">
        <div class="brand-box" :class="{ 'is-collapsed': collapsed }" @click="router.push('/dashboard')">
          <div class="brand-badge">
            <AppIcon name="brand" :size="18" />
          </div>
          <div v-if="!collapsed" class="brand-text">
            <div class="brand-name">DB Backup</div>
            <div class="brand-sub">Ops Console</div>
          </div>
        </div>

        <div class="sider-menu">
          <n-menu
            :options="MENU"
            :collapsed="collapsed"
            :collapsed-width="68"
            :collapsed-icon-size="18"
            :indent="18"
            :value="activeKey"
            @update:value="onSelect"
          />
        </div>

        <div class="sider-footer">
          <span v-if="!collapsed" class="ver-pill mono">v3.4.2</span>
          <span v-else class="ver-dot" title="v3.4.2" />
        </div>
      </div>
    </n-layout-sider>

    <!-- Mobile Drawer -->
    <n-drawer v-if="isMobile" v-model:show="drawerOpen" :width="256" placement="left">
      <n-drawer-content :body-content-style="{ padding: '12px', display: 'flex', flexDirection: 'column', height: '100%' }">
        <div class="brand-box" @click="router.push('/dashboard')">
          <div class="brand-badge">
            <AppIcon name="brand" :size="18" />
          </div>
          <div class="brand-text">
            <div class="brand-name">DB Backup</div>
            <div class="brand-sub">Ops Console</div>
          </div>
        </div>
        <div class="sider-menu">
          <n-menu :options="MENU" :value="activeKey" @update:value="onSelect" />
        </div>
        <div class="sider-footer">
          <span class="ver-pill mono">v3.4.2</span>
        </div>
      </n-drawer-content>
    </n-drawer>

    <!-- Main Shell -->
    <n-layout class="main-shell">
      <n-layout-header bordered class="topbar">
        <div class="topbar-left">
          <n-button v-if="isMobile" quaternary circle size="small" aria-label="打开菜单" @click="drawerOpen = true">
            <template #icon><AppIcon name="menu" :size="19" /></template>
          </n-button>
          <div class="crumb">
            <span class="crumb-root">控制台</span>
            <span class="crumb-sep">/</span>
            <span class="crumb-cur">{{ currentNav?.label || '概览' }}</span>
          </div>
        </div>

        <div class="topbar-right">
          <n-button
            quaternary
            circle
            size="small"
            :title="dark ? '切换浅色模式' : '切换深色模式'"
            @click="toggle"
          >
            <template #icon>
              <AppIcon :name="dark ? 'sun' : 'moon'" :size="17" />
            </template>
          </n-button>

          <span class="topbar-divider" />

          <n-dropdown trigger="click" :options="userMenuOptions" @select="onUserAction">
            <button type="button" class="user-pill">
              <span class="user-avatar">{{ userInitial }}</span>
              <span v-if="!isMobile" class="user-name">{{ auth.user?.username || 'admin' }}</span>
              <AppIcon name="chevron-down" :size="14" class="user-caret" />
            </button>
          </n-dropdown>
        </div>
      </n-layout-header>

      <n-layout-content class="main-content">
        <div class="page-container">
          <router-view />
        </div>
      </n-layout-content>
    </n-layout>
  </n-layout>
</template>

<style scoped>
.sider-inner {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 12px 10px;
}

.brand-box {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 8px 16px;
  cursor: pointer;
  user-select: none;
}

.brand-box.is-collapsed {
  justify-content: center;
  padding: 6px 0 16px;
}

.brand-badge {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%);
  box-shadow: 0 2px 8px rgba(79, 70, 229, 0.35);
  flex-shrink: 0;
}

.brand-text {
  min-width: 0;
  line-height: 1.2;
}

.brand-name {
  font-size: 14.5px;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--text-primary);
}

.brand-sub {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.sider-menu {
  flex: 1;
  overflow-y: auto;
}

.sider-footer {
  padding-top: 12px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  justify-content: center;
}

.ver-pill {
  font-size: 11px;
  color: var(--text-muted);
  background: var(--bg-subtle);
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
}

.ver-dot {
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: var(--emerald);
}

.main-shell {
  display: flex;
  flex-direction: column;
  height: 100vh;
}

.topbar {
  height: 56px;
  padding: 0 20px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.crumb {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
}

.crumb-root {
  color: var(--text-muted);
}

.crumb-sep {
  color: var(--border-default);
}

.crumb-cur {
  font-weight: 600;
  color: var(--text-primary);
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.topbar-divider {
  width: 1px;
  height: 16px;
  background: var(--border-subtle);
  margin: 0 2px;
}

.user-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px 4px 5px;
  border-radius: 999px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-subtle);
  color: var(--text-primary);
  cursor: pointer;
  font-family: inherit;
  font-size: 13px;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.user-pill:hover {
  border-color: var(--border-default);
  background: var(--bg-hover);
}

.user-avatar {
  width: 24px;
  height: 24px;
  border-radius: 999px;
  background: var(--accent);
  color: #ffffff;
  font-size: 12px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.user-name {
  font-weight: 500;
}

.user-caret {
  color: var(--text-muted);
}

.main-content {
  flex: 1;
  overflow-y: auto;
}

.page-container {
  max-width: 1400px;
  margin: 0 auto;
  padding: 24px 24px 36px;
}

@media (max-width: 1023px) {
  .topbar {
    padding: 0 14px;
  }

  .page-container {
    padding: 16px 14px 28px;
  }
}
</style>
