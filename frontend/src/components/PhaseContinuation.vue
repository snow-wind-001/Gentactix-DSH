<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { api } from '../api';
import { usePanelActivity } from '../panelActivity';
import type { PhaseContinuationInfo, Snapshot } from '../types';
const props=defineProps<{sessionId:string;busy:boolean}>();
const emit=defineEmits<{snapshot:[Snapshot];busy:[boolean]}>();
const items=ref<{id:string;label:string;start:string}[]>([]),selected=ref(''),version=ref(''),error=ref('');
const declaration=ref<PhaseContinuationInfo|null>(null);
const preview=ref<Awaited<ReturnType<typeof api.previewPhase>>|null>(null);
const activity = usePanelActivity([() => props.sessionId, () => selected.value], label => emit('busy', !!label));
const { pending } = activity;
const unsupported = computed(() => declaration.value?.supported === false);
const unsupportedReason = computed(() => declaration.value?.reason || '当前战局含运行时编组拆合/重编记录（含完整合回）；阶段续接暂不支持完整继承重编分配账（完整合回也暂不支持）；请使用开放分支或新建阶段，等待后续显式重编交接合同');
function clearList() {
  items.value = [];
  selected.value = '';
  version.value = '';
  declaration.value = null;
  preview.value = null;
  error.value = '';
}
watch(() => props.sessionId, clearList);
watch(selected, () => { preview.value = null; if (items.value.length) error.value = ''; });
async function load() {
  if (props.busy) return;
  const request = activity.start();
  if (!request) return;
  preview.value = null;
  error.value = '';
  try {
    const result = await api.phaseCandidates(props.sessionId);
    if (!request.current()) return;
    items.value = result.items;
    version.value = result.world_version;
    declaration.value = result.continuation ?? null;
    if (!result.items.some(item => item.id === selected.value)) selected.value = '';
  } catch (e) {
    if (request.current()) { clearList(); error.value = String(e); }
  } finally { request.finish(); }
}
async function inspect() {
  if (props.busy || !selected.value || unsupported.value) return;
  const request = activity.start();
  if (!request) return;
  error.value = '';
  preview.value = null;
  try {
    const result = await api.previewPhase(props.sessionId, selected.value, version.value);
    if (request.current()) preview.value = result;
  } catch (e) {
    if (request.current()) error.value = String(e);
  } finally { request.finish(); }
}
async function start() {
  const p = preview.value;
  if (props.busy || !p || unsupported.value) return;
  const request = activity.start('打开下一阶段');
  if (!request) return;
  error.value = '';
  try {
    const snap = await api.continuePhase(props.sessionId, selected.value, version.value, {
      organization_revision: p.organization_revision, command_revision: p.command_revision,
    });
    if (request.current()) emit('snapshot', snap);
  } catch (e) {
    if (request.current()) { error.value = String(e); preview.value = null; }
  } finally { request.finish(); }
}
</script>
<template>
 <details data-testid="phase-continuation"><summary>续接已验证阶段</summary>
  <p class="muted">保留实际人员、装备、疲劳、库存及临时任务群。未完成命令按剩余时间续接。目标配置须同版本且时钟相接；时间间隙或计算粒度改变需要先登记。</p>
  <p v-if="unsupported" class="warnbox" role="alert" data-testid="phase-continuation-unsupported">
   {{unsupportedReason}}<template v-if="declaration?.regroup_transaction_count">（已登记重编事务 {{declaration.regroup_transaction_count}} 笔）</template>
  </p>
  <details v-if="unsupported&&declaration?.future_contract" data-testid="phase-continuation-future-contract">
   <summary>后续显式重编交接合同方向</summary>
   <p class="muted">{{declaration.future_contract}}</p>
  </details>
  <button :disabled="busy||pending" @click="load">查找已验证配置</button>
  <p v-if="!items.length" class="muted">尚未选择可续接配置。可先在想定编辑器生成并验证下一计算窗口。</p>
  <label v-if="items.length">下一阶段<select :disabled="busy||pending" v-model="selected" aria-label="续接目标阶段"><option value="">请选择</option><option v-for="r in items" :key="r.id" :value="r.id">{{r.label}} · {{r.start}}</option></select></label>
  <button v-if="selected" :disabled="busy||pending||unsupported" :title="unsupported?unsupportedReason:undefined" @click="inspect">检查继承账</button>
  <p v-if="preview" role="status">起点 {{preview.start}} · 继承 {{preview.handoff.carried.length}} 个单位 · 新进入 {{preview.handoff.entered.length}} · 退出范围 {{preview.handoff.exited.length}}</p>
  <details v-if="preview" data-testid="phase-command-handoff"><summary>任务交接：续接 {{preview.command_handoff.carried.length}} · 阻塞 {{preview.command_handoff.blocked.length}} · 终止 {{preview.command_handoff.terminated.length}}</summary>
   <p>退出任务群成员 {{preview.command_handoff.exited_members.length}}；原编组记录保留。单位智能体在新阶段重新绑定会话。</p>
   <template v-if="preview.command_handoff.initial_command"><p>{{preview.command_handoff.initial_command.scope}}</p><p v-for="r in preview.command_handoff.initial_command.changes" :key="r.unit_id">{{r.name}}：{{r.before_name}} → {{r.after_name}}</p></template>
   <p v-for="r in preview.command_handoff.blocked" :key="r.command_id">待处理：{{r.reason}}</p>
   <p v-for="r in preview.command_handoff.terminated" :key="r.command_id">任务终止：{{r.reason}}</p>
  </details>
  <details v-if="preview"><summary>单位继承明细</summary>
   <p v-for="r in preview.handoff.carried" :key="r.name">{{r.name}}：现员 {{r.current}}，累计伤亡 {{r.casualties}}；装备状态、疲劳和随队库存一并保留。</p>
   <p v-for="r in preview.handoff.entered" :key="r.name">进入范围：{{r.name}}，采用目标配置的显式估计。</p>
   <p v-for="r in preview.handoff.exited" :key="r.name">退出范围：{{r.name}}，完整前态留在来源检查点。</p>
  </details>
  <button v-if="preview" :disabled="busy||pending||unsupported" :title="unsupported?unsupportedReason:undefined" @click="start">{{pending?'正在装载…':'继承并打开下一阶段'}}</button>
  <p v-if="error" role="alert">{{error}}</p>
 </details>
</template>
