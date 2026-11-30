"""Bundle actual recorded analysis for a read-only Vercel portfolio deployment.
Run with the existing API venv; this performs no model inference.
"""
import cv2
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

WEB=Path(__file__).resolve().parents[1]
AERION=WEB.parent
sys.path.insert(0,str(AERION/'api'))
from app.pipeline import mission_report, save_detection_screenshot

def main():
    data=WEB/'data'; public=WEB/'public'/'replay'
    for folder in [data/'media',data/'evaluation',data/'reports',public/'evidence']:
        folder.mkdir(parents=True,exist_ok=True)
    source=AERION/'media'/'search.mp4'
    shutil.copy2(source,public/'search.mp4')
    shutil.copy2(AERION/'media'/'ATTRIBUTION.md',public/'ATTRIBUTION.md')
    for name in ['preview-runs.json','footage-source.json']:
        shutil.copy2(AERION/'media'/name,data/'media'/name)
    shutil.copy2(AERION/'evaluation'/'visdrone_mot_val_160.json',data/'evaluation'/'visdrone_mot_val_160.json')
    preview=json.loads((data/'media'/'preview-runs.json').read_text())
    assert preview['sha256']==hashlib.sha256(source.read_bytes()).hexdigest()
    evidence={}
    for mode in ['standard','enhanced']:
        run=preview[mode]; report=mission_report(run['run_id'])
        timestamps={0.0}
        latest={d['track_id']:d for d in run['detections'] if d['track_id'] is not None}
        timestamps.update(d['timestamp_s'] for d in latest.values())
        timestamps.update(d['timestamp_s'] for d in report['survivor_candidates'])
        shots=[]
        for timestamp in sorted(timestamps):
            filename=save_detection_screenshot(run['run_id'],timestamp)
            cv2.imwrite(str(public/'evidence'/filename),cv2.imread(str(AERION/'artifacts'/filename)),[cv2.IMWRITE_JPEG_QUALITY,80])
            shots.append({'timestamp_s':timestamp,'filename':filename})
        evidence[run['run_id']]=shots
        for candidate in report['survivor_candidates']:
            candidate['evidence']='/replay/evidence/'+Path(candidate['evidence']).name
        report['hosting_note']='Saved analysis replay. New inference requires the native FastAPI backend.'
        (data/'reports'/f"{run['run_id']}.json").write_text(json.dumps(report,indent=2))
    (data/'evidence.json').write_text(json.dumps(evidence,indent=2))
    records=[]
    for file in sorted((AERION/'artifacts').glob('run-*.json')):
        run=json.loads(file.read_text())
        if run.get('mode') not in ['standard','enhanced']:continue
        meta=file.stat(); explicit=run.get('completed_at') or run.get('created_at') or run.get('generated_at')
        date=explicit[:10] if explicit else datetime.fromtimestamp(getattr(meta,'st_birthtime',meta.st_mtime),timezone.utc).strftime('%Y-%m-%d')
        tracks={d['track_id'] for d in run.get('detections',[]) if isinstance(d.get('track_id'),(int,float))}
        records.append({'id':run['run_id'],'date':date,'mode':run['mode'],'video':run.get('video','Recorded footage'),'candidates':len(tracks),'dateSource':'mission timestamp' if explicit else 'file creation time'})
    (data/'activity-records.json').write_text(json.dumps(records,indent=2))
    print(f'Bundled {len(records)} actual mission records and {sum(map(len,evidence.values()))} evidence frames. No inference performed.')

if __name__=='__main__':main()
