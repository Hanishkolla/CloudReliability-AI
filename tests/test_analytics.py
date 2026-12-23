import pytest
from reliability.analytics import percentile,summarize,anomalies,trends
from reliability.graph import analyze,impact
from reliability.store import Store

def span(a,b,ms=10,status=200,ts=60):
    return {"source":a,"target":b,"duration_ms":ms,"status":status,"ts":ts,"trace_id":"trace","operation":"/work"}

@pytest.mark.parametrize("values,q,expected", [([], .95,None),([10],.95,10),([0,100],.95,95),([1,2,3,4],.5,2.5),([20,10],.99,19.9)])
def test_percentile(values,q,expected):
    assert percentile(values,q)==expected

def test_empty_metrics():
    assert summarize([],60)["sli_pct"] is None

def test_error_budget():
    s=summarize([span("gateway","orders"),span("gateway","users",600),span("gateway","orders",20,503)],60)
    assert s["count"]==3 and s["errors"]==1 and s["sli_pct"]==33.33
    assert s["error_budget_remaining_pct"]<0

def test_edges_observed_only():
    g=analyze([span("gateway","orders"),span("orders","payments",30)])
    assert len(g["edges"])==2
    assert g["critical_path"]==["gateway","orders","payments"]
    assert g["critical_path_estimated_ms"]==40

def test_blast_radius():
    assert impact([span("gateway","orders"),span("orders","payments")],"payments")["affected_callers"]==["gateway","orders"]

def test_no_impact_unobserved():
    assert impact([],"users")["affected_callers"]==[]

def test_cycle():
    g=analyze([span("gateway","orders"),span("orders","gateway")])
    assert g["cycles"] and g["critical_path"]==[]

def test_error_health():
    g=analyze([span("orders","payments",10,503)])
    assert next(n["status"] for n in g["nodes"] if n["id"]=="payments")=="failed"

def test_degraded_health():
    g=analyze([span("orders","payments",600)])
    assert next(n["status"] for n in g["nodes"] if n["id"]=="payments")=="degraded"

def test_anomalies():
    rows=[span("orders","payments",10) for _ in range(25)]+[span("orders","payments",150) for _ in range(10)]
    assert anomalies(rows)[0]["recent_avg_ms"]==150

def test_no_anomaly_without_baseline():
    assert anomalies([span("gateway","users",1000)])==[]

def test_trend_buckets():
    assert len(trends([span("gateway","users",ts=60),span("gateway","users",ts=120)]))==2

def test_storage(tmp_path):
    db=Store(tmp_path/"test.sqlite")
    db.add(span("gateway","users",ts=__import__("time").time()))
    assert db.recent()[0]["target"]=="users"
    assert len(db.trace("trace"))==1
    assert not db.trace("missing")
