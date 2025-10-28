import json
import os
from rdflib import Graph, Literal, RDF, URIRef, Namespace
from rdflib.namespace import XSD, RDFS, DCTERMS
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from tqdm import tqdm

INPUT_JSON = "extracted_documents.json"
OUTPUT_TTL = "knowledge_graph.ttl"

# Define namespaces
EX = Namespace("http://example.org/kg#")

def load_json(file_path):
    """Load extracted document data from JSON file."""
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)

def create_rdf_graph(data):
    """Create RDF graph with document metadata."""
    g = Graph()
    g.bind("ex", EX)
    g.bind("rdfs", RDFS)
    g.bind("dcterms", DCTERMS)

    docs = []
    for item in tqdm(data, desc="Adding documents to graph"):
        file_name = os.path.basename(item["file_path"]).replace(" ", "_")
        file_uri = URIRef(EX + file_name)

        # Document node
        g.add((file_uri, RDF.type, EX.Document))
        g.add((file_uri, RDFS.label, Literal(item["metadata"]["file_name"], datatype=XSD.string)))
        g.add((file_uri, DCTERMS.format, Literal(item["file_type"], datatype=XSD.string)))
        g.add((file_uri, DCTERMS.created, Literal(item["metadata"]["created_date"], datatype=XSD.dateTime)))
        g.add((file_uri, DCTERMS.modified, Literal(item["metadata"]["modified_date"], datatype=XSD.dateTime)))
        g.add((file_uri, EX.fileSizeKB, Literal(item["metadata"]["file_size_kb"], datatype=XSD.float)))

        # Add text excerpt
        excerpt = item["extracted_text"][:500] if item["extracted_text"] else ""
        g.add((file_uri, EX.textExcerpt, Literal(excerpt, datatype=XSD.string)))

        docs.append({
            "uri": file_uri,
            "text": item["extracted_text"],
            "name": item["metadata"]["file_name"]
        })

    return g, docs

def compute_semantic_links(g, docs, threshold=0.3):
    """Compute and add semantic similarity relationships between documents."""
    print("\n🔍 Computing semantic similarity between documents...")

    texts = [doc["text"] for doc in docs]
    vectorizer = TfidfVectorizer(stop_words="english", max_features=2000)
    tfidf_matrix = vectorizer.fit_transform(texts)
    sim_matrix = cosine_similarity(tfidf_matrix)

    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            sim_score = sim_matrix[i][j]
            if sim_score >= threshold:
                g.add((docs[i]["uri"], EX.relatedTo, docs[j]["uri"]))
                g.add((docs[j]["uri"], EX.relatedTo, docs[i]["uri"]))
                g.add((docs[i]["uri"], EX.similarityScore, Literal(round(sim_score, 3), datatype=XSD.float)))
                g.add((docs[j]["uri"], EX.similarityScore, Literal(round(sim_score, 3), datatype=XSD.float)))

    print("✅ Semantic relationships added successfully!")

def save_graph(g, output_path):
    """Save RDF graph to Turtle file."""
    g.serialize(destination=output_path, format="turtle")
    print(f"📄 RDF graph saved to: {output_path}")

def main():
    print("🚀 Starting RDF generation process...")
    data = load_json(INPUT_JSON)
    g, docs = create_rdf_graph(data)
    compute_semantic_links(g, docs, threshold=0.25)
    save_graph(g, OUTPUT_TTL)
    print("✅ RDF generation complete!")

if __name__ == "__main__":
    main()
