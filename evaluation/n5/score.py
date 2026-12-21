"""Offline retrieval scorer. Input records MUST come from a verified, single actual retrieval.
No network or production overhead; no generated/placeholder metric rows.
Input JSONL: group, query_id, results: [{rank,path,sha256,verified,start_line,start_column,end_line,end_column}],
latency_ms, failure_reason (null on success). Missing rows and duplicate ranks are rejected.
"""
import json, sys
from statistics import mean, median
from pathlib import Path
BASE=Path(__file__).resolve().parent
KS=(1,3,5)
def read_jsonl(p):
    return [json.loads(s) for s in Path(p).read_text(encoding="utf-8").splitlines() if s.strip()]
def fact_span(path, lines):
    text=(BASE/"corpus"/path).read_text(encoding="utf-8").splitlines()
    a,b=lines
    return (a,len(text[a-1])-len(text[a-1].lstrip())+1),(b,len(text[b-1].rstrip()))
def covered(n,t,f,hashes):
    if not n.get("verified") or n.get("path")!=t["path"] or n.get("sha256")!=hashes[t["path"]]: return False
    a,b=fact_span(t["path"],f)
    if any(n.get(k) is None for k in ("start_line","start_column","end_line","end_column")): return False
    return (n["start_line"],n["start_column"])<=a and (n["end_line"],n["end_column"])>=b
def score(q, record, hashes):
    ns=sorted(record["results"],key=lambda n:n["rank"])
    ranks=[n["rank"] for n in ns]
    if len(ranks)!=len(set(ranks)) or any(not 1<=r<=5 for r in ranks): raise ValueError("Invalid original ranks")
    targets=q["expected_evidence"]
    if not targets:
        return {"answerable":False,"returned_count":len(ns),"failure_reason":record.get("failure_reason")}
    done={}; hits={}; partial={}
    for t in targets:
        tid=t["target_id"]
        fact_ranks=[]
        for f in t["required_lines"]:
            fact_ranks.append(next((n["rank"] for n in ns if covered(n,t,f,hashes)),None))
        partial[tid]=fact_ranks
        if all(x is not None for x in fact_ranks): done[tid]=max(fact_ranks)
    if record.get("failure_reason"): done={}
    for k in KS:
        h=sum(r<=k for r in done.values())
        hits[f"recall@{k}"]=h/len(targets)
        hits[f"hit@{k}"]=int(h>0)
        hits[f"all@{k}"]=int(h==len(targets))
    hits["mrr@5"]=1/min(done.values()) if done else 0.0
    return dict(answerable=True,**hits,first_complete_rank=min(done.values()) if done else None,
                target_complete_rank=done,partial_fact_ranks=partial,failure_reason=record.get("failure_reason"))
def main(path):
    manifest=json.loads((BASE/"manifest.json").read_text())
    truth={q["query_id"]:q for q in read_jsonl(BASE/"truth.jsonl")}
    rows=read_jsonl(path); seen=set(); groups={}
    if not rows: raise ValueError('No retrieval records')
    for row in rows:
        key=row["group"],row["query_id"]
        if key in seen or key[0] not in {"A","B","C","D"} or key[1] not in truth: raise ValueError(f"Bad/duplicate query row: {key}")
        seen.add(key)
        row["metrics"]=score(truth[key[1]],row,manifest["files"])
        groups.setdefault(key[0],[]).append(row)
    summary={}
    for group,rs in groups.items():
        if len(rs)!=len(truth): raise ValueError(f"Incomplete group {group}: {len(rs)}/{len(truth)}")
        ms=[r["metrics"] for r in rs if r["metrics"]["answerable"]]
        stats={k:mean(m[k] for m in ms) for k in ms[0] if k.startswith(("recall@","hit@","all@","mrr@"))}
        lats=[r["latency_ms"] for r in rs if isinstance(r.get("latency_ms"),(int,float))]
        summary[group]=dict(**stats,answerable_n=len(ms),no_answer_n=len(rs)-len(ms),
                            failures=sum(bool(r.get("failure_reason")) for r in rs),
                            median_latency_ms=median(lats) if lats else None)
    print(json.dumps({"groups":summary,"rows":rows},ensure_ascii=False,indent=2))
if __name__=="__main__": main(sys.argv[1])
