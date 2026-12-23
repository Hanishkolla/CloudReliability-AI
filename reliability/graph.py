"""Edges point from caller to dependency; upstream callers are nx.ancestors."""
from collections import defaultdict
import networkx as nx
from .analytics import summarize
from .config import PORTS, EDGES

def dependency_graph(spans, window_seconds=3600):
    graph=nx.DiGraph()
    graph.add_nodes_from(PORTS)
    grouped=defaultdict(list)
    for span in spans:
        grouped[(span["source"],span["target"])].append(span)
    for (src,dst), rows in grouped.items():
        stats=summarize(rows,window_seconds)
        graph.add_edge(src,dst,**stats,weight=stats["p95_ms"] or 0)
    return graph

def analyze(spans, window_seconds=3600):
    graph=dependency_graph(spans,window_seconds)
    cycles=list(nx.simple_cycles(graph))
    critical=sorted(graph.nodes,key=lambda n: (-len(nx.ancestors(graph,n)),n))
    path=nx.dag_longest_path(graph,weight="weight") if nx.is_directed_acyclic_graph(graph) and graph.number_of_edges() else []
    nodes=[]
    for n in graph.nodes:
        inbound=[graph.edges[e] for e in graph.in_edges(n)]
        counts=sum(e["count"] for e in inbound)
        error_count=sum(e["errors"] for e in inbound)
        status="unknown" if not inbound else "failed" if error_count==counts else "degraded" if error_count or any(e["p95_ms"]>500 for e in inbound) else "healthy"
        if n=="gateway" and graph.number_of_edges(): status="observed"
        nodes.append({"id":n,"status":status,"upstream_impact":sorted(nx.ancestors(graph,n)),"in_degree":graph.in_degree(n),"out_degree":graph.out_degree(n)})
    return {"nodes":nodes,"edges":[{"source":a,"target":b,**d} for a,b,d in graph.edges(data=True)],
            "cycles":cycles,"critical_services":[n for n in critical if len(nx.ancestors(graph,n))],
            "critical_path":path,"critical_path_estimated_ms":round(sum(graph.edges[a,b]["weight"] for a,b in zip(path,path[1:])),2),
            "expected_edges":[{"source":a,"target":b} for a,b in EDGES],
            "note":"Observed edges only. Path sums edge P95s as a heuristic; this is not end-to-end trace latency."}

def impact(spans, service):
    graph=dependency_graph(spans)
    if service not in graph: raise ValueError("Unknown service")
    return {"failed_service":service,"affected_callers":sorted(nx.ancestors(graph,service)),
            "direct_callers":sorted(graph.predecessors(service)),
            "note":"Potential blast radius from observed caller-to-dependency edges; not a guaranteed outage."}
