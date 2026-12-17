<script setup lang="ts">
import { computed } from 'vue';
import type { HistoricalEvidence, HistoricalInitialSnapshot } from '../types';
import HistoricalSourceLink from './HistoricalSourceLink.vue';

const props = defineProps<{
  evidence: HistoricalEvidence[];
  sources?: HistoricalInitialSnapshot['definition']['sources'];
}>();
const entries = computed(() => props.evidence.map(reference => {
  const source = props.sources && Object.hasOwn(props.sources, reference.source_id)
    ? props.sources[reference.source_id] : undefined;
  return {
    ...reference,
    title: source?.title ?? reference.source_id,
    publisher: source?.publisher,
    url: source?.url,
  };
}));
</script>

<template>
  <ul v-if="entries.length" class="evidence-list" aria-label="出处">
    <li v-for="entry in entries" :key="entry.source_id + '/' + entry.locator" :data-source-id="entry.source_id">
      <HistoricalSourceLink :title="entry.title" :url="entry.url" />
      <small><span v-if="entry.publisher">{{ entry.publisher }} · </span>{{ entry.locator }}</small>
    </li>
  </ul>
</template>

<style scoped>
.evidence-list{margin:4px 0 8px;padding-inline-start:17px;color:#c5d7da;font-size:12px}
.evidence-list small{overflow-wrap:anywhere}
.evidence-list small{display:block;color:#adbac8;font-size:11px}
</style>
