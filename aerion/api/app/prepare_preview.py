"""Compute a source-bound preview from the actual default clip, without changing models."""
import hashlib
import json
from .pipeline import DEFAULT_VIDEO, MEDIA, process_video


def main():
    source_hash = hashlib.sha256(DEFAULT_VIDEO.read_bytes()).hexdigest()
    runs = {mode: process_video(mode, stride=6, confidence=0.25)
            for mode in ('standard', 'enhanced')}
    if hashlib.sha256(DEFAULT_VIDEO.read_bytes()).hexdigest() != source_hash:
        raise RuntimeError('Video changed during analysis; preview not saved')
    (MEDIA / 'preview-runs.json').write_text(json.dumps({'sha256': source_hash, **runs}))
    for mode, run in runs.items():
        print(mode, run['run_id'], run['metrics'])


if __name__ == '__main__':
    main()
