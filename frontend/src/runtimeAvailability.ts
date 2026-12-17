import type { Health } from './types';

export type ExecutorChoice = 'source' | 'narrative' | 'afsim';

export function modelConfigurationProblem(health: Health | null): string {
  const config = health?.model_config;
  return config?.error || (config?.ready === false ? '模型配置不可用，请打开模型配置修正。' : '');
}

export function executorUnavailable(choice: ExecutorChoice, health: Health | null, checking = false): string {
  if (choice === 'source') return '';
  if (checking) return '正在重新检查运行状态。';
  if (!health || health.status !== 'ok') return '运行状态未知，暂不能启动需要引擎的模式。';
  if (choice === 'afsim') {
    const afsim = health.afsim;
    if (!afsim || afsim.probe_error) return '暂时无法确认 AFSIM 组件状态。';
    if (afsim.mode === 'unsupported') return '当前系统不支持此 AFSIM 运行包。';
    if (afsim.available !== true) return '本机缺少 AFSIM 运行组件，不能选择 AFSIM。';
    if (health.runtime?.enabled === false) return 'DSH 原生运行时已关闭，不能选择 AFSIM。';
    if (health.runtime?.enabled !== true) return '未报告 DSH 原生运行时状态，不能确认 AFSIM 可用。';
    if (afsim.verified !== true) return '已发现 AFSIM 组件，但本机执行尚未验证，不能选择 AFSIM。';
  }
  return modelConfigurationProblem(health);
}
