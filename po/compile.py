#!/usr/bin/python3
"""Compile po/*.po translation catalogs into locale/<lang>/LC_MESSAGES/yafti-gtk.mo."""

import argparse
import ast
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

DOMAIN = 'yafti-gtk'


def parse_po_messages(po_path):
    """Parse msgid/msgstr entries from a UTF-8 .po file."""
    messages = {}
    current_key = None
    msgid_parts = []
    msgstr_parts = []
    fuzzy = False

    def flush():
        nonlocal current_key, msgid_parts, msgstr_parts, fuzzy
        if msgid_parts is not None and current_key is not None and not fuzzy:
            msgid = ''.join(msgid_parts)
            msgstr = ''.join(msgstr_parts)
            if msgstr:
                messages[msgid] = msgstr
        current_key = None
        msgid_parts = []
        msgstr_parts = []
        fuzzy = False

    with open(po_path, 'r', encoding='utf-8') as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                flush()
                continue
            if line.startswith('#,'):
                if 'fuzzy' in line:
                    fuzzy = True
                continue
            if line.startswith('#'):
                continue
            if line.startswith('msgid '):
                if current_key == 'msgstr':
                    flush()
                current_key = 'msgid'
                msgid_parts.append(ast.literal_eval(line[6:].strip()))
            elif line.startswith('msgstr '):
                current_key = 'msgstr'
                msgstr_parts.append(ast.literal_eval(line[7:].strip()))
            elif line.startswith('"') and current_key in ('msgid', 'msgstr'):
                text = ast.literal_eval(line)
                if current_key == 'msgid':
                    msgid_parts.append(text)
                else:
                    msgstr_parts.append(text)

    flush()
    return messages


def write_mo_file(messages, mo_path):
    """Write a GNU .mo binary catalog from an {msgid: msgstr} dict."""
    keys = sorted(messages.keys())
    offsets = []
    ids = b''
    strs = b''
    for key in keys:
        id_bytes = key.encode('utf-8')
        str_bytes = messages[key].encode('utf-8')
        offsets.append((len(ids), len(id_bytes), len(strs), len(str_bytes)))
        ids += id_bytes + b'\x00'
        strs += str_bytes + b'\x00'

    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)
    koffsets = []
    voffsets = []
    for o1, l1, o2, l2 in offsets:
        koffsets.extend((l1, o1 + keystart))
        voffsets.extend((l2, o2 + valuestart))

    header = struct.pack(
        'Iiiiiii',
        0x950412DE,
        0,
        len(keys),
        7 * 4,
        7 * 4 + len(keys) * 8,
        0,
        0,
    )
    os.makedirs(os.path.dirname(mo_path), exist_ok=True)
    with open(mo_path, 'wb') as f:
        f.write(header)
        f.write(struct.pack(f'{len(koffsets)}i', *koffsets))
        f.write(struct.pack(f'{len(voffsets)}i', *voffsets))
        f.write(ids)
        f.write(strs)


def compile_po(po_path, output_dir, check=False):
    """Compile a single .po file into output_dir/<lang>/LC_MESSAGES/yafti-gtk.mo."""
    lang = po_path.stem
    mo_path = output_dir / lang / 'LC_MESSAGES' / f'{DOMAIN}.mo'
    mo_path.parent.mkdir(parents=True, exist_ok=True)

    msgfmt = shutil.which('msgfmt')
    if msgfmt:
        cmd = [msgfmt]
        if check:
            cmd.append('--check')
        cmd.extend(['-o', str(mo_path), str(po_path)])
        subprocess.run(cmd, check=True)
        return mo_path

    messages = parse_po_messages(po_path)
    write_mo_file(messages, mo_path)
    return mo_path


def main():
    repo_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description='Compile .po files into .mo catalogs.')
    parser.add_argument('--po-dir', type=Path, default=repo_root / 'po')
    parser.add_argument('--output-dir', type=Path, default=repo_root / 'locale')
    parser.add_argument('--check', action='store_true', help='Run msgfmt --check when msgfmt is available')
    args = parser.parse_args()

    po_files = sorted(args.po_dir.glob('*.po'))
    if not po_files:
        print(f'No .po files found in {args.po_dir}', file=sys.stderr)
        return 1

    for po_path in po_files:
        mo_path = compile_po(po_path, args.output_dir, check=args.check)
        print(f'Compiled {po_path.name} -> {mo_path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
