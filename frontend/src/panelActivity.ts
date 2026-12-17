import { onBeforeUnmount, ref, watch } from 'vue';

// A completion must still own the panel, including after an A → B → A switch.
// Only the operation which acquired the parent busy state may release it.
export function usePanelActivity(scope: (() => unknown)[], notify: (label: string) => void) {
  const pending = ref(false);
  const label = ref('');
  let generation = 0;
  let mounted = true;

  function invalidate() {
    generation++;
    const announced = label.value !== '';
    pending.value = false;
    label.value = '';
    if (announced) notify('');
  }
  watch(scope, invalidate);
  onBeforeUnmount(() => { mounted = false; invalidate(); });

  function start(message = '') {
    if (!mounted || pending.value) return;
    const token = ++generation;
    const identity = scope.map(read => read());
    const current = () => mounted && token === generation &&
      scope.every((read, index) => Object.is(read(), identity[index]));
    pending.value = true;
    label.value = message;
    if (message) notify(message);
    return { current, finish() { if (token === generation) invalidate(); } };
  }
  return { pending, label, start, invalidate };
}
