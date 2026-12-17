<script setup lang="ts">
import { historicalDatePrecision } from '../historicalDatePrecision';
import {computed,nextTick,onBeforeUnmount,ref,shallowRef,watch} from 'vue';
import {api} from '../api';
import { ARCHIVAL_READ_TIMEOUT, archiveParentReviewsMatch, confirmArchiveIndexInvalidation, readInvalidation,
  type ArchiveReadInvalidation } from '../archiveReads';
import type {HistoricalEventTransition,HistoricalInitialSnapshot,HistoricalMeasurement,HistoricalParentReview,HistoricalParentReviewState,HistoricalPhaseRelationship,HistoricalRosterUnit,HistoryReplay} from '../types';
import HistoricalEvidenceList from './HistoricalEvidenceList.vue';
import HistoricalRosterParentContext from './HistoricalRosterParentContext.vue';
import HistoricalSourceLink from './HistoricalSourceLink.vue';
import { historicalMeasurementDocuments } from '../historicalMeasurementDocuments';
import { historicalTransitionLabels } from '../historicalTransitionLabels';

const props=defineProps<{battle:string;initial?:HistoricalInitialSnapshot;operationBound?:boolean;
  archive?:HistoryReplay;archiveSessionId?:string;archivePhaseId?:string;archiveInstance?:string;panelVisible?:boolean}>();
const emit = defineEmits<{ 'open-archive': [cursor: number]; 'phase-selected': [phaseId: string];
  'archive-invalidated': [id: string, instance: string, why: ArchiveReadInvalidation] }>();
const profile=ref<HistoricalInitialSnapshot|null>(null),loading=ref(false),error=ref('');
const query=ref(''),team=ref('all'),phase=ref('');
type CoverageFilter = 'all' | 'complete' | 'partial' | 'unknown' | 'undeclared';
const coverageFilter = ref<CoverageFilter>('all');
const showAllMeasurements = ref(false);
const measurementUnit = ref('');
const measurementSection = ref<HTMLDetailsElement | null>(null);
const measurementUnitFilter = ref<HTMLSelectElement | null>(null);
const parentReviews = shallowRef<Record<string, HistoricalParentReview>>({});
const reviewStates = shallowRef<Record<string,HistoricalParentReviewState>>();
const reviewFilter = ref<'all'|HistoricalParentReviewState>('all');
const reviewStatus = ref<'unbound'|'loading'|'ready'|'unavailable'>('unbound');
const reloadReviews = ref(0);
const reviewLabels:Record<HistoricalParentReviewState,string> = {
  source_uncertain:'出处仍待核',scope_reviewed:'已有范围复核意见',unreviewed:'未登记复核意见',
};
const reviewCounts = computed(() => {
  const counts = {source_uncertain:0,scope_reviewed:0,unreviewed:0};
  for (const state of Object.values(reviewStates.value ?? {})) counts[state]++;
  return counts;
});
let generation=0,controller:AbortController|undefined;
async function load(){
  const current=++generation;
  controller?.abort();controller=new AbortController();
  error.value='';profile.value=null;loading.value=false;
  if(props.initial){
    profile.value=props.initial;
    const savedPhase = props.initial.definition.phases.find(item => item.id === props.archivePhaseId);
    phase.value = savedPhase?.id ?? props.initial.phase_id;
    return;
  }
  if(!props.battle)return;
  loading.value=true;
  try{
    const data=await api.historicalInitial(props.battle,controller.signal);
    if(current!==generation)return;
    profile.value=data.initial;phase.value=data.initial?.phase_id??'';
  }catch(e){if(current===generation)error.value=String(e);}
  finally{if(current===generation)loading.value=false;}
}
watch(()=>[props.battle,props.initial?.definition_hash,props.initial?.phase_id],()=>{
  query.value='';team.value='all';coverageFilter.value='all';showAllMeasurements.value=false;measurementUnit.value='';void load();
},{immediate:true});
watch(() => [props.archiveSessionId, props.archive?.dataset_hash, props.initial?.definition_hash,
    props.archiveInstance, props.panelVisible, reloadReviews.value] as const,
  async ([id, digest, definitionHash, instance, visible], _, onCleanup) => {
  parentReviews.value = {};
  reviewStates.value = undefined;
  reviewFilter.value = 'all';
  reviewStatus.value = 'unbound';
  const initial = props.initial;
  if (!id || !digest || !definitionHash || !initial || visible === false) return;
  const request = new AbortController();
  const deadline = setTimeout(() => {
    request.abort();
    reviewStatus.value = 'unavailable';
  }, ARCHIVAL_READ_TIMEOUT);
  onCleanup(() => { clearTimeout(deadline); request.abort(); });
  reviewStatus.value = 'loading';
  try {
    const result = await api.archivalParentReviews(id, digest, request.signal, instance);
    if (request.signal.aborted) return;
    if (!archiveParentReviewsMatch(result,id,digest,initial,instance)) {
      const why = await confirmArchiveIndexInvalidation(result,id,digest,instance,request.signal);
      if (request.signal.aborted) return;
      if (instance && why) { emit('archive-invalidated',id,instance,why); return; }
      reviewStatus.value = 'unavailable';
      return;
    }
    parentReviews.value = result.entries;
    reviewStates.value = result.review_state_by_parent;
    reviewStatus.value = 'ready';
  } catch (error) {
    if (!request.signal.aborted) {
      const why = readInvalidation(error,id);
      if (instance && why) emit('archive-invalidated',id,instance,why);
      else reviewStatus.value = 'unavailable';
    }
  } finally { clearTimeout(deadline); }
}, {immediate: true});
onBeforeUnmount(()=>{generation++;controller?.abort();});
const all=computed(()=>profile.value?.definition.units??[]);
const selectedPhase = computed(() => profile.value?.definition.phases.find(item => item.id === phase.value));
const selectedAppendix = computed(() => selectedPhase.value?.archive_only ? selectedPhase.value : undefined);
function positionLabel(unit: HistoricalRosterUnit) {
  const position = unit.facts.position.value;
  if (!position) return '待定位';
  const label = position.kind === 'deployment_area_reference' ? '区域参考，非单位阵位'
    : position.kind === 'unit_position' ? '本档记录的单位位置' : '位置记录类型待核';
  return position.phase_id !== phase.value ? `${label} · 不适用于所选阶段` : label;
}
function positionStage(unit: HistoricalRosterUnit) {
  const id = unit.facts.position.value?.phase_id;
  if (!id) return '';
  const stage = profile.value?.definition.phases.find(row => row.id === id);
  return stage ? `${stage.label} · ${stage.date.label}` : '该记录的阶段未在本档显示';
}
const frozenDocumentCursors = computed(() => new Map(
  (props.archive?.source_snapshot?.events ?? []).flatMap((entry, cursor) =>
    entry.archive_entry_id ? [[entry.archive_entry_id, cursor] as const] : [])));
