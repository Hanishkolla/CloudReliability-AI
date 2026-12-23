"""Statistical analysis without fabricated data."""
from collections import defaultdict
import math
import statistics

def percentile(values, q):
    if not values:
        return None
    sorted_values = sorted(values)
    position = (len(sorted_values)-1)*q
    low = int(math.floor(position))
    high = int(math.ceil(position))
    return round(sorted_values[low] + (sorted_values[high]-sorted_values[low])*(position-low), 2)

def summarize(spans, window_seconds):
    durations = [s["duration_ms"] for s in spans]
    errors = sum(s["status"] >= 400 for s in spans)
    count = len(spans)
    compliant = sum(s["status"] < 400 and s["duration_ms"] <= 500 for s in spans)
    sli = compliant/count if count else None
    return {"count": count, "errors": errors, "error_rate": round(errors/count*100,2) if count else None,
            "avg_ms": round(statistics.mean(durations),2) if count else None,
            "p50_ms": percentile(durations,.5), "p95_ms": percentile(durations,.95), "p99_ms": percentile(durations,.99),
            "rps": round(count/window_seconds,3), "sli_pct": round(sli*100,2) if sli is not None else None,
            "slo_pct": 99.0, "error_budget_remaining_pct": round((.01-(1-sli))/.01*100,2) if sli is not None else None}

def anomalies(spans):
    """Flag latest up to 20 observations against earlier same-edge baseline (3 sigma).
    This is a transparent heuristic, not a trained predictive model."""
    groups = defaultdict(list)
    for row in spans:
        groups[(row["source"],row["target"])].append(row)
    result = []
    for (source,target), rows in groups.items():
        if len(rows) < 30:
            continue
        recent = rows[-10:]
        baseline = [r["duration_ms"] for r in rows[:-10]]
        mean, sigma = statistics.mean(baseline), statistics.pstdev(baseline)
        current = statistics.mean(r["duration_ms"] for r in recent)
        threshold = mean + max(3*sigma, 20)
        if current > threshold:
            result.append({"edge":f"{source} → {target}","recent_avg_ms":round(current,2),
                           "baseline_avg_ms":round(mean,2),"threshold_ms":round(threshold,2),
                           "reason":"Recent mean exceeded historical baseline threshold"})
    return result

def trends(spans):
    buckets = defaultdict(list)
    for row in spans:
        buckets[int(row["ts"] // 60)*60].append(row)
    return [{"ts":ts,**summarize(rows,60)} for ts,rows in sorted(buckets.items())][-60:]
