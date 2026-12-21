"""Prepare a reproducible manifest from synthetic inputs; no model calls."""
import hashlib, json
from pathlib import Path
BASE = Path(__file__).resolve().parent
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    files = sorted((BASE/"corpus").glob("*"))
    raw = {p.name: digest(p) for p in files if p.is_file()}
    queries = [json.loads(l) for l in (BASE/"truth.jsonl").read_text().splitlines()]
    for q in queries:
        for t in q["expected_evidence"]:
            p = BASE/"corpus"/t["path"]
            lines = p.read_text().splitlines()
            for a,b in t["required_lines"]:
                assert 1 <= a <= b <= len(lines)
                assert lines[a-1].strip() and lines[b-1].strip()
    units = json.loads((BASE/"static_units.json").read_text())
    assert all(x["status"] == "ok" and raw[x["relative_path"]]==x["file_sha256"] for x in units)
    count = sum(len(x["units"]) for x in units)
    assert count <= 35
    version = hashlib.sha256(json.dumps(raw,sort_keys=True).encode()).hexdigest()
    obj = dict(corpus_version=version, business_commit="a889579cdaedd2ad7bb24af718fc838df9be489a",
               upstream_commit="4c1e000d8563c5ac3b231baaaf149dc4dc4d2406",
               files=raw, truth_sha256=digest(BASE/"truth.jsonl"),
               generation_sha256=digest(BASE/"generation_tasks.json"), queries=len(queries),
               answerable_count=sum(q["answerable"] for q in queries), static_units=count,
               status="prepared, not run", top_k=5, preheat=4, scored_searches=48,
               logical_generation_calls=6, model_binding=None, index_versions=None)
    (BASE/"manifest.json").write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(obj,indent=2))
if __name__=="__main__": main()
