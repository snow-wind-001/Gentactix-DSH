<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { api, ApiError } from '../api';
import type { LlmConfig } from '../types';

const props = defineProps<{ disabled: boolean; embedded?: boolean }>();
const emit = defineEmits<{ changed: []; testing: [value: boolean] }>();
const open = ref(!!props.embedded);
const current = ref<LlmConfig | null>(null);
const form = reactive({ base_url: '', model: '', api_key: '', max_tokens: 65536, context_window: 262144, timeout_seconds: 900,
  clear_api_key: false, max_steps: 8, max_tool_calls: 16, role_policies: {} as LlmConfig['role_policies'] });
const keyNeedsReentry = ref(false);
const endpointAddress = (value: string) => value.trim().replace(/\/+$/, '');
function editEndpoint(value: string) {
  if (endpointAddress(value) !== endpointAddress(form.base_url)) {
    if (form.api_key) keyNeedsReentry.value = true;
    form.api_key = '';
    form.clear_api_key = false;
  }
  form.base_url = value;
}
const endpointDraft = computed({get: () => form.base_url, set: editEndpoint});
const replacementKey = computed({
  get: () => form.api_key,
  set: (value: string) => {
    form.api_key = value;
    if (value) {
      form.clear_api_key = false;
      keyNeedsReentry.value = false;
    }
  },
});
const roleNames: Record<string, string> = { engine: '战场裁决', strategist: '战略研判', chat: '战局问答', planner: '想定生成', causal: '因果分析', counterfactual: '反事实分支', 'connection-test': '连接测试', 'scenario-builder':'历史想定配置', 'map-annotator':'军事标图' };
const effort = computed({get:()=>{
 const values=[...new Set(Object.values(form.role_policies).map(p=>p.reasoning_effort??'inherit'))];
 return values.length===0?'medium':values.length===1?values[0]:'custom';
},set:(value:string)=>{
 if(value==='custom')return;
 for(const policy of Object.values(form.role_policies))policy.reasoning_effort=value==='inherit'?null:value;
}});
const preset = ref('vllm');
type Operation = 'load' | 'save' | 'test';
type Pending = { kind: Operation; controller: AbortController; timer?: ReturnType<typeof setTimeout> };
let pending: Pending | undefined;
const phase = ref<Operation>();
const verifyingConnection = ref(false);
const working = computed(() => phase.value !== undefined);
const workingMessage = computed(() => phase.value && ({
  load:'正在读取模型配置…', save:'正在保存模型配置…',
  test:verifyingConnection.value ? '正在核对连接测试所用的配置…' : '正在通过 DSH 测试连接…',
}[phase.value]));
const testButton = ref<HTMLButtonElement | null>(null);
const saveButton = ref<HTMLButtonElement | null>(null);
const conflictButton = ref<HTMLButtonElement | null>(null);
const saveReviewButton = ref<HTMLButtonElement | null>(null);
const errorMessage = ref<HTMLElement | null>(null);
const message = ref('');
const error = ref('');
const configurationChanged = ref(false);
const saveUnconfirmed = ref(false);
const needsReview = computed(() => configurationChanged.value || saveUnconfirmed.value);
const editableFields = [
  ['base_url','API 地址'], ['model','模型 ID'], ['max_tokens','输出上限'], ['context_window','上下文容量'],
  ['timeout_seconds','超时'], ['max_steps','运行步骤上限'], ['max_tool_calls','工具调用上限'],
] as const;
const dirty = computed(() => {
  const saved = current.value;
  if (!saved) return false;
  return !!form.api_key || form.clear_api_key || editableFields.some(([key]) => form[key] !== saved[key]) ||
    Object.keys(form.role_policies).length !== Object.keys(saved.role_policies).length ||
    Object.entries(form.role_policies).some(([role, policy]) => {
      const previous = saved.role_policies[role];
      return !previous || policy.max_tokens !== previous.max_tokens || policy.reasoning_effort !== previous.reasoning_effort;
    });
});
watch(dirty, value => { if (value) message.value = ''; }, {flush:'sync'});

