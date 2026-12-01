<template>
  <n-config-provider :theme="theme" :theme-overrides="overrides">
    <n-global-style />
    <n-message-provider>
      <router-view v-slot="{ Component }">
        <transition name="page-fade" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { watch } from 'vue'
import { NConfigProvider, NGlobalStyle, NMessageProvider } from 'naive-ui'
import { useTheme } from './composables/useTheme'

// 主题提供者提升到根:确保 Login 等顶层路由(非 AppLayout 子级)也应用主题/品牌覆盖
const { dark, theme, overrides } = useTheme()

watch(
  dark,
  (isDark) => {
    if (typeof document !== 'undefined') {
      document.documentElement.dataset.theme = isDark ? 'dark' : 'light'
    }
  },
  { immediate: true },
)
</script>
