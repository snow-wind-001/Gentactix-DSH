<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import { api } from '../api';
import { ARCHIVAL_READ_TIMEOUT } from '../archiveReads';
import type { HistoricalArchiveComparison, HistoricalObjectiveRecordStatus } from '../types';

const props = defineProps<{battle: string; version: string}>();
const comparison = ref<HistoricalArchiveComparison>();
const loading = ref(false);
const failure = ref<'' | 'unavailable' | 'timeout'>('');
const retry = ref(0);
const retryButton = ref<HTMLButtonElement|null>(null);
const currentEdition = ref<HTMLElement|null>(null);
let restoreOnRetry = false;
function retryComparison() {
  if (loading.value || !failure.value) return;
  restoreOnRetry = document.activeElement === retryButton.value;
  retry.value++;
}
const labels: Record<HistoricalObjectiveRecordStatus, string> = {
  registered: '已登记出处', not_registered: '未登记', explicit_unavailable: '明示缺载',
  registry_invalid: '登记待核对', phase_missing: '该版未列此阶段',
};
const records = computed(() => comparison.value?.archive_objective_records?.filter(
  row => row.bound !== 'not_registered' || row.latest !== 'not_registered' || !!row.latest_label));
const unregisteredCount = computed(() =>
  (comparison.value?.archive_objective_records?.length ?? 0) - (records.value?.length ?? 0));
const versionsDiffer = computed(() => comparison.value?.bound_version !== comparison.value?.latest_readable_version);

watch(() => [props.battle, props.version, retry.value] as const, async ([battle, version], _, onCleanup) => {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ARCHIVAL_READ_TIMEOUT);
  let obsolete = false;
  onCleanup(() => { obsolete = true; clearTimeout(timer); controller.abort(); });
  const restoreFocus = restoreOnRetry;
  restoreOnRetry = false;
  loading.value = true;
  failure.value = '';
  comparison.value = undefined;
  try {
    const result = await api.historicalArchiveComparison(battle, version, undefined, controller.signal);
    if (obsolete) return;
    controller.signal.throwIfAborted();
    if (!result || result.readonly !== true || result.battle !== battle || result.bound_version !== version || result.window_scope ||
        typeof result.latest_readable_version !== 'string' || !Array.isArray(result.unreadable_newer_versions) ||
        (result.archive_objective_records !== undefined && (!Array.isArray(result.archive_objective_records) ||
          result.archive_objective_records.some(row => !row || typeof row.phase_id !== 'string' || typeof row.label !== 'string' ||
            !Object.hasOwn(labels,row.bound) || !Object.hasOwn(labels,row.latest))))) {
      failure.value = 'unavailable';
      return;
    }
    comparison.value = result;
  } catch {
    if (!obsolete) failure.value = controller.signal.aborted ? 'timeout' : 'unavailable';
  } finally {
    clearTimeout(timer);
    if (!obsolete) {
      loading.value = false;
      if (restoreFocus) {
        await nextTick();
        if (!obsolete && document.activeElement === document.body)
          (failure.value ? retryButton.value : currentEdition.value)?.focus();
      }
    }
  }
}, {immediate:true});
</script>

<template>
  <section class="objective-archive" aria-label="档案目标出处登记" data-testid="archive-objective-overview">
    <p v-if="loading" role="status">正在核对目标资料登记…</p>
    <template v-else-if="failure">
      <p role="status">{{ failure === 'timeout' ? '核对目标资料登记超时，当前史料仍可查阅。' : '暂不能核对目标资料登记，当前史料仍可查阅。' }}</p>
      <button ref="retryButton" type="button" @click="retryComparison">重试核对</button>
    </template>
    <template v-else-if="comparison">
      <p><strong ref="currentEdition" tabindex="-1" data-testid="comparison-current-edition">当前档案 {{comparison.bound_version}}</strong> · 最新可读档案 {{comparison.latest_readable_version}}</p>
      <p class="scope">这里只显示出处登记状态，不能据此判定目标可执行，也不会切换档案。</p>
      <p v-if="comparison.unreadable_newer_versions.length" role="status">
        有 {{comparison.unreadable_newer_versions.length}} 个更新版本暂不可读。
      </p>
      <p v-if="!comparison.archive_objective_records" role="status">当前后端未返回逐阶段的登记状态。</p>
      <template v-else>
        <ul v-if="records?.length">
          <li v-for="row in records" :key="row.phase_id" :data-phase="row.phase_id"
            data-testid="archive-objective-phase-record">
            <strong>{{row.label}}</strong>
            <p v-if="row.latest_label" class="scope" data-testid="latest-archive-phase-label">新版阶段名称 · {{row.latest_label}}</p>
            <dl>
              <div><dt>当前版</dt><dd>{{labels[row.bound]}}</dd></div>
              <div v-if="versionsDiffer"><dt>最新可读版</dt><dd>{{labels[row.latest]}}</dd></div>
            </dl>
            <p v-if="row.bound_reason" class="scope">当前版说明 · {{row.bound_reason}}</p>
            <p v-if="versionsDiffer&&row.latest_reason" class="scope">新版说明 · {{row.latest_reason}}</p>
          </li>
        </ul>
        <p v-if="unregisteredCount">另有 {{unregisteredCount}} 个阶段两版均未登记目标资料。</p>
        <p v-if="!comparison.archive_objective_records.length">没有可比较的阶段登记。</p>
      </template>
    </template>
  </section>
</template>

<style scoped>
.objective-archive { margin-top: 8px; overflow-wrap: anywhere; }
.objective-archive p { margin: 4px 0; }
.objective-archive ul { list-style: none; margin: 8px 0; padding: 0; }
.objective-archive li { padding: 7px 0; border-block-start: 1px solid #31515b; }
.objective-archive dl { display: flex; flex-wrap: wrap; gap: 3px 16px; margin: 3px 0; }
.objective-archive dl div { display: flex; min-width: 0; gap: 6px; }
.objective-archive dd { margin: 0; }
.objective-archive dt,.scope { color: #aac9ce; }
</style>
