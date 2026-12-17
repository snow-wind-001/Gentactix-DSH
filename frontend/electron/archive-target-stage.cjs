// Linux native save staging. A receipt names one app-owned temporary folder
// in a directory chosen by the user, never the final backup file.
const { randomUUID } = require('node:crypto');
const { promises: files, constants } = require('node:fs');
const path = require('node:path');

const receiptPattern = /^archive-target-recovery-([a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})\.json$/;
const stageName = id => `.gentactix-export-${id}.tmp`;
const active = new Set();
const identity = stat => [String(stat.dev), String(stat.ino)];
const sameIdentity = (stat, expected) => String(stat.dev) === expected[0] && String(stat.ino) === expected[1];
const validIdentity = tuple => Array.isArray(tuple) && tuple.length === 2 && tuple.every(value =>
  typeof value === 'string' && /^[0-9]{1,24}$/.test(value));
const own = stat => stat.uid === BigInt(process.getuid());

async function readReceipt(receipt) {
  const fd = await files.open(receipt, constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const info = await fd.stat({bigint:true});
    if (!info.isFile() || !own(info) || (info.mode & 0o777n) !== 0o600n || info.size > 65536n) return null;
    const record = JSON.parse(await fd.readFile('utf8'));
    if (!record || typeof record.parent !== 'string' || !path.isAbsolute(record.parent) ||
        path.resolve(record.parent) !== record.parent || record.parent.includes('\0') ||
        !validIdentity(record.parentIdentity) || !validIdentity(record.stageIdentity)) return null;
    return record;
  } finally { await fd.close(); }
}

const privateStage = (info, record) => info.isDirectory() && own(info) && (info.mode & 0o777n) === 0o700n &&
  sameIdentity(info, record.stageIdentity);

async function cleanTargetStage(id, record) {
  const {parent} = record;
  // A removed or remounted drive, moved directory, or changed symlink does
  // not authorise cleanup at a new location. Retain the receipt for later.
  const parentMatches = async () => await files.realpath(parent) === parent &&
    sameIdentity(await files.lstat(parent,{bigint:true}),record.parentIdentity);
  if (!await parentMatches()) return false;
  const directory = path.join(parent,stageName(id));
  let fd;
  try { fd = await files.open(directory,constants.O_RDONLY | constants.O_DIRECTORY | constants.O_NOFOLLOW); }
  catch (error) {
    if (error.code === 'ENOENT') return parentMatches();
    throw error;
  }
  try {
    if (!privateStage(await fd.stat({bigint:true}),record)) return false;
    // Anchor file removal to the directory we opened and identified.
    const ownedDirectory = `/proc/self/fd/${fd.fd}`;
    const entries = await files.readdir(ownedDirectory,{withFileTypes:true});
    if (entries.some(entry => entry.name !== 'archive.json' || !entry.isFile())) return false;
    for (const entry of entries) {
      const temp = path.join(ownedDirectory,entry.name);
      const info = await files.lstat(temp,{bigint:true});
      if (!info.isFile() || !own(info)) return false;
      await files.unlink(temp);
    }
    if (!await parentMatches() || !privateStage(await files.lstat(directory,{bigint:true}),record)) return false;
    await files.rmdir(directory);
    return true;
  } finally { await fd.close(); }
}

function compatibilityStage(parent) {
  const pending = path.join(parent,stageName(randomUUID()));
  return {pending, async cleanup() { await files.rm(pending,{force:true}).catch(() => {}); }};
}

async function createArchiveTargetStage(profile, selectedParent) {
  const parent = await files.realpath(selectedParent);
  const parentInfo = await files.lstat(parent,{bigint:true});
  const id = randomUUID();
  const directory = path.join(parent,stageName(id));
  const receipt = path.join(profile,`archive-target-recovery-${id}.json`);
  active.add(id);
  let created = false;
  try {
    try { await files.mkdir(directory,{mode:0o700}); }
    catch (error) {
      if (!['ENOTSUP','EOPNOTSUPP','ENOSYS'].includes(error.code)) throw error;
      active.delete(id);
      return compatibilityStage(parent);
    }
    created = true;
    const stat = await files.lstat(directory,{bigint:true});
    const record = {parent,parentIdentity:identity(parentInfo),stageIdentity:identity(stat)};
    if (!privateStage(stat,record)) {
      // Some removable filesystems cannot represent a private directory.
      // Keep the original same-volume save path without a recovery receipt.
      if (stat.isDirectory() && own(stat)) await files.rmdir(directory).catch(() => {});
      active.delete(id);
      return compatibilityStage(parent);
    }
    // Write before copying any backup bytes. A profile write failure need
    // not prevent saving to a healthy destination; normal cleanup still runs.
    const recorded = await files.writeFile(receipt,JSON.stringify(record),{flag:'wx',mode:0o600}).then(() => true,() => false);
    return {pending:path.join(directory,'archive.json'), async cleanup() {
      try {
        if (await cleanTargetStage(id,record) && recorded) await files.unlink(receipt);
      } catch { /* Preserve a receipt if cleanup can be retried after restart. */ }
      finally { active.delete(id); }
    }};
  } catch(error) {
    active.delete(id);
    if (created) await files.rmdir(directory).catch(() => {});
    throw error;
  }
}

async function pruneArchiveTargetStages(profile) {
  for (const name of await files.readdir(profile).catch(() => [])) {
    const id = receiptPattern.exec(name)?.[1];
    if (!id || active.has(id)) continue;
    const receipt = path.join(profile,name);
    try {
      const record = await readReceipt(receipt);
      if (record && await cleanTargetStage(id,record)) await files.unlink(receipt);
    } catch { /* A missing or inaccessible destination cannot delay startup. */ }
  }
}

module.exports = {createArchiveTargetStage,pruneArchiveTargetStages};