function useSaved(value: LlmConfig) {
  if (typeof value?.base_url !== 'string' || typeof value.model !== 'string' ||
      !Number.isFinite(value.timeout_seconds) || !value.role_policies || !Array.isArray(value.presets))
    throw new Error('服务器未返回可读取的模型配置。');
  const policies = Object.fromEntries(Object.entries(value.role_policies).map(([role, policy]) => [role, {...policy}]));
  current.value = value;
  Object.assign(form, {
    ...value, api_key: '', clear_api_key: false,
    role_policies: policies,
  });
  keyNeedsReentry.value = false;
  preset.value = value.provider;
}

function rebaseDraft(saved: LlmConfig, base: LlmConfig, readLabel = '已读取最新配置') {
  const fields = editableFields.filter(([key]) => form[key] !== base[key]);
  const edits = Object.fromEntries(fields.map(([key]) => [key,form[key]]));
  const overlaps = fields.filter(([key]) => saved[key] !== base[key] && saved[key] !== form[key]).map(([,label]) => String(label));
  const policies = Object.entries(form.role_policies).flatMap(([role, draft]) => {
    const before = base.role_policies[role], after = saved.role_policies[role];
    if (!before || !after) return [];
    const changes = (['max_tokens','reasoning_effort'] as const).filter(key => draft[key] !== before[key]);
    if (changes.some(key => after[key] !== before[key] && after[key] !== draft[key])) overlaps.push('角色预算');
    return changes.length ? [[role,Object.fromEntries(changes.map(key => [key,draft[key]]))] as const] : [];
  });
  const keyDraft = form.api_key, target = form.base_url, clearKey = form.clear_api_key;
  useSaved(saved);
  Object.assign(form, edits);
  for (const [role, edit] of policies) Object.assign(form.role_policies[role],edit);
  // Keep a replacement key only for the address where it was entered. A
  // clear action must be reconfirmed since the stored credential may have changed.
  const sameEndpoint = endpointAddress(form.base_url) === endpointAddress(target);
  if (sameEndpoint) form.api_key = keyDraft;
  const updates = [dirty.value ? `${readLabel}，已保留本窗口的修改，请核对后保存。` : `${readLabel}。`];
  if (overlaps.length) updates.push(`另一窗口也修改了${[...new Set(overlaps)].join('、')}。`);
  if (keyDraft && !sameEndpoint) updates.push('地址已变更，请重新填写密钥。');
  if (clearKey) updates.push('请重新确认是否清除已保存的密钥。');
  message.value = updates.join('');
}

function focusedButton(button: HTMLButtonElement | null) {
  return document.activeElement === button ? button : null;
}

function continueKeyboardFocus(origin: HTMLButtonElement | null, nextButton: () => HTMLButtonElement | null) {
  if (!origin) return;
  const panel = origin.closest('dialog');
  void nextTick(() => {
    const target = nextButton();
    if (!target?.isConnected || target.disabled || (panel && !panel.open) || !target.getClientRects().length) return;
    const currentFocus = document.activeElement;
    // A disabled or removed button can leave focus on the document or modal.
    // Do not override focus that the reader has moved to another control.
    if (currentFocus !== origin && currentFocus !== document.body && currentFocus !== panel) return;
    target.focus();
    if (target === conflictButton.value || target === saveReviewButton.value)
      errorMessage.value?.scrollIntoView({block:'nearest'});
  });
}

function showOperationError(reason: unknown, origin: HTMLButtonElement | null) {
  if (reason instanceof ApiError && reason.status === 409 && reason.code === 'llm_config_revision_changed') {
    configurationChanged.value = true;
    error.value = '其他窗口或后端已更新模型配置。请读取最新配置并核对草稿。';
    continueKeyboardFocus(origin, () => conflictButton.value);
  } else error.value = String(reason);
}

function markSaveUnconfirmed(origin: HTMLButtonElement | null) {
  saveUnconfirmed.value = true;
  error.value = '未确认保存结果。已保留输入，请先读取当前配置并核对，再决定是否重试。';
  continueKeyboardFocus(origin, () => saveReviewButton.value);
}

