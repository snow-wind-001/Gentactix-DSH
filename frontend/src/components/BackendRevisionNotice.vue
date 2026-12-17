<script setup lang="ts">
import type { Health } from '../types';

defineProps<{ build: Health['build']; remindToSave?: boolean }>();
</script>

<template>
  <p v-if="build?.revision_status === 'unavailable'" class="build-notice muted" role="status" data-testid="backend-revision-unavailable">
    暂时无法核对后端源码版本，连接仍可用。
  </p>
  <p v-else-if="build?.restart_required" class="build-notice bad" role="alert" data-testid="backend-revision-changed">
    后端源码已更新，当前进程需要重启。{{ remindToSave ? '请先保存战局。' : '' }}
  </p>
</template>

<style scoped>
.build-notice { margin: 6px 0; max-width: 100%; overflow-wrap: anywhere; }
.launch-build-notice { padding-inline: 16px; }
</style>
