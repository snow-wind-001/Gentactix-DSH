<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { productIconUrl } from '../productAssets';
import appPackage from '../../package.json';

type MenuItem = { label?: string; action?: string; shortcut?: string; separator?: true };
type Menu = { id: string; label: string; items: MenuItem[] };
type WindowControlsOverlayLike = {
  visible?: boolean;
  addEventListener?: (type: string, listener: () => void) => void;
  removeEventListener?: (type: string, listener: () => void) => void;
};

const appVersion = appPackage.version;
const menus: Menu[] = [
  { id: 'scenario', label: '想定', items: [
    { label: '选择 / 创建战役', action: 'new-scenario', shortcut: 'Ctrl+N' },
    { separator: true },
    { label: '退出', action: 'quit' },
  ] },
  { id: 'config', label: '配置', items: [
    { label: 'DSH · LLM配置', action: 'open-llm-settings', shortcut: 'Ctrl+,' },
  ] },
  { id: 'view', label: '视图', items: [
    { label: '实际大小', action: 'zoom-reset', shortcut: 'Ctrl+0' },
    { label: '放大', action: 'zoom-in', shortcut: 'Ctrl++' },
    { label: '缩小', action: 'zoom-out', shortcut: 'Ctrl+-' },
    { label: '全屏', action: 'toggle-fullscreen', shortcut: 'F11' },
  ] },
  { id: 'help', label: '帮助', items: [
    { label: '项目主页', action: 'project-home' },
    { label: '上游项目与致谢', action: 'upstream' },
    { label: '关于', action: 'about' },
  ] },
];

const root = ref<HTMLElement | null>(null);
const openMenu = ref<string | null>(null);
const overlay = (navigator as Navigator & { windowControlsOverlay?: WindowControlsOverlayLike }).windowControlsOverlay;
const wcoVisible = ref(!!overlay?.visible);
// If Electron's Window Controls Overlay is unavailable (for example a
// frameless X11 session without a compositor/WM), keep usable window buttons
// rendered inside our own title bar instead of leaving a window with no controls.
const customControls = computed(() => !wcoVisible.value);

function syncOverlay() {
  wcoVisible.value = !!overlay?.visible;
}
function toggleMenu(id: string) {
  openMenu.value = openMenu.value === id ? null : id;
}
function runAction(action: string) {
  openMenu.value = null;
  void window.gentactix?.windowAction?.(action);
}
function closeOnOutside(event: PointerEvent) {
  if (!openMenu.value) return;
  if (root.value && event.target instanceof Node && root.value.contains(event.target)) return;
  openMenu.value = null;
}
function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && openMenu.value) {
    openMenu.value = null;
  }
}
onMounted(() => {
  syncOverlay();
  overlay?.addEventListener?.('geometrychange', syncOverlay);
  document.addEventListener('pointerdown', closeOnOutside, true);
  document.addEventListener('keydown', onKeydown);
});
onBeforeUnmount(() => {
  overlay?.removeEventListener?.('geometrychange', syncOverlay);
  document.removeEventListener('pointerdown', closeOnOutside, true);
  document.removeEventListener('keydown', onKeydown);
});
</script>

<template>
  <div ref="root" class="desktop-titlebar" :class="{ 'wco-active': wcoVisible, 'wco-fallback': customControls }"
    data-testid="desktop-titlebar">
    <div class="titlebar-main">
      <div class="titlebar-brand">
        <img class="titlebar-logo" :src="productIconUrl" alt="">
        <span class="titlebar-name"><strong>GenTactix</strong> <em>DSH</em></span>
        <span class="titlebar-version">v{{ appVersion }}</span>
      </div>
      <span class="titlebar-title">历史战役推演工作台</span>
      <nav class="titlebar-menus" aria-label="桌面标题栏菜单">
        <div v-for="menu in menus" :key="menu.id" class="titlebar-menu">
          <button type="button" class="titlebar-menu-button" :class="{ open: openMenu === menu.id }"
            :aria-expanded="openMenu === menu.id" aria-haspopup="menu" @click.stop="toggleMenu(menu.id)"
            @mouseenter="openMenu && (openMenu = menu.id)">{{ menu.label }}</button>
          <div v-if="openMenu === menu.id" class="titlebar-dropdown" role="menu" :aria-label="menu.label">
            <template v-for="(item, index) in menu.items" :key="index">
              <div v-if="item.separator" class="titlebar-separator" role="separator"></div>
              <button v-else type="button" role="menuitem" class="titlebar-menu-item" @click="runAction(item.action || '')">
                <span>{{ item.label }}</span>
                <kbd v-if="item.shortcut">{{ item.shortcut }}</kbd>
              </button>
            </template>
          </div>
        </div>
      </nav>
    </div>
    <div v-if="customControls" class="titlebar-window-controls" data-testid="titlebar-window-controls">
      <button type="button" class="titlebar-window-button" aria-label="最小化" title="最小化"
        @click="runAction('window-minimize')">
        <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M0 5h10"/></svg>
      </button>
      <button type="button" class="titlebar-window-button" aria-label="最大化或还原" title="最大化或还原"
        @click="runAction('window-toggle-maximize')">
        <svg viewBox="0 0 10 10" aria-hidden="true"><rect x="0.5" y="0.5" width="9" height="9" fill="none"/></svg>
      </button>
      <button type="button" class="titlebar-window-button close" aria-label="关闭窗口" title="关闭窗口"
        @click="runAction('window-close')">
        <svg viewBox="0 0 10 10" aria-hidden="true"><path d="M0 0l10 10M10 0L0 10"/></svg>
      </button>
    </div>
  </div>