function finish(request: Pending) {
  if (pending !== request) return false;
  clearTimeout(request.timer);
  pending = undefined;
  phase.value = undefined;
  verifyingConnection.value = false;
  if (request.kind === 'test') emit('testing', false);
  return true;
}
function deadline(request: Pending, ms: number, timedOut: string | (() => void)) {
  clearTimeout(request.timer);
  request.timer = setTimeout(() => {
    if (finish(request)) {
      request.controller.abort();
      if (typeof timedOut === 'function') timedOut();
      else error.value = timedOut;
    }
  }, ms);
}
function begin(kind: Operation, ms: number, timedOut: string | (() => void)) {
  const request: Pending = {kind, controller:new AbortController()};
  pending = request;
  phase.value = kind; error.value = ''; message.value = '';
  if (kind === 'test') emit('testing', true);
  deadline(request,ms,timedOut);
  return request;
}
function abortPending(request: Pending) {
  if (!finish(request)) return false;
  request.controller.abort();
  return true;
}
function stopTestWait() {
  if (pending?.kind !== 'test' || !abortPending(pending)) return;
  message.value = '已停止等待，本次不显示结果。后台请求可能仍在运行。';
  void nextTick(() => testButton.value?.focus());
}
function leave() {
  // A save may already have committed. Keep its result or timeout and leave
  // the draft intact. Reads and connection-test waits can be detached.
  if (pending && pending.kind !== 'save') abortPending(pending);
}

