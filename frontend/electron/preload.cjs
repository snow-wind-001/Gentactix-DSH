const { contextBridge, ipcRenderer } = require('electron');
const port = String(process.env.GENTACTIX_PORT || '8700');
const WINDOW_ACTIONS = new Set([
  'new-scenario', 'open-llm-settings', 'quit', 'about', 'project-home', 'upstream',
  'zoom-reset', 'zoom-in', 'zoom-out', 'toggle-fullscreen',
  'window-minimize', 'window-toggle-maximize', 'window-close',
]);
function validResumeId(id) {
  return typeof id === 'string' && /^[a-f0-9]{12}$/.test(id);
}
function validResumeSelection(selection) {
  if (validResumeId(selection)) return true;
  if (!selection || typeof selection !== 'object' || Object.keys(selection).length !== 2 ||
      !Object.hasOwn(selection,'id') || !Object.hasOwn(selection,'archiveIdentity') || !validResumeId(selection.id)) return false;
  const identity = selection.archiveIdentity;
  return !!identity && typeof identity === 'object' && Object.keys(identity).length === 2 &&
    Object.hasOwn(identity,'instance') && Object.hasOwn(identity,'dataset_hash') &&
    typeof identity.instance === 'string' && /^[a-f0-9]{32}$/.test(identity.instance) &&
    typeof identity.dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(identity.dataset_hash);
}
function validLaunchId(id) { return typeof id === 'string' && /^[a-f0-9]{32}$/.test(id); }
const validDocumentaryAnnotationKey = key => typeof key === 'string' && /^[a-f0-9]{64}$/.test(key);
function validPendingLaunch(ticket) {
  return !!ticket && typeof ticket === 'object' && Object.keys(ticket).length === 3 &&
    Object.hasOwn(ticket, 'launch_id') && validLaunchId(ticket.launch_id) &&
    Object.hasOwn(ticket, 'battle') && typeof ticket.battle === 'string' && !!ticket.battle.trim() && ticket.battle.length <= 400 &&
    Object.hasOwn(ticket, 'source_version') && (ticket.source_version === null ||
      typeof ticket.source_version === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$/.test(ticket.source_version));
}
function validPendingDocumentaryLaunch(ticket) {
  if (!ticket || typeof ticket !== 'object' || Object.keys(ticket).length !== 4 ||
      !['launch_id','battle','source_version','documentary'].every(key=>Object.hasOwn(ticket,key)) ||
      !validPendingLaunch({launch_id:ticket.launch_id,battle:ticket.battle,source_version:ticket.source_version})) return false;
  const options = ticket.documentary;
  const flags = ['use_rag', 'use_adjudicator', 'use_agent_tools', 'use_live_intel', 'persist_roles'];
  return !!options && typeof options === 'object' && Object.keys(options).length === 8 &&
    Object.hasOwn(options,'scenario') && typeof options.scenario === 'string' && !!options.scenario.trim() && options.scenario.length <= 16000 &&
    Object.hasOwn(options,'time_step') && typeof options.time_step === 'string' && !!options.time_step.trim() && options.time_step.length <= 32 &&
    Object.hasOwn(options,'agent_mode') && ['json', 'native'].includes(options.agent_mode) &&
    flags.every(name=>Object.hasOwn(options,name) && typeof options[name] === 'boolean');
}
function validPendingFixedImport(ticket) {
  if (!ticket || typeof ticket !== 'object') return false;
  const hasReader = Object.hasOwn(ticket,'reader');
  const hasRevision = Object.hasOwn(ticket,'revision');
  const revision = ticket.revision;
  const ordered = !hasRevision || (!!revision && typeof revision === 'object' && Object.keys(revision).length === 2 &&
    Object.hasOwn(revision,'sequence') && Number.isSafeInteger(revision.sequence) && revision.sequence > 0 &&
    revision.sequence < Number.MAX_SAFE_INTEGER && Object.hasOwn(revision,'tie') &&
    typeof revision.tie === 'string' && /^[a-f0-9]{16}$/.test(revision.tie));
  return Object.keys(ticket).length === 3 + Number(hasReader) + Number(hasRevision) && ordered &&
    (!hasReader || ticket.reader === 'dsh') &&
    Object.hasOwn(ticket, 'session_id') && validResumeId(ticket.session_id) &&
    Object.hasOwn(ticket, 'request_id') && validLaunchId(ticket.request_id) &&
    Object.hasOwn(ticket, 'dataset_hash') && typeof ticket.dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(ticket.dataset_hash);
}
function validPendingFixedDelete(ticket) {
  return !!ticket && typeof ticket === 'object' && Object.keys(ticket).length === 4 &&
    Object.hasOwn(ticket, 'session_id') && validResumeId(ticket.session_id) &&
    Object.hasOwn(ticket, 'instance') && validLaunchId(ticket.instance) &&
    Object.hasOwn(ticket, 'dataset_hash') && typeof ticket.dataset_hash === 'string' && /^[a-f0-9]{64}$/.test(ticket.dataset_hash) &&
    Object.hasOwn(ticket, 'label') && typeof ticket.label === 'string' && ticket.label.length <= 400;
}
if (!/^\d{1,5}$/.test(port) || +port < 1 || +port > 65535) throw new Error('Invalid backend port');
contextBridge.exposeInMainWorld('gentactix', {
  backendUrl: `http://127.0.0.1:${Number(port)}`,
  desktopChrome: process.platform === 'win32' || process.platform === 'linux',
  windowAction(action) {
    if (typeof action !== 'string' || !WINDOW_ACTIONS.has(action)) throw new TypeError('Invalid window action');
    return ipcRenderer.invoke('gentactix:window-action', action);
  },
  backendStatus: () => ipcRenderer.invoke('gentactix:backend-status'),
  restartBackend: () => ipcRenderer.invoke('gentactix:backend-restart'),
  readResumeId: () => ipcRenderer.invoke('gentactix:resume-read'),
  writeResumeId(selection) {
    if (selection !== null && !validResumeSelection(selection)) throw new TypeError('Invalid resume selection');
    return ipcRenderer.invoke('gentactix:resume-write', selection);
  },
  clearResumeIfSelected(selection) {
    if (!validResumeSelection(selection)) throw new TypeError('Invalid resume selection');
    return ipcRenderer.invoke('gentactix:resume-clear', selection);
  },
  readPendingFixedLaunch: () => ipcRenderer.invoke('gentactix:fixed-launch-read'),
  writePendingFixedLaunch(ticket) {
    if (!validPendingLaunch(ticket)) throw new TypeError('Invalid fixed launch ticket');
    return ipcRenderer.invoke('gentactix:fixed-launch-write', ticket);
  },
  clearPendingFixedLaunch(launchId) {
    if (!validLaunchId(launchId)) throw new TypeError('Invalid fixed launch ID');
    return ipcRenderer.invoke('gentactix:fixed-launch-clear', launchId);
  },
  readPendingDocumentaryLaunch: () => ipcRenderer.invoke('gentactix:documentary-launch-read'),
  writePendingDocumentaryLaunch(ticket) {
    if (!validPendingDocumentaryLaunch(ticket)) throw new TypeError('Invalid documentary launch ticket');
    return ipcRenderer.invoke('gentactix:documentary-launch-write', ticket);
  },
  clearPendingDocumentaryLaunch(launchId) {
    if (!validLaunchId(launchId)) throw new TypeError('Invalid documentary launch ID');
    return ipcRenderer.invoke('gentactix:documentary-launch-clear', launchId);
  },
  readPendingDocumentaryAnnotation(key) {
    if (!validDocumentaryAnnotationKey(key)) throw new TypeError('Invalid documentary annotation key');
    return ipcRenderer.invoke('gentactix:documentary-annotation-read', key);
  },
  writePendingDocumentaryAnnotation(key, id) {
    if (!validDocumentaryAnnotationKey(key) || !validLaunchId(id)) throw new TypeError('Invalid documentary annotation ticket');
    return ipcRenderer.invoke('gentactix:documentary-annotation-write', key, id);
  },
  clearPendingDocumentaryAnnotation(key, id) {
    if (!validDocumentaryAnnotationKey(key) || !validLaunchId(id)) throw new TypeError('Invalid documentary annotation ticket');
    return ipcRenderer.invoke('gentactix:documentary-annotation-clear', key, id);
  },
  readPendingFixedImport: () => ipcRenderer.invoke('gentactix:fixed-import-read'),
  writePendingFixedImport(ticket) {
    if (!validPendingFixedImport(ticket)) throw new TypeError('Invalid fixed import ticket');
    return ipcRenderer.invoke('gentactix:fixed-import-write', ticket);
  },
  clearPendingFixedImport(sessionId, requestId) {
    if (!validResumeId(sessionId) || !validLaunchId(requestId)) throw new TypeError('Invalid fixed import identity');
    return ipcRenderer.invoke('gentactix:fixed-import-clear', sessionId, requestId);
  },
  readPendingFixedDeletes: () => ipcRenderer.invoke('gentactix:fixed-delete-read'),
  writePendingFixedDelete(ticket) {
    if (!validPendingFixedDelete(ticket)) throw new TypeError('Invalid fixed deletion ticket');
    return ipcRenderer.invoke('gentactix:fixed-delete-write', ticket);
  },
  clearPendingFixedDelete(ticket) {
    if (!validPendingFixedDelete(ticket)) throw new TypeError('Invalid fixed deletion ticket');
    return ipcRenderer.invoke('gentactix:fixed-delete-clear', ticket);
  },
  onBackendState(callback) {
    if (typeof callback !== 'function') throw new TypeError('A state callback is required');
    const handler = (_event, state) => {
      if (['ready', 'restarting', 'offline'].includes(state?.phase)) callback(state);
    };
    ipcRenderer.on('gentactix:backend-state', handler);
    return () => ipcRenderer.removeListener('gentactix:backend-state', handler);
  },
  onMenuAction(callback) {
    if (typeof callback !== 'function') throw new TypeError('A menu callback is required');
    const handler = (_event, action) => { if (['open-llm-settings', 'new-scenario'].includes(action)) callback(action); };
    ipcRenderer.on('gentactix:menu', handler);
    return () => ipcRenderer.removeListener('gentactix:menu', handler);
  },
});
