<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { HistoricalWindowEntry } from '../types';

const props = defineProps<{
  battle: string;
  windowId: string;
  windowVersion: string;
  sourceVersion: string;
  sourcePackHash: string;
  documentId: string;
  entryNumber: number;
}>();
const shown = ref(false);
const failed = ref(false);
const entry = ref<HistoricalWindowEntry>();
let pending: AbortController | undefined;

function close() {
  pending?.abort();
  pending = undefined;
  shown.value = false;
  failed.value = false;
  entry.value = undefined;
}

async function open() {
  close();
  const { battle, windowId, windowVersion, sourceVersion, sourcePackHash, documentId, entryNumber } = props;
  const request = new AbortController();
  pending = request;
  shown.value = true;
  try {
    const result = await api.historicalWindowSharedDocument(entryNumber, documentId,
      {id:windowId,version:windowVersion}, {version:sourceVersion,hash:sourcePackHash}, request.signal);
    if (pending !== request) return;
    if (result.readonly !== true || result.battle !== battle || result.document_id !== documentId
      || result.window_id !== windowId || result.window_version !== windowVersion
      || result.source_version !== sourceVersion || result.source_pack_hash !== sourcePackHash
      || result.entry_number !== entryNumber || typeof result.date_label !== 'string' || !result.date_label.trim()
      || typeof result.text !== 'string' || !result.text.trim()) {
      failed.value = true;
      return;
    }
    entry.value = result;
  } catch {
    if (pending === request) failed.value = true;
  } finally {
    if (pending === request) pending = undefined;
  }
}

watch(() => [props.battle, props.windowId, props.windowVersion, props.sourceVersion,
  props.sourcePackHash, props.documentId, props.entryNumber], close);
onBeforeUnmount(close);
</script>

<template>
  <button type="button" :aria-expanded="shown"
    @click="shown && !failed ? close() : open()">
    {{failed ? '重试读取新版文书' : shown ? '收起新版文书' : '查看新版文书'}}
  </button>
  <div v-if="shown" class="shared-reading" data-testid="window-shared-document-reading">
    <p v-if="failed" role="status">暂不能读取新版文书。若对照已更新，请重新核对窗口版本。</p>
    <p v-else-if="!entry" role="status">正在读取新版文书…</p>
    <template v-else>
      <small>只读回溯版 {{entry.source_version}} · 第 {{entry.entry_number}} 条</small>
      <p>文书条目日期 {{entry.date_label}}</p>
      <p class="shared-text">{{entry.text}}</p>
    </template>
  </div>
</template>

<style scoped>
.shared-reading{margin-block:6px 10px;padding:8px;border-inline-start:2px solid #779ca8;overflow-wrap:anywhere}
.shared-text{white-space:pre-wrap}
</style>
