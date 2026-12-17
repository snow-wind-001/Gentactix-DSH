<script setup lang="ts">
import { computed } from 'vue';
import { historicalPublicationCopy, historicalSourceUrl } from '../historicalSourceLinks';

const props = defineProps<{ title: string; url?: string }>();
const recorded = computed(() => historicalSourceUrl(props.url));
const copy = computed(() => historicalPublicationCopy(recorded.value));
</script>

<template>
  <span class="publication-link">
    <a v-if="recorded" :href="copy ?? recorded" :title="copy ? '公开刊本副本' : undefined"
      target="_blank" rel="noopener noreferrer">{{ title }}</a>
    <span v-else>{{ title }}</span>
    <small v-if="copy" class="recorded-link"> · <a :href="recorded" target="_blank" rel="noopener noreferrer">原登记链接</a></small>
  </span>
</template>

<style scoped>
.publication-link { overflow-wrap: anywhere; }
.recorded-link { white-space: nowrap; }
a { color: #87d5ce; }
</style>
