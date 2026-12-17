export function historicalSourceUrl(value: unknown): string | undefined {
  // A damaged archive locator should remain a citation, without the browser
  // silently recovering a different address from an array or malformed URL.
  if (typeof value !== 'string' || /[\\\u0000-\u001f\u007f]/.test(value)) return;
  const address = value.trim();
  if (!/^https?:\/\/[^/\s]/i.test(address)) return;
  try {
    const url = new URL(address);
    if (!url.username && !url.password && (url.protocol === 'https:' || url.protocol === 'http:')) return address;
  } catch {
    // Archive locators can refer to offline material and remain visible as text.
  }
}

const publicationCopies = new Map([
  ['https://www.openstax.marxists.info/chinese/pdf/ccp/2/1-10a.pdf',
    'https://www.marxists.org/chinese/pdf/ccp/2/1-10a.pdf'],
  ['https://www.openstax.marxists.info/chinese/pdf/ccp/3/12.pdf',
    'https://www.marxists.org/chinese/pdf/ccp/3/12.pdf'],
]);

export function historicalPublicationCopy(recorded?: string): string | undefined {
  const source = historicalSourceUrl(recorded);
  if (!source) return;
  const url = new URL(source);
  if (url.username || url.password || url.search || (url.hash && !/^#page=[1-9][0-9]*$/.test(url.hash))) return;
  const copy = publicationCopies.get(url.origin + url.pathname);
  if (copy) return copy + url.hash;
}
