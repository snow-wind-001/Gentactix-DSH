<script setup lang="ts">
defineProps<{
  comparison: 'unrecorded' | 'same_id' | 'different_id';
  rosterParentName?: string;
}>();
</script>

<template>
  <p class="roster-context" data-testid="historical-roster-parent-context" :data-comparison="comparison">
    <template v-if="comparison === 'unrecorded'">名册未登记该单位上级</template>
    <template v-else>名册登记上级 {{rosterParentName}} ·
      {{comparison === 'same_id' ? '与阶段所载单位为同一编号' : '与阶段所载单位为不同编号'}}
    </template>
  </p>
</template>

<style scoped>
.roster-context{color:#a8c3cc;font-size:12px;overflow-wrap:anywhere}
</style>