function openParentReviewDocument(id: string) {
  const cursor = frozenDocumentCursors.value.get(id);
  if (cursor !== undefined) emit('open-archive', cursor);
}
const appendixEntries = computed(() => {
  const appendix = selectedAppendix.value;
  const events = props.archive?.source_snapshot?.events;
  if (!appendix || !events || !props.initial) return [];
  const documents = new Set(appendix.archive_document_ids);
  const operations = new Set(appendix.operations?.map(operation => operation.id));
  return events.flatMap((entry, cursor) => {
    const binding = entry.historical_binding;
    const matches = (entry.archive_entry_id && documents.has(entry.archive_entry_id))
      || (binding?.phase_id === appendix.id && operations.has(binding.operation_id));
    return matches ? [{ entry, cursor }] : [];
  });
});
const byId=computed(()=>new Map(all.value.map(u=>[u.id,u])));
function rosterParentContext(childId: string, phaseParentId: string): {
  comparison: 'unrecorded' | 'same_id' | 'different_id'; rosterParentName?: string;
} {
  const rosterParentId = byId.value.get(childId)?.parent_id;
  if (!rosterParentId) return {comparison: 'unrecorded'};
  return {
    comparison: rosterParentId === phaseParentId ? 'same_id' : 'different_id',
    rosterParentName: byId.value.get(rosterParentId)?.name ?? rosterParentId,
  };
}
const phasePresences = computed(() => new Map(all.value.map(unit =>
  [unit.id, unit.presence.find(record => record.phase_id === phase.value)] as const)));
