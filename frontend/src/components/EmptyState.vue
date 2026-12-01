<script setup lang="ts">
import { NButton } from 'naive-ui'
import AppIcon, { type IconName } from './AppIcon.vue'

withDefaults(
  defineProps<{
    icon?: IconName | string
    text: string
    description?: string
    actionText?: string
  }>(),
  { icon: 'database' },
)

const emit = defineEmits<{ (e: 'action'): void }>()
</script>

<template>
  <div class="empty">
    <div class="e-badge">
      <AppIcon :name="icon" :size="24" />
    </div>
    <p class="e-text">{{ text }}</p>
    <p v-if="description" class="e-desc">{{ description }}</p>
    <n-button v-if="actionText" type="primary" size="medium" @click="emit('action')">
      {{ actionText }}
    </n-button>
  </div>
</template>

<style scoped>
.empty {
  text-align: center;
  padding: 40px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.e-badge {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: var(--accent-soft);
  color: var(--accent);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 12px;
}

.e-text {
  color: var(--text-primary);
  font-weight: 600;
  margin: 0 0 6px;
  font-size: 14.5px;
}

.e-desc {
  color: var(--text-muted);
  margin: 0 0 16px;
  font-size: 13px;
  max-width: 340px;
}
</style>
