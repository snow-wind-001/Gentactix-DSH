const assert = require('node:assert/strict');
const {promises:fs} = require('node:fs');
const path = require('node:path');
const {tmpdir} = require('node:os');
const modulePath = require.resolve('../../frontend/electron/archive-target-stage.cjs');

function restart() {
  delete require.cache[modulePath];
  return require(modulePath);
}

async function missing(name) {
  await assert.rejects(fs.lstat(name), {code:'ENOENT'});
}

async function setup(root,name) {
  const directory = path.join(root,name);
  const profile = path.join(directory,'profile');
  const target = path.join(directory,'target');
  await fs.mkdir(profile,{recursive:true});
  await fs.mkdir(target);
  return {profile,target};
}

async function main() {
  const root = await fs.mkdtemp(path.join(tmpdir(),'qa-archive-target-'));
  try {
    {
      const {profile,target} = await setup(root,'normal');
      const app = restart();
      const stage = await app.createArchiveTargetStage(profile,target);
      assert.equal((await fs.stat(path.dirname(stage.pending))).mode & 0o777,0o700);
      const [receipt] = await fs.readdir(profile);
      assert.equal((await fs.stat(path.join(profile,receipt))).mode & 0o777,0o600);
      await fs.writeFile(stage.pending,'live backup');
      await app.pruneArchiveTargetStages(profile);
      assert.equal(await fs.readFile(stage.pending,'utf8'),'live backup');
      const final = path.join(target,'my backup.json');
      await fs.link(stage.pending,final);
      await stage.cleanup();
      assert.deepEqual(await fs.readdir(profile),[]);
      assert.deepEqual(await fs.readdir(target),['my backup.json']);
      assert.equal(await fs.readFile(final,'utf8'),'live backup');
    }

    {
      const {profile,target} = await setup(root,'interrupted');
      const stage = await restart().createArchiveTargetStage(profile,target);
      await fs.writeFile(stage.pending,'only a prefix');
      const unrelated = path.join(target,'.gentactix-export-00000000-1111-2222-3333-444444444444.tmp');
      await fs.writeFile(unrelated,'do not delete');
      await restart().pruneArchiveTargetStages(profile);
      await missing(path.dirname(stage.pending));
      assert.deepEqual(await fs.readdir(profile),[]);
      assert.equal(await fs.readFile(unrelated,'utf8'),'do not delete');
    }

    {
      const {profile,target} = await setup(root,'changed-parent');
      const stage = await restart().createArchiveTargetStage(profile,target);
      await fs.writeFile(stage.pending,'old folder');
      await fs.rename(target,target+'-moved');
      await fs.symlink(target+'-moved',target);
      await restart().pruneArchiveTargetStages(profile);
      assert.equal(await fs.readFile(stage.pending,'utf8'),'old folder');
      assert.equal((await fs.readdir(profile)).length,1);
      await fs.unlink(target);
      await fs.rename(target+'-moved',target);
      await restart().pruneArchiveTargetStages(profile);
      await missing(path.dirname(stage.pending));
    }

    {
      const {profile,target} = await setup(root,'changed-stage');
      const stage = await restart().createArchiveTargetStage(profile,target);
      const owned = path.dirname(stage.pending);
      await fs.writeFile(stage.pending,'original');
      await fs.rename(owned,owned+'-moved');
      await fs.mkdir(owned,{mode:0o700});
      await fs.writeFile(stage.pending,'replacement');
      await restart().pruneArchiveTargetStages(profile);
      assert.equal(await fs.readFile(stage.pending,'utf8'),'replacement');
      await fs.unlink(stage.pending);
      await fs.rmdir(owned);
      await fs.rename(owned+'-moved',owned);
      const unrelated = path.join(target,'preserve this file');
      await fs.writeFile(unrelated,'unrelated');
      await fs.rename(stage.pending,stage.pending+'.original');
      await fs.symlink(unrelated,stage.pending);
      await restart().pruneArchiveTargetStages(profile);
      assert((await fs.lstat(stage.pending)).isSymbolicLink());
      assert.equal(await fs.readFile(unrelated,'utf8'),'unrelated');
      await fs.unlink(stage.pending);
      await fs.rename(stage.pending+'.original',stage.pending);
      await restart().pruneArchiveTargetStages(profile);
      await missing(owned);
    }
    {
      const {profile,target} = await setup(root,'shared-mode-volume');
      const mkdir = fs.mkdir;
      const stage = await (async () => {
        fs.mkdir = async (directory, options) => {
          await mkdir(directory,options);
          await fs.chmod(directory,0o755);
        };
        try { return await restart().createArchiveTargetStage(profile,target); }
        finally { fs.mkdir = mkdir; }
      })();
      assert.equal(path.dirname(stage.pending),target);
      assert.deepEqual(await fs.readdir(profile),[]);
      await fs.writeFile(stage.pending,'removable-volume backup');
      await stage.cleanup();
      assert.deepEqual(await fs.readdir(target),[]);
    }
  } finally { await fs.rm(root,{force:true,recursive:true}); }
  console.log('5 destination staging, compatibility, cleanup, and file identity checks passed');
}

main().catch(error => { console.error(error); process.exitCode = 1; });