const childrenByParent = computed(() => {
  const result = new Map<string, HistoricalRosterUnit[]>();
  for (const unit of all.value) {
    if (!unit.parent_id) continue;
    const children = result.get(unit.parent_id) ?? [];
    children.push(unit);
    result.set(unit.parent_id, children);
  }
  return result;
});
const phaseRelationshipsByParent = computed(() => {
  const grouped = new Map<string, HistoricalPhaseRelationship[]>();
  for (const relation of selectedPhase.value?.relations ?? []) {
    const rows = grouped.get(relation.parent_id) ?? [];
    rows.push(relation);
    grouped.set(relation.parent_id, rows);
  }
  return grouped;
});
const phaseRelationshipsByChild = computed(() => {
  const grouped = new Map<string, {
    relation: HistoricalPhaseRelationship; phaseId: string; phaseLabel: string; phaseDate: string;
  }[]>();
  for (const entry of profile.value?.definition.phases ?? []) {
    for (const relation of entry.relations ?? []) {
      const rows = grouped.get(relation.child_id) ?? [];
      rows.push({relation, phaseId: entry.id, phaseLabel: entry.label, phaseDate: entry.date.label});
      grouped.set(relation.child_id, rows);
    }
  }
  return grouped;
});
interface UnitArchiveTransition {
  operationId: string;
  phaseLabel: string;
  dateLabel: string;
  cursor?: number;
  transition: HistoricalEventTransition;
  side: 'from' | 'to' | 'both';
}
const transitionSideLabels = {from:'本单位列于来源侧',to:'本单位列于对应侧',both:'本单位在关系两侧均被记载'};
const archiveTransitionsByUnit = computed(() => {
  const records = new Map<string, UnitArchiveTransition[]>();
  const cursors = new Map<string, number>();
  if (props.archiveSessionId && props.initial && props.initial.definition_hash === profile.value?.definition_hash) {
    (props.archive?.source_snapshot?.events ?? []).forEach((event, cursor) => {
      const bound = event.historical_binding;
      if (bound && event.event_key === bound.operation_id) cursors.set(`${bound.phase_id}/${bound.operation_id}`, cursor);
    });
  }
  for (const stage of profile.value?.definition.phases ?? []) {
    for (const operation of stage.operations ?? []) {
      const cursor = cursors.get(`${stage.id}/${operation.id}`);
      for (const transition of operation.transitions ?? []) {
        for (const identity of new Set([...transition.from_unit_ids, ...transition.to_unit_ids])) {
          const from = transition.from_unit_ids.includes(identity);
          const to = transition.to_unit_ids.includes(identity);
          const rows = records.get(identity) ?? [];
          rows.push({operationId:operation.id, phaseLabel:stage.label, dateLabel:operation.date?.label ?? '事件日期未载',
            cursor, transition, side:from && to ? 'both' : from ? 'from' : 'to'});
          records.set(identity, rows);
        }
      }
    }
  }
  for (const rows of records.values()) rows.sort((a, b) =>
    (a.cursor ?? Number.MAX_SAFE_INTEGER) - (b.cursor ?? Number.MAX_SAFE_INTEGER));
  return records;
});
const phaseRelationshipLabels = {
  administrative: '建制隶属', operational_command: '临时指挥', support: '支援',
};
const coverageParents = computed(() => all.value.filter(showCoverage));
const parentCoverageCounts = computed(() => {
  const counts = { complete: 0, partial: 0, unknown: 0, undeclared: 0 };
  for (const parent of coverageParents.value) {
    counts[coverageStatus(parent)] += 1;
  }
  return counts;
});
const visible=computed(()=>all.value.filter(u=>(team.value==='all'||team.value===u.team) &&
  (coverageFilter.value === 'all' || (showCoverage(u) && coverageStatus(u) === coverageFilter.value)) &&
  (reviewFilter.value === 'all' || reviewStates.value?.[u.id] === reviewFilter.value) &&
  `${u.name} ${u.id} ${u.echelon} ${u.parent_id?byId.value.get(u.parent_id)?.name:''}`.includes(query.value.trim())));
const commandCount=computed(()=>all.value.filter(u=>u.role==='command').length);
const archivedMeasurements = computed(() => (profile.value?.definition.phases ?? []).flatMap(section =>
  (section.measurements ?? []).map(record => ({phaseId:section.id, phaseLabel:section.label, phaseDate:section.date.label, record}))));
