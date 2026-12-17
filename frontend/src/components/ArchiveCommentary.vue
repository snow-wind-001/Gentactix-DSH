<script setup lang="ts">
defineProps<{ entry: number; text: string }>();
</script>

<template>
  <section class="archive-commentary" data-testid="archive-commentary" aria-label="DSH 模型讲解">
    <h4>DSH 讲解 · 模型生成</h4>
    <p class="commentary-note">对应第 {{entry}} 条。仅供课堂参考，以固定史料原文和出处为准。</p>
    <p class="commentary-text">{{text}}</p>
  </section>
</template>

<style scoped>
.archive-commentary { margin: 12px 0 18px; padding: 10px 12px; background: var(--panel);
  border: 1px solid var(--line); border-left: 3px solid var(--accent); overflow-wrap: anywhere; }
.archive-commentary h4 { margin: 0; }
.commentary-note { color: var(--muted); font-size: 12px; margin: 4px 0 8px; }
.commentary-text { white-space: pre-wrap; margin: 0; }
</style>
