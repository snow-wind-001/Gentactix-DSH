"""Independently check the final checkpoints of a completed browser catalogue run."""
import argparse
from collections import Counter
import json
from pathlib import Path

from backend import checkpoint_codec
from gentactix import history_replay
from tools.qa.history_reader_restart import cases_for


def audit(directory):
    current = {row['profile']:row for row in cases_for()}
    coverage = json.loads((directory/'coverage.json').read_text(encoding='utf-8'))
    assert coverage.keys()==current.keys(), 'The browser run did not cover the current catalogue'
    audited = []
    formats = Counter()
    for profile, expected in current.items():
        receipt = coverage[profile]
        batch = directory/receipt['evidence']
        mid = json.loads((batch/(profile+'@'+expected['version']+'.json')).read_text(encoding='utf-8'))
        assert mid['sid']==receipt['sid'] and mid['identity']==receipt['identity']
        assert len(mid['file_sha256'])==64 and receipt['midpoint']==(expected['total']+1)//2
        file = batch/'session_dir'/(receipt['sid']+'.json')
        text = file.read_text(encoding='utf-8')
        kind = json.loads(text)['format']
        saved = checkpoint_codec.decode_checkpoint_text(text)
        del text
        assert saved['history_source_only'] is True and saved['turn_count']+1==expected['total']
        assert saved['war_state']['historical_initial']['version']==expected['version']==receipt['version']
        assert saved['_local_archive_instance']==receipt['identity']['instance']
        record = saved['war_state']['history_replay']
        assert record['status']=='completed' and record['dataset_hash']==receipt['identity']['dataset_hash']
        history_replay.validate_source_reading_chain(saved)
        history = [row['after']['history_replay']['event'] for row in saved['trajectory']]
        assert [entry['event'] for entry in history]==expected['entries']
        assert [(entry['date_label'],entry['precision']) for entry in history]==expected['dates']
        formats[kind] += 1
        audited.append({'profile':profile,'version':expected['version'],'entries':len(history),'checkpoint_format':kind})
        del saved, history, record
    report = {'profiles':len(audited),'entries':sum(row['entries'] for row in audited),
              'formats':dict(formats),'checkpoints':audited}
    (directory/'checkpoint-audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    args = parser.parse_args()
    report = audit(args.directory)
    print(json.dumps({key:report[key] for key in ('profiles','entries','formats')}))