const measurementCounts = computed(() => {
  const counts = new Map<string, number>();
  for (const {record} of archivedMeasurements.value) {
    for (const id of record.unit_ids) counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  return counts;
});
const measurementUnits = computed(() => all.value.filter(unit => measurementCounts.value.has(unit.id)));
const visibleMeasurements = computed(() => archivedMeasurements.value.filter(entry =>
  (showAllMeasurements.value || entry.phaseId === phase.value)
  && (!measurementUnit.value || entry.record.unit_ids.includes(measurementUnit.value))));
async function browseMeasurementsFor(unitId: string) {
  measurementUnit.value = unitId;
  showAllMeasurements.value = true;
  if (measurementSection.value) measurementSection.value.open = true;
  await nextTick();
  measurementUnitFilter.value?.focus();
}
const measurementDocuments = computed(() => historicalMeasurementDocuments(props.initial, props.archive));
function openMeasurementDocument(id: string) {
  const link = measurementDocuments.value.get(id);
  if (link) emit('open-archive', link.cursor);
}
const statisticLabels: Record<HistoricalMeasurement['statistic'], string> = {
  replacement_basis: '编成补充人数', ordered_detachment: '命令规定的分队规模',
  reported_enemy_group: '当面敌方群体估计', reported_retreat_group: '退却群体记录',
  reported_strength: '来源所报兵力', reported_equipment: '来源所报装备',
  reported_stock: '来源所报库存', reported_casualties: '来源所报伤亡',
  reported_existing_strength: '统计当日现有人数', planned_replacement: '拟补充人数',
  reported_strength_including_plan: '含拟补充的合计', documented_partial_reduction: '有记载的部分减员',
  reported_reduction: '统计区间减员', reported_enemy_casualties: '来源所报敌方伤亡',
  reported_participants: '来源所报累计参与人数',
  reported_group_size: '来源所报分队人数', reported_fatalities: '来源所报死亡', reported_wounded: '来源所报负伤',
};
const measureUnits: Record<HistoricalMeasurement['quantity']['unit'], string> = {
  persons:'人', horses:'匹', guns:'门', weapons:'件', vehicles:'辆', rounds:'发',
  kg:'千克', liters:'升', km:'千米', hours:'小时',
};
const measurementNumber = new Intl.NumberFormat('zh-CN', {maximumFractionDigits: 20});
function measurementQuantity(quantity: HistoricalMeasurement['quantity']) {
  const lower = measurementNumber.format(quantity.lower);
  const unit = measureUnits[quantity.unit];
  if (quantity.relation === 'range' && quantity.upper !== null) {
    return `${lower}–${measurementNumber.format(quantity.upper)} ${unit}`;
  }
  const qualifier = quantity.relation === 'approx' ? '约 ' : quantity.relation === 'gt' ? '超过 ' : '';
  return `${qualifier}${lower} ${unit}`;
}
const presenceLabels:Record<string,string>={reported_present:'该阶段参战有记载',campaign_participant:'累计参战，阶段实到待核',later_participant:'后续参战',outside_scope:'未纳入当前计算范围，史料参考保留',unverified:'该阶段未核'};
const coverageLabels = {
  complete: '完整声明已绑定名单',
  partial: '仅覆盖部分下级',
  unknown: '档案覆盖待核',
  undeclared: '档案未声明覆盖',
};
function coverageStatus(unit: HistoricalRosterUnit): Exclude<CoverageFilter, 'all'> {
  const coverage = unit.children_coverage;
  if (!coverage) return 'undeclared';
  return coverage.status === 'complete' && !coverage.covered_child_ids?.length ? 'unknown' : coverage.status;
}
function showCoverage(unit: HistoricalRosterUnit) {
  return childrenByParent.value.has(unit.id)
    || unit.children_coverage?.status === 'partial' || unit.children_coverage?.status === 'complete';
}
function presence(u:HistoricalRosterUnit) {
  const record = phasePresences.value.get(u.id);
  return record ? presenceLabels[record.status] : '本版未登记该单位在此阶段的参战情况';
}
function depth(u:HistoricalRosterUnit){let n=0,p=u.parent_id;while(p&&n<8){n++;p=byId.value.get(p)?.parent_id??null;}return n;}
</script>

<template>
  <section class="historical-roster" data-testid="historical-roster" aria-label="历史部队编制与来源">
    <header><h3>历史部队编制</h3><span>{{initial?'本局固定档案':'资料参考'}}</span></header>
    <p class="scope">{{initial?'档案已绑定本局；以下为参战参考，不证明当前全部到场。':'本局未绑定此档案；以下仅供核对，不是当前战场单位。'}}</p>
    <p v-if="loading" role="status">正在读取历史编制…</p>
    <p v-else-if="error" role="alert">{{error}} <button @click="load">重新读取</button></p>
    <p v-else-if="!profile" data-testid="historical-roster-missing">本战役尚未整理具名编制档案。来源事件和教学模板不能替代历史部队初态。</p>
    <template v-else>
      <p class="identity">{{profile.profile_id}} · v{{profile.version}}<br><small>定义摘要 {{profile.definition_hash.slice(0,12)}}</small></p>
      <p v-if="reviewStatus==='loading'" class="scope" role="status">正在读取本版名单出处复核…</p>
      <p v-else-if="reviewStatus==='unavailable'" class="scope" role="status" data-testid="parent-review-unavailable">
        直属名单复核意见暂不可读，原档案及其出处仍可查阅。
        <button type="button" @click="reloadReviews++">重试名单出处复核</button>
      </p>
      <div v-if="!selectedAppendix" class="counts" data-testid="historical-roster-counts"><strong>{{all.length}}</strong> 条编制登记 · 指挥机构 {{commandCount}} 条</div>
      <p v-if="!selectedAppendix" class="scope">上级与下级并列登记，不能相加计算总兵力。缺载人数、装备、位置为未知，不是零。</p>
      <label>浏览参战阶段<select v-model="phase" aria-label="浏览参战阶段" @change="emit('phase-selected', phase)"><option v-for="p in profile.definition.phases" :value="p.id" :key="p.id">{{p.archive_only ? '附录 · ' : ''}}{{p.label}} · {{p.date.label}}</option></select></label>
      <small>浏览阶段不会改变当前对局或证明单位在本帧到场。</small>
      <section v-if="selectedAppendix" class="archive-stage" aria-label="本阶段固定史料">
        <h4>{{selectedAppendix.label}}</h4>
        <p>本阶段为只读史料附录。</p>
        <ul v-if="appendixEntries.length">
          <li v-for="{entry, cursor} in appendixEntries" :key="cursor">
            <button type="button" @click="emit('open-archive', cursor)">
              查看第 {{cursor + 1}} 条 · {{entry.date_label}}
              <small v-if="entry.sources[0]">{{entry.sources[0].title}}</small>
            </button>
          </li>
        </ul>
        <p v-else>此处暂无可预览的固定条目。可在固定史料回放中查阅本阶段。</p>
        <details v-if="selectedAppendix.relations?.length" class="appendix-relations"
          data-testid="historical-appendix-relations">
          <summary>本附录所载编制关系 · {{selectedAppendix.relations.length}} 条</summary>
          <p>仅按本附录的文书范围查阅。所载关系不计入直属下级名单，也不补全余部或证明到场。</p>
          <ul aria-label="本附录所载编制关系">
            <li v-for="relation in selectedAppendix.relations" :key="relation.id" :data-relation-id="relation.id">
              <strong>{{phaseRelationshipLabels[relation.kind]}}</strong>
              <p>所载上级 {{byId.get(relation.parent_id)?.name ?? relation.parent_id}}</p>
              <p>所涉单位 {{byId.get(relation.child_id)?.name ?? relation.child_id}}</p>
              <HistoricalRosterParentContext v-bind="rosterParentContext(relation.child_id, relation.parent_id)" />
              <p>{{relation.scope}}</p>
              <HistoricalEvidenceList :evidence="relation.evidence" :sources="profile.definition.sources" />
            </li>
          </ul>
        </details>
      </section>
      <details v-if="!selectedAppendix || selectedAppendix.measurements?.length"
        ref="measurementSection" class="measurement-section" data-testid="historical-measurements">
        <summary>史料数值 · {{archivedMeasurements.length}} 条</summary>
        <p v-if="!archivedMeasurements.length" class="scope">此版本尚无按阶段登记的史料数值。</p>
        <template v-else>
          <p class="scope">按所列日期和统计对象解读。关联单位可能是报告方或对方，计划数与含计划的合计可能重叠。</p>
          <label class="measurement-toggle"><input v-model="showAllMeasurements" type="checkbox" />浏览全档</label>
          <label v-if="measurementUnits.length">关联单位
            <select ref="measurementUnitFilter" v-model="measurementUnit" aria-label="数值关联单位">
              <option value="">全部关联单位</option>
              <option v-for="unit in measurementUnits" :key="unit.id" :value="unit.id">{{unit.name}}</option>
            </select>
          </label>
          <p class="scope" role="status">{{showAllMeasurements ? '全档' : '本阶段'}} · {{visibleMeasurements.length}} 条</p>
          <p v-if="!visibleMeasurements.length" class="scope">所选范围内暂无关联数值。</p>
          <ul v-else aria-label="史料数值列表" class="measurement-list">
            <li v-for="{record,phaseLabel,phaseDate} in visibleMeasurements" :key="record.id" :data-measurement-id="record.id">
              <details>
                <summary>
                  <span class="measurement-heading">
                    <strong>{{statisticLabels[record.statistic]}}</strong>
                    <span class="measurement-quantity">{{measurementQuantity(record.quantity)}}</span>
                    <small v-if="record.unit_ids.length > 1">关联多个单位</small>
                  </span>
                  <span class="measurement-date">{{record.date.label}} · {{historicalDatePrecision(record.date.precision)}}</span>
                </summary>
                <dl>
                  <dt v-if="showAllMeasurements">归档阶段</dt><dd v-if="showAllMeasurements">{{phaseLabel}} · {{phaseDate}}</dd>
                  <dt>统计对象</dt><dd>{{record.population}}</dd>
                  <dt>关联单位</dt><dd>{{record.unit_ids.map(id => byId.get(id)?.name ?? id).join('、') || '未绑定档案单位'}}</dd>
                  <dt>核验范围</dt><dd>{{record.limitations}}</dd>
                </dl>
                <HistoricalEvidenceList :evidence="record.evidence" :sources="profile.definition.sources" />
                <button v-if="measurementDocuments.has(record.id)" type="button" @click="openMeasurementDocument(record.id)">
                  查看关联文书
                </button>
              </details>
            </li>
          </ul>
        </template>
      </details>
      <template v-if="!selectedAppendix">
      <div class="filters">
        <label>查找部队<input v-model="query" type="search" placeholder="番号、层级或上级" aria-label="查找历史部队"></label>
        <label>阵营<select v-model="team" aria-label="历史部队阵营"><option value="all">双方</option><option value="red">红方</option><option value="blue">蓝方</option></select></label>
        <label v-if="coverageParents.length" class="coverage-filter">
          下级覆盖声明
          <select v-model="coverageFilter" aria-label="下级覆盖声明">
            <option value="all">全部编制条目</option>
            <option v-for="(label, status) in coverageLabels" :value="status" :key="status">
              {{label}}（{{parentCoverageCounts[status]}}）
            </option>
          </select>
          <small>统计有直属名单或明确声明部分、完整覆盖的上级条目。</small>
        </label>
        <label v-if="reviewStates&&Object.keys(reviewStates).length" class="coverage-filter">
          名单出处复核
          <select v-model="reviewFilter" aria-label="名单出处复核筛选">
            <option value="all">不限出处复核状态</option>
            <option v-for="(label, state) in reviewLabels" :key="state" :value="state">{{label}}（{{reviewCounts[state]}}）</option>
          </select>
          <small>按本版上级条目统计。复核意见随本版对应的编辑资料更新。名单完整度见各条覆盖声明。</small>
        </label>
      </div>
      <p class="scope" role="status">显示 {{visible.length}} / {{all.length}} 条</p>
      <ol class="unit-list" aria-label="历史编制列表">
        <li v-for="u in visible" :key="u.id" :data-historical-unit="u.id" :class="u.team">
          <div :style="{paddingInlineStart:Math.min(depth(u),4)*8+'px'}"><strong>{{u.name}}</strong><span class="echelon">{{u.echelon}} · {{u.role==='command'?'指挥机构':'部队'}}</span></div>
          <small>名册登记上级 {{u.parent_id?byId.get(u.parent_id)?.name??'待核':'未载或独立列示'}}<br>{{presence(u)}}</small>
          <p class="facts">档案人数 {{u.facts.personnel.value??'未知'}} · 装备 {{u.facts.equipment.value===null?'未知':'有分类记录'}} · 位置 <span data-testid="unit-position-evidence">{{positionLabel(u)}}</span></p>
          <p v-if="showCoverage(u)" class="facts">
            <strong>{{coverageLabels[coverageStatus(u)]}}</strong>
            <template v-if="childrenByParent.has(u.id)"> · 本版登记直属下级 {{childrenByParent.get(u.id)?.length}} 条</template>
            <template v-else> · 本版未列直属名单，实际下级数量待核</template>
          </p>
          <details>
            <summary>来源与统计范围</summary>
            <small>{{u.id}}</small>
            <p>{{u.facts.personnel.scope}}</p>
            <section aria-label="位置记录出处">
              <h4>位置记录</h4>
              <p>{{u.facts.position.scope}}</p>
              <p v-if="u.facts.position.value">档案所指阶段 {{positionStage(u)}}</p>
              <HistoricalEvidenceList v-if="u.facts.position.evidence.length" :evidence="u.facts.position.evidence" :sources="profile.definition.sources" />
            </section>
            <button v-if="measurementCounts.has(u.id)" type="button" @click="browseMeasurementsFor(u.id)">
              查阅关联数值（{{measurementCounts.get(u.id)}} 条）
            </button>
            <section aria-label="名册条目出处">
              <h4>名册条目出处</h4>
              <HistoricalEvidenceList :evidence="u.evidence" :sources="profile.definition.sources" />
            </section>
            <section v-if="phasePresences.get(u.id)?.evidence.length" aria-label="所选阶段出处">
              <h4>所选阶段出处</h4>
              <HistoricalEvidenceList :evidence="phasePresences.get(u.id)?.evidence ?? []" :sources="profile.definition.sources" />
            </section>
            <section v-if="phaseRelationshipsByChild.has(u.id)" aria-label="本单位各阶段所载关系"
              data-testid="historical-unit-phase-parents">
              <h4>本单位各阶段所载关系</h4>
              <p>逐条对照同版名册。编号相同不表示关系性质或适用时间相同。</p>
              <ul>
                <li v-for="entry in phaseRelationshipsByChild.get(u.id)" :key="entry.phaseId + '/' + entry.relation.id">
                  <strong>{{byId.get(entry.relation.parent_id)?.name ?? entry.relation.parent_id}}</strong>
                  · {{phaseRelationshipLabels[entry.relation.kind]}}
                  <p>{{entry.phaseLabel}} · {{entry.phaseDate}}</p>
                  <HistoricalRosterParentContext v-bind="rosterParentContext(u.id, entry.relation.parent_id)" />
                  <p>{{entry.relation.scope}}</p>
                  <HistoricalEvidenceList :evidence="entry.relation.evidence" :sources="profile.definition.sources" />
                </li>
              </ul>
            </section>
            <section v-if="archiveTransitionsByUnit.has(u.id)" aria-label="本单位各阶段的编制与任务沿革"
              class="unit-transitions" data-testid="historical-unit-transitions">
              <h4>本单位各阶段的编制与任务沿革</h4>
              <p>仅显示档案中直接涉及本单位的关系，不推定到场或人员、装备、库存已经移交。</p>
              <ul>
                <li v-for="entry in archiveTransitionsByUnit.get(u.id)"
                  :key="entry.operationId + '/' + entry.transition.id">
                  <strong>{{historicalTransitionLabels[entry.transition.kind] ?? entry.transition.kind}}</strong>
                  <small> · {{transitionSideLabels[entry.side]}}</small>
                  <p>{{entry.phaseLabel}} · {{entry.dateLabel}}</p>
                  <p>{{entry.transition.from_unit_ids.map(id => byId.get(id)?.name ?? id).join('、')}}
                    → {{entry.transition.to_unit_ids.map(id => byId.get(id)?.name ?? id).join('、')}}</p>
                  <p>{{entry.transition.scope}}</p>
                  <HistoricalEvidenceList :evidence="entry.transition.evidence" :sources="profile.definition.sources" />
                  <button v-if="entry.cursor !== undefined" type="button" @click="emit('open-archive', entry.cursor)">
                    预览第 {{entry.cursor + 1}} 条史料
                  </button>
                </li>
              </ul>
            </section>
            <section v-if="phaseRelationshipsByParent.has(u.id)" aria-label="所选阶段所载关系">
              <h4>所选阶段所载关系</h4>
              <p>{{selectedPhase?.date.label}} · 按下列出处所载范围查阅</p>
              <p>阶段关系本身不计入直属下级名单，也不补全余部。</p>
              <ul>
                <li v-for="relation in phaseRelationshipsByParent.get(u.id)" :key="relation.id">
                  <strong>{{byId.get(relation.child_id)?.name ?? relation.child_id}}</strong>
                  · {{phaseRelationshipLabels[relation.kind]}}
                  <HistoricalRosterParentContext v-bind="rosterParentContext(relation.child_id, u.id)" />
                  <p>{{relation.scope}}</p>
                  <HistoricalEvidenceList :evidence="relation.evidence" :sources="profile.definition.sources" />
                </li>
              </ul>
            </section>
            <section v-if="showCoverage(u) || u.children_coverage" data-testid="historical-children-coverage">
              <h4>直属下级覆盖</h4>
              <p v-if="u.children_coverage">{{u.children_coverage.scope}}</p>
              <p v-if="u.children_coverage?.status === 'complete' && coverageStatus(u) === 'unknown'">
                旧档有完整声明，直属名单范围仍待核。
              </p>
              <p v-if="coverageStatus(u) !== 'complete'">未列下级及余部仍未知。</p>
              <ul v-if="childrenByParent.has(u.id)" aria-label="本版已登记的直属下级">
                <li v-for="child in childrenByParent.get(u.id)" :key="child.id"><span>{{child.name}}</span> · {{child.echelon}}</li>
              </ul>
              <p v-else>本版未登记直属下级名单。</p>
              <HistoricalEvidenceList v-if="u.children_coverage" :evidence="u.children_coverage.evidence" :sources="profile.definition.sources" />
              <section v-if="parentReviews[u.id]" aria-label="名单出处复核" data-testid="parent-source-review">
                <h5>名单出处复核</h5>
                <p v-if="parentReviews[u.id].source_uncertain" data-testid="parent-source-uncertain">
                  所引出处对番号或隶属关系的支持仍待核。
                </p>
                <p>{{parentReviews[u.id].finding}}</p>
                <p>
                  <HistoricalSourceLink :title="parentReviews[u.id].title" :url="parentReviews[u.id].url" />
                  · {{parentReviews[u.id].locator}}
                </p>
                <ul v-if="parentReviews[u.id].supplementary_evidence?.length" aria-label="编制复核补充出处">
                  <li v-for="source in parentReviews[u.id].supplementary_evidence" :key="source.source_id">
                    <HistoricalSourceLink :title="source.title" :url="source.url" />
                    <span v-if="source.external"> · 档案外对读</span>
                    · {{source.locator}}<br>{{source.scope}}
                    <div v-if="source.archive_document_id && frozenDocumentCursors.has(source.archive_document_id)">
                      <button type="button" @click="openParentReviewDocument(source.archive_document_id)">
                        查看固定文书
                      </button>
                    </div>
                  </li>
                </ul>
              </section>
            </section>
          </details>
        </li>
      </ol>
      <p v-if="!visible.length" role="status">没有符合筛选条件的部队。</p>
      </template>
      <details class="coverage"><summary>档案覆盖与证据限制</summary><ul><li v-for="note in profile.definition.coverage.notes" :key="note">{{note}}</li></ul><p>{{operationBound?'本局已用独立估计参数绑定过程计算；档案事实仍保持来源精度，不能把模型数值当作历史实到。':'过程计算模型尚未绑定；编制非空不代表AFSIM交战已验收。'}}</p><p v-for="(s,id) in profile.definition.sources" :key="id"><HistoricalSourceLink :title="s.title" :url="s.url" /> · {{s.publisher}}<br>{{s.original_archive_examined?'馆藏原件已核':'馆藏原件待核'}}<template v-if="s.facsimile_review"> · {{s.facsimile_review}}</template><br>{{s.limitations}}</p></details>
    </template>
  </section>
</template>

<style scoped>
.historical-roster{padding:18px;color:#ccdade;font-size:13px;line-height:1.6;min-width:0}
.coverage-filter{grid-column:1 / -1}
.measurement-section{border:1px solid #35505d;border-radius:6px;padding:8px 10px;background:#0d222d}
.measurement-toggle{display:flex;gap:6px;align-items:center;width:max-content;max-width:100%}
.measurement-toggle input{width:auto;margin:0;accent-color:#8dd9d0}
.measurement-list{list-style:none;padding:0;margin:8px 0 0;max-height:360px;overflow-y:auto;overflow-wrap:anywhere}
.measurement-list>li{border-block-start:1px solid #2b414d;padding:6px 6px 6px 2px}
.measurement-list details{margin:0}.measurement-heading{display:inline-flex;gap:0 8px;flex-wrap:wrap;vertical-align:top}
.measurement-quantity{color:#e1cd9d;font-variant-numeric:tabular-nums}
.measurement-date{display:block;padding-inline-start:16px;color:#98adb7;font-size:12px}
.measurement-list dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:3px 8px;margin:6px 0}
.measurement-list dt{color:#98adb7}.measurement-list dd{margin:0}
.archive-stage{margin-top:10px;padding:8px 10px;border:1px solid #35505d;border-radius:6px;background:#0d222d}
.archive-stage h4{margin:0;color:#edf3f4}
.archive-stage p{margin:4px 0;color:#b7bdba}
.archive-stage ul{list-style:none;margin:7px 0 0;padding:0}
.archive-stage li+li{margin-top:5px}
.archive-stage button{min-height:40px;width:100%;text-align:start;overflow-wrap:anywhere}
.archive-stage button small{display:block}
.archive-stage button:focus-visible{outline:2px solid #8dd9d0;outline-offset:2px}
.appendix-relations{margin-top:10px;border-top:1px solid #35505d;padding-top:8px;overflow-wrap:anywhere}
.appendix-relations>ul>li{border-inline-start:2px solid #779ca8;padding-inline-start:8px}
.unit-transitions{margin:10px 0;padding-inline-start:8px;border-inline-start:2px solid #87b9b8;overflow-wrap:anywhere}
.unit-transitions h4{margin-block:3px}
.unit-transitions button{max-width:100%;white-space:normal;text-align:start}
header{display:flex;align-items:center;justify-content:space-between;gap:12px}h3{margin:0;color:#edf3f4;font-size:16px}header span,.identity,small{color:#98adb7}.scope{color:#b7bdba}.counts{border-block:1px solid #304752;padding:10px 0}.counts strong{font-size:24px;color:#e1cd9d;margin-right:4px}.identity{overflow-wrap:anywhere}.filters{display:grid;grid-template-columns:minmax(0,1fr) 90px;gap:10px;margin-top:14px}label{display:block}input,select{display:block;box-sizing:border-box;width:100%;margin:5px 0 3px;padding:8px;border:1px solid #35505d;background:#102632;color:#e0e9eb;border-radius:4px}input:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid #8dd9d0;outline-offset:2px}.unit-list{list-style:none;padding:0}.unit-list>li{border-left:2px solid #5b83a6;border-bottom:1px solid #2b414d;padding:12px 9px;overflow-wrap:anywhere}.unit-list>li.red{border-left-color:#ae6a67}.echelon{display:block;color:#98adb7;font-size:11px}.facts{font-size:12px;margin:7px 0}summary{cursor:pointer;color:#c5d8da}details{margin-top:7px}details p{margin:5px 0}.coverage{border-top:1px solid #304752;padding-top:12px}a{color:#8cd9d0}ul{padding-left:18px}button{cursor:pointer}
</style>