async function load(rebase = false) {
  if (working.value) return;
  const checkingSave = saveUnconfirmed.value;
  const reviewAction = () => checkingSave ? saveReviewButton.value : conflictButton.value;
  const origin = rebase ? focusedButton(reviewAction()) : null;
  const request = begin('load', 8000, '读取模型配置超时，可重新读取配置。');
  try {
    const saved = await api.llmConfig(request.controller.signal);
    if (pending !== request) return;
    const previous = current.value;
    if (checkingSave && (saved?.storage?.error || (previous?.configuration_revision &&
        !/^[a-f0-9]{32}$/.test(saved?.configuration_revision ?? ''))))
      throw new Error('尚不能核对当前配置，请稍后再读取。');
    const checkingKey = checkingSave && !!form.api_key;
    if (rebase && previous) rebaseDraft(saved,previous,checkingSave ? '已读取当前生效配置' : undefined);
    else useSaved(saved);
    if (checkingKey) message.value += '无法通过读取确认新密钥。请核对后选择撤销草稿或重新保存。';
    configurationChanged.value = false;
    saveUnconfirmed.value = false;
    if (checkingSave) emit('changed');
  } catch (e) { if (pending === request) error.value = `无法读取模型配置，请确认后端就绪后重试：${e}`; }
  finally {
    if (finish(request)) continueKeyboardFocus(origin,
      () => needsReview.value ? reviewAction() : dirty.value ? saveButton.value : testButton.value);
  }
}
function reload() { if (!dirty.value && !needsReview.value) void load(); }
defineExpose({ reload, leave });
onMounted(() => load());
onBeforeUnmount(() => { if (pending) abortPending(pending); });
watch(open, visible => { if (!visible) leave(); });
function choosePreset() {
  const item = current.value?.presets.find(p => p.id === preset.value);
  if (item) {
    editEndpoint(item.base_url);
    form.model = item.model;
  }
  message.value = ''; error.value = '';
}
function useBattleBudget() {
  const budget = Math.min(form.context_window, Math.max(form.max_tokens, 65536));
  form.max_tokens = budget;
  form.role_policies.engine = { max_tokens: budget,
    reasoning_effort: form.role_policies.engine ? form.role_policies.engine.reasoning_effort : 'medium' };
  message.value = '已同步全局与裁决角色预算，保留当前推理强度。点击保存后生效。';
}
async function save() {
  if (!current.value || working.value || props.disabled || needsReview.value) return;
  const origin = focusedButton(saveButton.value);
  const revision = current.value.configuration_revision;
  const request = begin('save', 12000, () => markSaveUnconfirmed(origin));
  try {
    const saved = await api.saveLlmConfig({ base_url: form.base_url, model: form.model, api_key: form.api_key || null,
      max_tokens: form.max_tokens, context_window: form.context_window, timeout_seconds: form.timeout_seconds,
      clear_api_key: form.clear_api_key, role_policies: form.role_policies, max_steps: form.max_steps, max_tool_calls: form.max_tool_calls,
      expected_configuration_revision: revision },
      request.controller.signal);
    if (pending !== request) return;
    if (revision && (!/^[a-f0-9]{32}$/.test(saved?.configuration_revision ?? '') || saved.configuration_revision === revision)) {
      markSaveUnconfirmed(origin);
      return;
    }
    useSaved(saved);
    message.value = '配置已加密保存，下一次调用使用新配置。战局已保留。';
    emit('changed');
  } catch (e) {
    if (pending !== request) return;
    // A gateway can return 503 after the local write has already committed.
    // Only the API's typed storage rejection confirms this request did not save.
    if (e instanceof ApiError && ([400,403,409,422].includes(e.status) ||
        (e.status === 503 && e.code === 'llm_config_write_rejected'))) showOperationError(e, origin);
    else markSaveUnconfirmed(origin);
  }
  finally { finish(request); }
}
async function testConnection() {
  if (!current.value || dirty.value || working.value || props.disabled || needsReview.value) return;
  const origin = focusedButton(testButton.value);
  // Allow the configured provider timeout plus the catalog check and transit.
  const timeout = (current.value.timeout_seconds + 12) * 1000;
  const {configuration_revision:revision,model,base_url:endpoint} = current.value;
  const unverified = '连接测试有结果，但未能核对当前生效配置。请稍后重试。';
  const request = begin('test', timeout, '连接测试等待超时，未确认结果。后台请求可能仍在运行，可稍后重试。');
  try {
    const result = await api.testLlm(request.controller.signal, revision);
    if (pending !== request) return;
    if (result?.ok !== true || result.model !== model || !model.trim() ||
        (revision && !/^[a-f0-9]{32}$/.test(result.configuration_revision ?? '')))
      throw new Error('未收到可确认的连接测试结果，可重试。');
    if (revision && result.configuration_revision !== revision)
      throw new ApiError(409, '', undefined, undefined, 'llm_config_revision_changed');
    // The backend validates the result before sending it. A peer can still
    // publish while that otherwise valid acknowledgement is in transit.
    verifyingConnection.value = true;
    deadline(request,8000,unverified);
    let saved: LlmConfig;
    try { saved = await api.llmConfig(request.controller.signal); }
    catch { throw new Error(unverified); }
    if (pending !== request) return;
    if (!saved || typeof saved.model !== 'string' || typeof saved.base_url !== 'string' || saved.storage?.error ||
        (revision && !/^[a-f0-9]{32}$/.test(saved.configuration_revision ?? ''))) throw new Error(unverified);
    if ((revision && saved.configuration_revision !== revision) || saved.model !== model ||
        endpointAddress(saved.base_url) !== endpointAddress(endpoint))
      throw new ApiError(409, '', undefined, undefined, 'llm_config_revision_changed');
    message.value = result.model_catalog_status === 'listed' ? `DSH真实连接通过，服务清单已列出 ${result.model}。`
      : `DSH真实连接通过，模型配置为 ${result.model}。服务模型 ID 未独立核对。`;
  } catch (e) { if (pending === request) showOperationError(e, origin); }
  finally { if (finish(request)) emit('changed'); }
}
function discardDraft() {
  if (!current.value || working.value || props.disabled || needsReview.value) return;
  useSaved(current.value);
  message.value = ''; error.value = '';
}
</script>

