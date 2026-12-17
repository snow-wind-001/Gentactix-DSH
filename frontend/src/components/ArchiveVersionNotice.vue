<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { api } from '../api';
import type { HistoricalArchiveComparison, HistoricalObjectiveAvailability, HistoricalObjectiveRecordStatus, HistoricalWindowEntry, HistoricalWindowSharedDocument } from '../types';
import ArchiveWindowSharedDocumentPreview from './ArchiveWindowSharedDocumentPreview.vue';
import HistoricalSourceLink from './HistoricalSourceLink.vue';

const props = defineProps<{battle:string; boundVersion:string; windowId:string; windowVersion:string}>();
const comparison = ref<HistoricalArchiveComparison>();
const windowScope = computed(() => comparison.value?.window_scope);
const archiveEvidence = computed(() => comparison.value?.window_archive_evidence);
const stageLabels = computed(() => new Map(archiveEvidence.value?.stages.map(stage=>[stage.phase_id, stage.label])));
const latestArchiveEvidence = computed(() => {
  const candidate = comparison.value?.window_latest_archive_evidence;
  const bound = archiveEvidence.value;
  if (!candidate || !bound?.boundaries.length
    || candidate.source_version !== comparison.value?.latest_readable_version
    || candidate.source_version === bound.source_version
    || !Array.isArray(candidate.boundaries) || candidate.boundaries.length !== bound.boundaries.length) return;
  if (!candidate.boundaries.every((row, index) => row?.from_phase_id === bound.boundaries[index].from_phase_id
    && row.to_phase_id === bound.boundaries[index].to_phase_id
    && Array.isArray(row.direct_references) && Array.isArray(row.reverse_references)
    && row.carryover_status === 'not_established_by_archive')) return;
  return candidate;
});
const latestBoundaries = computed(() => latestArchiveEvidence.value?.boundaries.map(row => ({
  ...row,
  links: [...row.direct_references, ...row.reverse_references],
  sharedDocuments: Array.isArray(row.shared_documents) && row.shared_documents.length === row.shared_document_count
    && row.shared_documents.every(validSharedDocument) ? row.shared_documents : [],
})));
function archiveNumber(value: number) {
  return Number.isSafeInteger(value) && value > 0;
}
function validSharedDocument(doc: HistoricalWindowSharedDocument) {
  return !!doc && typeof doc.document_id === 'string' && !!doc.document_id
    && archiveNumber(doc.entry_number)
    && [doc.from_entries, doc.to_entries].every(entries =>
      Array.isArray(entries) && entries.length > 0 && entries.every(archiveNumber))
    && Array.isArray(doc.sources) && doc.sources.length > 0
    && doc.sources.every(source => source && [source.id, source.title, source.url, source.locator]
      .every(value => typeof value === 'string' && !!value.trim()));
}
const chronologyLabels = {
  later_archive_direct_reference: '有直接先后引用',
  later_archive_reverse_reference: '史料所载顺序与窗口登记相反',
  later_archive_shared_context: '只有共引文书，未登记直接关联',
  no_reference_for_pair: '未登记直接关联',
  phase_not_in_later_archive: '新版缺少至少一侧的阶段',
};
const matchingPhases = computed(() => windowScope.value?.declared_phases.filter(phase=>phase.status==='unchanged').length ?? 0);
const phaseLabels = {unchanged:'条目相同',changed:'条目有变',missing:'新版未列',added:'新版新增'};
const objectiveRows = computed(() => {
  const scope = windowScope.value;
  if (!scope?.objective_records) return undefined;
  const rows = new Map(scope.objective_records.map(row => [row.phase_id, row]));
  const versionsDiffer = comparison.value?.bound_version !== comparison.value?.latest_readable_version;
  return scope.declared_phases.map(phase => {
    const record = rows.get(phase.id);
    return {phase, record, boundReason: objectiveReason(record, 'bound'),
      latestReason: versionsDiffer ? objectiveReason(record, 'latest') : undefined};
  });
});
function objectiveReason(record: HistoricalObjectiveAvailability | undefined, side: 'bound' | 'latest') {
  const reason = record?.[side === 'bound' ? 'bound_reason' : 'latest_reason'];
  return record?.[side] === 'explicit_unavailable' && typeof reason === 'string' ? reason.trim() : undefined;
}
const objectiveLabels:Record<HistoricalObjectiveRecordStatus,string> = {
  registered:'已登记出处',not_registered:'未登记',explicit_unavailable:'明示缺载',
  registry_invalid:'登记待核对',phase_missing:'新版未列此阶段',
};
const loading = ref(false);
const failed = ref(false);
const refresh = ref(0);
const selectedEntry = ref<number>();
const entryText = ref<HistoricalWindowEntry>();
const entryFailed = ref(false);
let entryRequest:AbortController|undefined;