</template>

<style scoped>
.desktop-titlebar {
  flex: 0 0 36px;
  height: 36px;
  display: flex;
  align-items: stretch;
  background: #082034;
  color: #dbe7ee;
  border-bottom: 1px solid #1d4358;
  position: relative;
  z-index: 900;
  -webkit-app-region: drag;
  user-select: none;
  font-size: 12px;
  line-height: 1;
}
.desktop-titlebar.wco-active {
  padding-left: env(titlebar-area-x, 0px);
  padding-right: calc(100vw - env(titlebar-area-x, 0px) - env(titlebar-area-width, 100vw));
}
.titlebar-main {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 8px 0 12px;
}
.titlebar-brand {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 0 0 auto;
}
.titlebar-logo {
  width: 18px;
  height: 18px;
  border-radius: 4px;
  display: block;
}
.titlebar-name {
  color: #e6f0f5;
  font-size: 13px;
  letter-spacing: .2px;
  white-space: nowrap;
}
.titlebar-name strong { font-weight: 650; }
.titlebar-name em { color: #7acbdf; font-style: normal; font-size: 10px; letter-spacing: 1px; margin-left: 3px; }
.titlebar-version {
  color: #86a4b5;
  font-size: 10px;
  white-space: nowrap;
}
.titlebar-title {
  color: #9db8c8;
  font-size: 11px;
  border-left: 1px solid #31566b;
  padding-left: 10px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}
.titlebar-menus {
  display: flex;
  align-items: center;
  height: 100%;
  gap: 1px;
  margin-left: 4px;
  -webkit-app-region: no-drag;
}
.titlebar-menu { position: relative; height: 100%; display: flex; align-items: center; }
.titlebar-menu-button {
  height: 28px;
  padding: 0 9px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: #c8d7e0;
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;
  -webkit-app-region: no-drag;
}
.titlebar-menu-button:hover, .titlebar-menu-button.open { background: #143b50; color: #eef7fb; }
.titlebar-menu-button:focus-visible { outline: 2px solid #7de7f1; outline-offset: -2px; }
.titlebar-dropdown {
  position: absolute;
  top: 32px;
  left: 0;
  min-width: 190px;
  padding: 5px;
  background: #0b2335;
  border: 1px solid #2f5d74;
  border-radius: 0 0 6px 6px;
  box-shadow: 0 10px 28px #000000a6;
  z-index: 1000;
  -webkit-app-region: no-drag;
}
.titlebar-menu-item {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 22px;
  padding: 7px 9px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: #dce9f1;
  font-size: 12px;
  text-align: left;
  cursor: pointer;
  white-space: nowrap;
  -webkit-app-region: no-drag;
}
.titlebar-menu-item:hover { background: #16425a; color: #fff; }
.titlebar-menu-item:focus-visible { outline: 2px solid #7de7f1; outline-offset: -2px; }
.titlebar-menu-item kbd {
  color: #8da9ba;
  font: 10px/1.2 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  background: transparent;
  border: 0;
  padding: 0;
}
.titlebar-separator { height: 1px; margin: 4px 2px; background: #25495e; }
.titlebar-window-controls {
  flex: 0 0 auto;
  display: flex;
  align-items: stretch;
  -webkit-app-region: no-drag;
}
.titlebar-window-button {
  width: 46px;
  height: 100%;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  color: #d6e3eb;
  cursor: pointer;
  -webkit-app-region: no-drag;
}
.titlebar-window-button svg { width: 10px; height: 10px; fill: none; stroke: currentColor; stroke-width: 1; shape-rendering: crispEdges; }
.titlebar-window-button:hover { background: #173c51; color: #fff; }
.titlebar-window-button.close:hover { background: #c42b1c; color: #fff; }
.titlebar-window-button:focus-visible { outline: 2px solid #7de7f1; outline-offset: -2px; }
@media (max-width: 1050px) {
  .titlebar-title { display: none; }
}
</style>
