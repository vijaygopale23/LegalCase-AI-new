import networkx as nx

from ..intelligence.provider import fingerprint
from .types import Edge, MatrixRow, Node, Source


def build_graph(matrix: list[MatrixRow], legal: list[Source], documents: list[Source] | None = None) -> tuple[list[Node], list[Edge]]:
    graph = nx.MultiDiGraph()
    groups = {"party": 0, "document": 0, "evidence": 1, "claim": 2, "event": 3, "issue": 4, "provision": 5}

    def node(kind: str, key: str, label: str, status: str, evidence: Source) -> str:
        identifier = kind + "-" + fingerprint(key)[:24]
        if identifier not in graph:
            graph.add_node(identifier, subset=groups[kind], kind=kind, label=label, status=status, sources={})
        data = graph.nodes[identifier]
        data["sources"][evidence.id] = evidence
        if data["status"] != status and kind != "document":
            data["status"] = "disputed" if "disputed" in (data["status"], status) else "mixed"
        return identifier

    def connect(start: str, end: str, kind: str, *evidence: Source):
        if not graph.has_edge(start, end, kind):
            graph.add_edge(start, end, key=kind, references={})
        references = graph[start][end][kind]["references"]
        references.update({item.id: item for item in evidence})

    for reference in documents or []:
        if reference.document_id:
            node("document", reference.document_id, reference.title, "unreviewed", reference)
    for row in [*filter(lambda row: row.claim.attribute != "account", matrix),
                *filter(lambda row: row.claim.attribute == "account", matrix)][:32]:
        claim = row.claim
        source = claim.source
        identifier = node("claim", claim.id, claim.value, row.status, source)
        party = node("party", claim.party, claim.party, row.status, source)
        connect(party, identifier, "made_claim", source)
        event = node("event", claim.event, claim.event.title(), row.status, source)
        if claim.attribute == "date":
            connect(event, identifier, "occurred_on", source)
        else:
            connect(identifier, event, "relates_to", source)
        for reference in row.supporting[:4]:
            passage = node("evidence", reference.id, reference.locator or reference.title, claim.status, reference)
            connect(passage, identifier, "supports" if reference.id != source.id else "mentioned_in", reference)
            if reference.document_id:
                document = node("document", reference.document_id, reference.title, "unreviewed", reference)
                connect(passage, document, "mentioned_in", reference)
        for reference in row.conflicting[:4]:
            passage = node("evidence", reference.id, reference.locator or reference.title, "disputed", reference)
            connect(passage, identifier, "conflicts_with", reference, source)
        if legal and claim.entity.startswith("rental deposit"):
            issue = node("issue", "rental deposit", "Rental deposit", "unreviewed", source)
            connect(event, issue, "relates_to", source)
            for reference in legal[:4]:
                provision = node("provision", reference.id, reference.locator or reference.title, "retrieved", reference)
                connect(issue, provision, "relates_to", reference, source)

    layout = nx.multipartite_layout(graph, subset_key="subset", scale=1) if graph else {}
    nodes = [
        Node(id=key, kind=data["kind"], label=data["label"], status=data["status"],
             sources=list(data["sources"].values()), x=float(layout[key][0]) * 1080, y=float(layout[key][1]) * max(650, len(graph) * 36))
        for key, data in graph.nodes(data=True)
    ]
    edges = [
        Edge(id=f"{start}-{end}-{kind}", source=start, target=end, kind=kind, references=list(data["references"].values()))
        for start, end, kind, data in graph.edges(keys=True, data=True)
    ]
    return nodes, edges