function closeEntry() {
  entryRequest?.abort();
  entryRequest = undefined;
  selectedEntry.value = undefined;
  entryText.value = undefined;
  entryFailed.value = false;
}

async function readEntry(entry:{entry_number:number;date_label:string}) {
  closeEntry();
  const evidence = archiveEvidence.value;
  if (!evidence) return;
  const {battle, windowId, windowVersion} = props;
  const source = {version:evidence.source_version, hash:evidence.source_pack_hash};
  const current = new AbortController();
  entryRequest = current;
  selectedEntry.value = entry.entry_number;
  try {
    const result = await api.historicalWindowEntry(entry.entry_number, {id:windowId,version:windowVersion},
      source, current.signal);
    if (entryRequest!==current) return;
    if (result.readonly!==true || result.battle!==battle || result.window_id!==windowId ||
        result.window_version!==windowVersion || result.source_version!==source.version ||
        result.source_pack_hash!==source.hash || result.entry_number!==entry.entry_number ||
        result.date_label!==entry.date_label || typeof result.text!=='string' || !result.text.trim()) {
      entryFailed.value = true;
      return;
    }
    entryText.value = result;
  } catch {
    if (entryRequest===current) entryFailed.value = true;
  } finally {
    if (entryRequest===current) entryRequest = undefined;
  }
}
onBeforeUnmount(closeEntry);
const fieldLabels: Record<string,string> = {
  phases:'阶段资料', units:'单位名册', coverage:'覆盖范围', sources:'既有出处', objective_bindings:'目标资料登记',
};
watch(() => [props.battle, props.boundVersion, props.windowId, props.windowVersion, refresh.value] as const,
  async ([battle, version, id, windowVersion], _, onCleanup) => {
  const controller = new AbortController();
  onCleanup(() => controller.abort());
  closeEntry();
  comparison.value = undefined;
  failed.value = false;
  loading.value = true;
  try {
    const result = await api.historicalArchiveComparison(battle, version, {id, version:windowVersion}, controller.signal);
    if (controller.signal.aborted) return;
    if (result.battle !== battle || result.bound_version !== version || !result.readonly ||
        (result.window_archive_evidence && result.window_archive_evidence.source_version !== version) ||
        result.window_scope?.window_id !== id || result.window_scope.window_version !== windowVersion) {
      failed.value = true;
      return;
    }
    comparison.value = result;
  } catch {
    if (!controller.signal.aborted) failed.value = true;
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}, {immediate: true});
</script>

<template>
  <div class="archive-version-notice" data-testid="window-archive-comparison">
    <div role="status" aria-live="polite" aria-atomic="true">
      <p v-if="loading">正在核对回溯档案版本…</p>
      <p v-else-if="failed">暂不能比较回溯档案，当前窗口仍使用已绑定版本。</p>
      <template v-else-if="comparison">
        <p><strong>窗口绑定 {{comparison.bound_version}}</strong> · 最新可读回溯 {{comparison.latest_readable_version}}</p>
        <p v-if="comparison.change_kind==='archive_only'">
          比较范围内只发现回溯资料差异。窗口仍使用已绑定版本。
        </p>
        <p v-else-if="comparison.change_kind==='review_required'">
          {{comparison.bound_version===comparison.latest_readable_version?'资料':'差异'}}待复核（{{comparison.review_fields.map(field=>fieldLabels[field]??field).join('、')}}）。
          窗口不会自动切换版本。
        </p>
        <p v-if="comparison.objective_binding_validation?.bound==='missing_or_invalid'||comparison.objective_binding_validation?.latest==='missing_or_invalid'"
          data-testid="archive-objective-review-warning">目标资料登记缺失或不一致，不能确认其来源。已通过封存校验的史料仍可回溯查阅。</p>
        <p v-if="comparison.unreadable_newer_versions.length">
          {{comparison.unreadable_newer_versions.length}} 个更新的封存版本暂不可读。
        </p>
      </template>
    </div>
    <div v-if="windowScope&&comparison&&comparison.bound_version!==comparison.latest_readable_version" data-testid="window-declared-phase-comparison">
      <p>窗口登记阶段 {{matchingPhases}}/{{windowScope.declared_phases.length}} 条相同。仅比较阶段条目。</p>
      <p v-if="windowScope.phase_order_changed">新版改变了仍保留的窗口阶段顺序。</p>
      <details v-if="windowScope.other_phase_differences.length || matchingPhases!==windowScope.declared_phases.length || windowScope.phase_order_changed">
        <summary>查看阶段差异</summary>
        <ul aria-label="窗口登记的阶段">
          <li v-for="phase in windowScope.declared_phases" :key="phase.id">
            {{phase.label}}<small v-if="phase.id===windowScope.opening_phase_id"> · 开局</small> · {{phaseLabels[phase.status]}}
            <small v-if="phase.latest_label"> · 新版阶段名称 {{phase.latest_label}}</small>
          </li>
        </ul>
        <template v-if="windowScope.other_phase_differences.length">
          <p>以下阶段不在本窗口的阶段清单中。</p>
          <ul aria-label="档案其他阶段的差异">
            <li v-for="phase in windowScope.other_phase_differences" :key="phase.id">
              {{phase.label}} · {{phaseLabels[phase.status]}}
              <small v-if="phase.latest_label"> · 新版阶段名称 {{phase.latest_label}}</small>
            </li>
          </ul>
        </template>
      </details>
    </div>
    <details v-if="objectiveRows?.length&&comparison" data-testid="window-objective-records" class="archive-evidence">
      <summary>查看各阶段的目标资料登记</summary>
      <p class="archive-help">仅核对档案中的出处登记，不判定目标是否可执行，也不改变窗口绑定。</p>
      <ul aria-label="各阶段的目标资料登记">
        <li v-for="{phase, record, boundReason, latestReason} in objectiveRows" :key="phase.id" :data-phase="phase.id">
          <strong>{{phase.label}}</strong><template v-if="phase.id===windowScope?.opening_phase_id"> · 开局</template>
          <p v-if="phase.latest_label" class="objective-reason">新版阶段名称 · {{phase.latest_label}}</p>
          <small v-if="record">
            绑定版 {{comparison.bound_version}} {{objectiveLabels[record.bound]}}
            <template v-if="comparison.bound_version!==comparison.latest_readable_version">
              · 回溯版 {{comparison.latest_readable_version}} {{objectiveLabels[record.latest]}}
            </template>
          </small>
          <small v-else>当前返回未列登记状态。</small>
          <p v-if="boundReason" class="objective-reason" data-testid="bound-objective-reason">绑定版说明 · {{boundReason}}</p>
          <p v-if="latestReason" class="objective-reason" data-testid="latest-objective-reason">回溯版说明 · {{latestReason}}</p>
        </li>
      </ul>
    </details>
    <div v-if="comparison" data-testid="window-archive-evidence" class="archive-evidence">
      <p v-if="!archiveEvidence">当前后端未提供相邻阶段史料核对。</p>
      <template v-else>
        <p v-if="archiveEvidence.status==='single_phase'">当前窗口只登记了一个阶段，没有相邻阶段可核对。</p>
        <template v-else>
          <p><strong>相邻阶段史料（绑定版 {{archiveEvidence.source_version}}）</strong></p>
          <p>窗口登记有 {{archiveEvidence.boundaries.length}} 处阶段交界。现有档案不能据此确认人员、装备、库存或任务群的交接。</p>
        </template>
        <details v-if="archiveEvidence.stages.length">
          <summary>{{archiveEvidence.status==='single_phase' ? '查看本阶段原帧出处' : '查看交界与原帧出处'}}</summary>
          <p class="archive-help">条号、日期和出处均来自绑定版 {{archiveEvidence.source_version}}。可以在这里读原条目，也可在历史战役回溯分析中按同版条号查阅上下文。</p>
          <ul v-if="archiveEvidence.boundaries.length" aria-label="交界史料情况">
            <li v-for="item in archiveEvidence.boundaries" :key="`${item.from_phase_id}/${item.to_phase_id}`">
              {{stageLabels.get(item.from_phase_id)}} → {{stageLabels.get(item.to_phase_id)}}
              <small>{{item.chronology_link_count ? `已登记 ${item.chronology_link_count} 条前后史料关联` : '仅有登记顺序，未登记直接关联'}}</small>
            </li>
          </ul>
          <ol aria-label="绑定版阶段和史料帧" class="archive-stages">
            <li v-for="stage in archiveEvidence.stages" :key="stage.phase_id">
              <strong>{{stage.label}}</strong>
              <ul v-if="stage.bound_entries.length" aria-label="绑定版史料帧" class="archive-entry-list">
                <li v-for="entry in stage.bound_entries" :key="entry.entry_number">
                  <details v-if="entry.sources?.length" :data-archive-entry="entry.entry_number">
                    <summary>第 {{entry.entry_number}} 条 · {{entry.date_label}}</summary>
                    <ul aria-label="本帧出处">
                      <li v-for="source in entry.sources" :key="`${source.id}/${source.locator}`">
                        <HistoricalSourceLink :title="source.title ?? source.id ?? '公开史料'" :url="source.url" />
                        <template v-if="source.locator"> · {{source.locator}}</template>
                      </li>
                    </ul>
                    <button type="button" :aria-expanded="selectedEntry===entry.entry_number"
                      @click="selectedEntry===entry.entry_number&&!entryFailed ? closeEntry() : readEntry(entry)">
                      {{selectedEntry!==entry.entry_number ? '查看原条目' : entryFailed ? '重试读取原条目' : '收起原条目'}}
                    </button>
                    <div v-if="selectedEntry===entry.entry_number" class="archive-entry-reading"
                      data-testid="archive-entry-reading" role="status">
                      <p v-if="entryFailed">暂不能核对该原条目，未更改窗口绑定。</p>
                      <template v-else-if="entryText">
                        <small>绑定版 {{entryText.source_version}} · 第 {{entryText.entry_number}} 条</small>
                        <p class="archive-entry-text">{{entryText.text}}</p>
                      </template>
                      <p v-else>正在读取绑定版原条目…</p>
                    </div>
                  </details>
                  <p v-else>第 {{entry.entry_number}} 条 · {{entry.date_label}}<small>当前返回未列本帧出处。</small></p>
                </li>
              </ul>
              <p v-else>本阶段未登记绑定的史料帧。</p>
              <ul v-if="stage.sources.length" aria-label="阶段资料出处">
                <li v-for="source in stage.sources" :key="`${source.source_id}/${source.locator}`">
                  <HistoricalSourceLink :title="source.title" :url="source.url" /> · {{source.locator}}
                </li>
              </ul>
            </li>
          </ol>
        </details>
      </template>
    </div>
    <details v-if="latestArchiveEvidence && latestBoundaries?.length"
      data-testid="window-latest-archive-evidence" class="archive-evidence">
      <summary>查看新版交界史料（{{latestArchiveEvidence.source_version}}）</summary>
      <p class="archive-help">按原窗口登记的阶段对核对新版。下列条号和出处只用于回溯查阅，不改变窗口绑定，也不证明状态交接。</p>
      <ul aria-label="新版交界史料">
        <li v-for="row in latestBoundaries" :key="`${row.from_phase_id}/${row.to_phase_id}`"
          :data-boundary="`${row.from_phase_id}/${row.to_phase_id}`">
          <strong>{{stageLabels.get(row.from_phase_id)}} → {{stageLabels.get(row.to_phase_id)}}</strong>
          <small>{{chronologyLabels[row.status]}}</small>
          <ul v-if="row.links.length" aria-label="新版原帧出处">
            <li v-for="link in row.links" :key="`${link.from.entry_number}/${link.to.entry_number}`">
              <small>第 {{link.from.entry_number}} 条（{{link.from.date_label}}） → 第 {{link.to.entry_number}} 条（{{link.to.date_label}}）</small>
              <p>{{link.note}}</p>
              <ul aria-label="先后关联出处">
                <li v-for="source in link.sources" :key="`${source.id}/${source.locator}`">
                  <HistoricalSourceLink :title="source.title" :url="source.url" /> · {{source.locator}}
                </li>
              </ul>
            </li>
          </ul>
          <ul v-if="row.sharedDocuments.length" aria-label="共引文书出处" class="archive-shared-documents">
            <li v-for="doc in row.sharedDocuments" :key="doc.document_id" :data-document="doc.document_id">
              <small>共引文书 · 回溯版第 {{doc.entry_number}} 条</small>
              <p>左侧阶段原帧 {{doc.from_entries.join('、')}}，右侧阶段原帧 {{doc.to_entries.join('、')}}。</p>
              <ul aria-label="文书出处">
                <li v-for="source in doc.sources" :key="`${source.id}/${source.locator}`">
                  <HistoricalSourceLink :title="source.title" :url="source.url" /> · {{source.locator}}
                </li>
              </ul>
              <ArchiveWindowSharedDocumentPreview :battle="battle" :window-id="windowId" :window-version="windowVersion"
                :source-version="latestArchiveEvidence.source_version" :source-pack-hash="latestArchiveEvidence.source_pack_hash"
                :document-id="doc.document_id" :entry-number="doc.entry_number" />
            </li>
          </ul>
          <p v-else-if="row.shared_document_count > 0" class="archive-help">当前未提供可核对的文书条号和出处。</p>
        </li>
      </ul>
    </details>
    <p v-else-if="comparison?.window_latest_archive_evidence" class="archive-help"
      data-testid="window-latest-archive-mismatch">
      新版交界史料与当前对照不一致，仍可查看绑定版出处。
      <button type="button" @click="refresh++">重新核对新版</button>
    </p>
    <button v-if="failed" type="button" @click="refresh++">重新核对版本</button>
  </div>
</template>

<style scoped>
.archive-version-notice{margin:6px 0 10px;padding:8px 10px;border-inline-start:2px solid #75aaa9;background:#102731;color:#d1dde1;line-height:1.5;overflow-wrap:anywhere}
.archive-version-notice p{margin:0 0 4px}
.archive-version-notice p:last-child{margin-bottom:0}
.archive-version-notice [data-testid="window-declared-phase-comparison"]{margin-top:4px}
.archive-version-notice details{margin-top:4px}
.archive-version-notice summary{cursor:pointer}
.archive-version-notice ul{margin:4px 0;padding-inline-start:1.35em}
.archive-evidence{margin-top:8px;padding-top:8px;border-top:1px solid #36515c}
.archive-evidence small{display:block;color:#a9bec6}
.archive-help{color:#a9bec6}
.archive-evidence .archive-shared-documents{margin-block:6px;padding-inline-start:1.1em}
.archive-evidence .objective-reason{margin:3px 0 7px;color:#d1dde1}
.archive-evidence .archive-stages{margin:8px 0 0;padding-inline-start:1.35em}
.archive-evidence .archive-entry-list{list-style:none;padding-inline-start:0}
.archive-entry-list summary{color:#bfe4e3}
.archive-entry-reading{margin-top:4px;padding:6px 8px;border-inline-start:2px solid #648e9a}
.archive-entry-text{white-space:pre-line}
.archive-stages>li{margin-bottom:8px}
.archive-version-notice button{margin-top:6px}
</style>
