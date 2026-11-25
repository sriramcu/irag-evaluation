"""Translate a Slurm array index to an existing worker's node and shard."""
import json
import os
import sys
from pathlib import Path


def worker_argv(manifest, index):
    data = json.loads(Path(manifest).read_text())
    index = int(index)
    if not 0 <= index < len(data['entries']):
        raise ValueError(f'Array index {index} outside manifest')
    entry = data['entries'][index]
    return [sys.executable, '-m', 'irag.worker', data['plan'], entry['node'], str(entry['shard'])]


def main():
    argv = worker_argv(sys.argv[1], sys.argv[2])
    os.execv(argv[0], argv)


if __name__ == '__main__':
    main()
