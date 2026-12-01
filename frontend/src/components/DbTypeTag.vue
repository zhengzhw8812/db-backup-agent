<script setup lang="ts">
import { computed } from 'vue'
import { dbMeta } from '../utils/dbicons'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ type: string | null | undefined; showLabel?: boolean }>()
const meta = computed(() => dbMeta(props.type))
</script>

<template>
  <span
    class="dbtag"
    :title="meta.label"
    :style="{ '--db-color': meta.color, '--db-bg': meta.bg }"
  >
    <span class="dbtag-icon">
      <AppIcon :name="meta.icon" :size="13" />
    </span>
    <span v-if="showLabel !== false" class="dbtag-label">{{ meta.label }}</span>
  </span>
</template>

<style scoped>
.dbtag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.5;
  color: var(--db-color);
  background: var(--db-bg);
  white-space: nowrap;
}

.dbtag-icon {
  display: inline-flex;
  align-items: center;
}
</style>
