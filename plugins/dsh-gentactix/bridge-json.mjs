// The two HTTP directions have independent limits, measured on the UTF-8 wire.
// Keep in sync with backend/runtime_bridge.py.
const CONTROL_BYTES = 4_000_000;
const CALLBACK_BYTES = 2_000_000;

export function encodeCallback(payload) {
  const body = JSON.stringify(payload);
  if (Buffer.byteLength(body) > CALLBACK_BYTES)
    throw new Error(`callback request exceeds ${CALLBACK_BYTES} bytes`);
  return body;
}

export async function readControl(req) {
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let raw = '', bytes = 0;
  for await (const chunk of req) {
    bytes += chunk.length;
    if (bytes > CONTROL_BYTES)
      throw new Error(`control request exceeds ${CONTROL_BYTES} bytes`);
    raw += decoder.decode(chunk, { stream: true });
  }
  raw += decoder.decode();
  return raw ? JSON.parse(raw) : {};
}
