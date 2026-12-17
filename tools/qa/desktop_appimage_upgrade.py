"""Replace a real AppImage in a private user profile and reopen an old checkpoint."""
import argparse
import json
from pathlib import Path

from tools.qa.desktop_exit_lifecycle import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--old', type=Path, required=True)
    parser.add_argument('--new', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument('--baseline', action='store_true', help='Reproduce loss of the configured project selection')
    probes.add_argument('--truncated-update', action='store_true',
                        help='Reject a cut-off update and reopen the old reader before a full upgrade')
    probes.add_argument('--corrupt-update', action='store_true',
                        help='Reject an equal-length corrupt update with and without a checksum before a full upgrade')
    probes.add_argument('--interrupt-replacement', choices=('image','launcher'),
                        help='Kill the QA installer after the chosen rename, then reopen the installed reader')
    args = parser.parse_args()
    old, new = args.old.resolve(), args.new.resolve()
    if old == new or any(path.suffix != '.AppImage' or not path.is_file() for path in (old,new)):
        parser.error('Use two distinct AppImage build artifacts')
    if args.out.exists():
        parser.error('Choose a fresh evidence directory')
    result = run(args.out.resolve(), None, appimage_upgrade={'old':old, 'new':new, 'baseline':args.baseline,
                                                            'truncated':args.truncated_update, 'corrupt':args.corrupt_update,
                                                            'interrupt':args.interrupt_replacement})
    (args.out/'result.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n', encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__ == '__main__':
    main()
