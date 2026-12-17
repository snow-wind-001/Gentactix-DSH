import { readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

export function injectWebBootstrap(html) {
  const chunks = html.split('<!-- gentactix:container-bootstrap -->');
  if (chunks.length !== 2 || html.includes('/container-config.js')) {
    throw new Error('The container frontend must have one unused bootstrap marker');
  }
  return chunks.join('<script src="/container-config.js"></script>');
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const filename = process.argv[2];
  if (!filename) throw new Error('Expected the container frontend HTML path');
  writeFileSync(filename, injectWebBootstrap(readFileSync(filename, 'utf8')));
}
