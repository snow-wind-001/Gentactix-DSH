// Loaded only by the isolated Electron export probe.
const fs = require('node:fs');
const path = require('node:path');
const folder = process.env.GENTACTIX_QA_EXPORT_DESTINATION;
const profile = process.env.GENTACTIX_DESKTOP_DATA;
if (!folder || !profile || path.dirname(folder) !== path.dirname(profile) ||
    !path.basename(path.dirname(folder)).startsWith('isolated-desktop-')) throw Error('Use an isolated export probe');
const request = path.join(profile, 'qa-cut-export-copy');
const reached = path.join(profile, 'qa-export-partial.json');
const noLinks = process.env.GENTACTIX_QA_EXPORT_NO_LINK === '1';
const destination = path.join(folder,'reader backup.json');
const privateStage = /^\.gentactix-export-[a-f0-9-]{36}\.tmp$/;
const onSelectedVolume = target => {
  const parent = path.dirname(target);
  return (parent === folder && privateStage.test(path.basename(target))) ||
    (path.dirname(parent) === folder && privateStage.test(path.basename(parent)) && path.basename(target) === 'archive.json');
};
const copy = fs.promises.copyFile.bind(fs.promises);
if (process.env.GENTACTIX_QA_EXPORT_SYNC === '1') {
  const open = fs.promises.open.bind(fs.promises);
  fs.promises.open = async (target, ...options) => {
    const handle = await open(target, ...options);
    const stage = typeof target === 'string' && onSelectedVolume(target) ? 'file' : target === folder ? 'directory' : null;
    if (!stage) return handle;
    const sync = handle.sync.bind(handle);
    handle.sync = async () => {
      const fault = path.join(profile,`qa-export-sync-${stage}`);
      const log = path.join(profile,'qa-export-sync.log');
      if (fs.existsSync(fault)) {
        const code = (await fs.promises.readFile(fault,'ascii')).trim();
        await fs.promises.unlink(fault);
        await fs.promises.appendFile(log,`${stage} ${code}\n`);
        throw Object.assign(new Error('QA destination writeback failed'),{code});
      }
      await sync();
      await fs.promises.appendFile(log,`${stage} ok\n`);
    };
    return handle;
  };
}
if (noLinks) {
  const link = fs.promises.link.bind(fs.promises);
  fs.promises.link = async (source,target) => {
    if (target !== destination) return link(source,target);
    await fs.promises.appendFile(path.join(profile,'qa-link-rejected'),'EPERM\n');
    const race = path.join(profile,'qa-race-export-destination');
    if (fs.existsSync(race)) {
      await fs.promises.unlink(race);
      await fs.promises.writeFile(target,'another application just saved here\n',{flag:'wx',mode:0o600});
    }
    throw Object.assign(Error('QA filesystem does not support hard links'),{code:'EPERM'});
  };
}
fs.promises.copyFile = async (source, target, flags) => {
  const cutHere = noLinks ? target===destination : onSelectedVolume(target) && path.basename(source)==='archive.json';
  if (cutHere && fs.existsSync(request)) {
    const fd = await fs.promises.open(source, 'r');
    const prefix = Buffer.alloc(1024 * 1024);
    try {
      if ((await fd.read(prefix, 0, prefix.length, 0)).bytesRead !== prefix.length) throw Error('Expected a large reader fixture');
    } finally { await fd.close(); }
    await fs.promises.writeFile(target, prefix, {flag:'wx', mode:0o600});
    await fs.promises.unlink(request);
    await fs.promises.writeFile(reached, JSON.stringify({target, bytes:prefix.length}),{flag:'wx',mode:0o600});
    // The supervising test terminates this Electron process, not the host.
    return new Promise(() => {});
  }
  return copy(source, target, flags);
};
