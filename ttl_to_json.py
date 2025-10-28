import rdflib
import json

# Load TTL
g = rdflib.Graph()
g.parse("documents.ttl", format="ttl")

# Map URI fragments to human-readable labels
labels = {}
for s, p, o in g.triples((None, rdflib.RDFS.label, None)):
    node_id = str(s).split("#")[-1]
    labels[node_id] = str(o)

nodes = set()
edges = []

for s, p, o in g:
    if str(p).endswith("isSemanticallySimilarTo"):
        src = str(s).split("#")[-1]
        tgt = str(o).split("#")[-1]
        nodes.update([src, tgt])
        # Get similarityScore
        score = g.value(subject=s, predicate=rdflib.URIRef("http://example.org/kg#similarityScore"), default=None)
        if score:
            edges.append({
                "source": src,
                "target": tgt,
                "weight": float(score)
            })

# Create nodes list with proper labels
nodes_list = [{"key": n, "label": labels.get(n, n)} for n in nodes]

graphology_json = {
    "nodes": nodes_list,
    "edges": edges
}

# Save JSON
with open("graphology_graph.json", "w") as f:
    json.dump(graphology_json, f, indent=2)

print("Graphology JSON saved as graphology_graph.json with proper labels!")
