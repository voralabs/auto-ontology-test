"""After-the-fact check, no model calls: take the names-only answers, turn every date literal
like '2025-01-01' into the stored number 20250101, run them again and score them.
Usage (from the build folder, Postgres with the erp data on a local socket): python3 harness/date_patch_check.py
"""
import json,re,subprocess,sys
sys.path.insert(0,'harness'); from score import tolerant
fixed=0
for l in open(sys.argv[1] if len(sys.argv) > 1 else 'results/gemini-4-neon-low/answers-names.jsonl'):
    r=json.loads(l); sql=r['pred_sql'] or ''
    s2=re.sub(r"(?:DATE\s*)?'(\d{4})-(\d{2})-(\d{2})'(?:::date)?", lambda m: m.group(1)+m.group(2)+m.group(3), sql, flags=re.I)
    p=subprocess.run(["psql","-h","/tmp","-p","5433","-U","postgres","-d","erp","-AtF","\t","-c",s2],capture_output=True,text=True)
    res=None if p.returncode else [line.split("\t") for line in p.stdout.strip().splitlines()]
    ok=tolerant(r['gold_rows'],res) if res is not None else False
    fixed+=ok; print(r['question_id'],ok,(p.stderr.strip()[:80] if p.returncode else res[:1]),r['gold_rows'])
print('right with dates fixed:',fixed)