<template>
  <section class="llm-settings">
    <button v-if="!embedded" class="link" @click="open = !open" :aria-expanded="open">DSH · LLM配置 {{ open ? '▾' : '▸' }}</button>
    <div v-if="open">
      <form v-if="current" class="llm-form" @submit.prevent="save">
        <p class="muted">当前生效：{{ current.model }}<br>{{ current.base_url }}</p>
        <label for="llm-preset">接口预设</label>
        <select id="llm-preset" v-model="preset" @change="choosePreset" :disabled="disabled || working">
          <option v-for="p in current.presets" :key="p.id" :value="p.id">{{ p.label }}</option>
        </select>
        <label for="llm-url">API Base URL</label>
        <input id="llm-url" v-model="endpointDraft" type="url" :disabled="disabled || working" placeholder="http://127.0.0.1:8000/v1">
        <label for="llm-model">模型ID</label>
        <input id="llm-model" v-model="form.model" autocomplete="username" :disabled="disabled || working" placeholder="服务实际提供的模型名称">
        <label for="llm-effort">思考强度（统一设置）</label>
        <select id="llm-effort" v-model="effort" :disabled="disabled || working">
          <option value="custom" disabled>已按角色分别设置</option><option value="medium">中（默认）</option>
          <option value="low">低</option><option value="high">高</option><option value="xhigh">极高</option><option value="inherit">继承DSH默认</option>
        </select>
        <p class="muted">统一选择会应用到全部角色；也可在下方分别调整。保存后对新调用生效。思考强度与输出token上限分别设置。</p>
        <label for="llm-key">API Key · {{ current.api_key_configured ? '已配置' : '未配置' }}</label>
        <input id="llm-key" v-model="replacementKey" type="password" autocomplete="new-password" :disabled="disabled || working"
          :aria-describedby="keyNeedsReentry ? 'llm-key-help llm-key-reentry' : 'llm-key-help'" placeholder="同一地址留空保留已有密钥">
        <label class="check"><input type="checkbox" v-model="form.clear_api_key" :disabled="disabled || working || !!form.api_key" aria-describedby="llm-key-help">清除已有密钥（无鉴权vLLM）</label>
        <p id="llm-key-help" class="muted">同一地址留空且未勾选清除时保留已有密钥，更换地址需重新填写。填写新密钥会取消清除选项。密钥不回显，配置使用认证加密保存，解密密钥存放于独立的用户配置目录。</p>
        <p v-if="keyNeedsReentry" id="llm-key-reentry" class="muted" role="status">API 地址已变更，已清除未保存的密钥。如需鉴权，请重新填写。</p>
        <label for="llm-max-tokens">全局输出token上限（含推理与正文）</label>
        <input id="llm-max-tokens" v-model.number="form.max_tokens" type="number" min="128" max="262144" :disabled="disabled || working">
        <p v-if="form.role_policies.engine" class="muted">战场裁决有效上限：{{ Math.min(form.max_tokens, form.role_policies.engine.max_tokens) }} token（取全局与角色上限较小值）。只提高全局上限不会提高已保存的角色上限。</p>
        <button type="button" @click="useBattleBudget" :disabled="disabled || working">填写裁决建议预算</button>
        <p class="muted">建议为完整战局预留 65,536 token；此按钮保留当前推理强度。上限不是固定消耗，仍受服务实际容量限制。</p>
        <label for="llm-context">上下文容量</label>
        <input id="llm-context" v-model.number="form.context_window" type="number" min="1024" max="2000000" :disabled="disabled || working">
        <p class="muted">256K 对应 262,144 token；对话压缩由 DSH 原生上下文管理负责。实际可用容量取决于模型服务。</p>
        <label for="llm-timeout">超时（秒）</label>
        <input id="llm-timeout" v-model.number="form.timeout_seconds" type="number" min="10" max="1800" :disabled="disabled || working">
        <details class="llm-advanced">
          <summary>角色预算与运行控制</summary>
          <div class="llm-advanced-fields">
            <label for="llm-steps">每次运行步骤上限</label>
            <input id="llm-steps" v-model.number="form.max_steps" type="number" min="1" max="64" :disabled="disabled || working">
            <label for="llm-tools">每次运行工具调用上限</label>
            <input id="llm-tools" v-model.number="form.max_tool_calls" type="number" min="0" max="128" :disabled="disabled || working">
            <div v-for="(policy, role) in form.role_policies" :key="role" class="role-budget">
              <label :for="`budget-${role}`">{{ roleNames[role] || role }} · 输出token</label>
              <input :id="`budget-${role}`" v-model.number="policy.max_tokens" type="number" min="128" max="262144" :disabled="disabled || working">
              <label :for="`effort-${role}`">推理强度</label>
              <select :id="`effort-${role}`" v-model="policy.reasoning_effort" :disabled="disabled || working">
                <option :value="null">继承DSH默认</option><option value="low">低</option><option value="medium">中</option><option value="high">高</option><option value="xhigh">极高</option>
              </select>
            </div>
            <p class="muted">角色输出受全局上限约束。继承DSH默认可能启用高推理强度，并不代表关闭推理。推理强度是否受支持由模型服务决定。</p>
          </div>
        </details>
        <p v-if="current.storage" class="muted">加密配置：{{ current.storage.path }}</p>
        <p v-if="current.storage?.error" class="bad" role="alert">{{ current.storage.error }}</p>
        <p class="muted">DeepSeek当前推荐ID为deepseek-flash；也可填写兼容别名deepseek-v4-flash。vLLM需填写服务实际提供的模型 ID。</p>
        <p v-if="dirty" id="llm-draft-status" class="muted" aria-live="polite">有未保存的更改。保存或撤销更改后可测试连接。</p>
        <div class="llm-actions">
          <button ref="saveButton" type="submit" :disabled="disabled || working || needsReview">保存配置</button>
          <button v-if="dirty" type="button" @click="discardDraft" :disabled="disabled || working || needsReview">撤销未保存更改</button>
          <button ref="testButton" type="button" @click="testConnection" :disabled="disabled || working || dirty || needsReview" :aria-describedby="dirty ? 'llm-draft-status' : undefined">测试当前连接</button>
          <button v-if="saveUnconfirmed" ref="saveReviewButton" type="button" @click="load(true)" :disabled="working">读取当前配置并核对保存结果</button>
          <button v-else-if="configurationChanged" ref="conflictButton" type="button" @click="load(true)" :disabled="working"
            :aria-describedby="error ? 'llm-operation-error' : undefined">读取最新配置并核对草稿</button>
          <button v-if="phase === 'test'" type="button" @click="stopTestWait">停止等待</button>
        </div>
      </form>
      <p v-if="workingMessage" role="status">{{ workingMessage }}</p>
      <p v-else-if="message" role="status">{{ message }}</p>
      <p v-if="error" id="llm-operation-error" ref="errorMessage" class="bad" role="alert">{{ error }}</p>
      <button v-if="!current" @click="load()" :disabled="working">重新读取配置</button>
    </div>
  </section>
</template>

<style scoped>
.llm-settings { border-top: 1px solid var(--border, #343b49); padding-top: 12px; margin: 12px 0; }
.llm-form, .llm-advanced-fields, .role-budget { display: grid; grid-template-columns: minmax(0, 1fr); gap: 7px; }
.llm-settings input, .llm-settings select { box-sizing: border-box; width: 100%; min-width: 0; }
.llm-settings label, .llm-settings p { overflow-wrap: anywhere; }
.llm-settings p { margin: 4px 0; line-height: 1.7; }
.llm-form > :is(p, details, .check, .llm-actions, button), .llm-advanced-fields > :is(.role-budget, p) { grid-column: 1 / -1; min-width: 0; }
.llm-form > button { justify-self: start; }
.llm-settings .check { display: flex; align-items: center; gap: 6px; }
.llm-settings .check input { width: auto; flex: none; }
.llm-advanced { margin: 8px 0; }
.llm-advanced summary { cursor: pointer; }
.llm-advanced-fields { margin-top: 10px; }
.role-budget { padding: 10px 0; border-bottom: 1px solid var(--border); }
.llm-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
@media (min-width: 761px) {
  .llm-form, .llm-advanced-fields, .role-budget {
    grid-template-columns: minmax(0, 170px) minmax(0, 1fr);
    gap: 10px 18px;
    align-items: center;
  }
}
@media (max-width: 760px) {
  .llm-settings label:not(.check) { margin-top: 5px; }
}
</style>
