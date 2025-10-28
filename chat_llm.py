import requests
import google.generativeai as genai
import json

# -------------------------------
# Configuration
# -------------------------------
GRAPHDB_ENDPOINT = "http://localhost:7200/repositories/KGraph"  # Replace with your GraphDB repo URL
API_KEY = "AIzaSyAouDwhFUCk3WNY7xrLn-rUDoMTBef0UHY"

genai.configure(api_key=API_KEY)
model = genai.GenerativeModel("gemini-2.0-flash")
HEADERS = {"Accept": "application/sparql-results+json"}

# ----------------------------
# Gemini Helper
# ----------------------------
def chat_with_gemini(prompt: str) -> str:
    response = model.generate_content(prompt)
    return response.text.strip()

# ----------------------------
# GraphDB Helper Functions
# ----------------------------
def get_classes_and_properties():
    """Retrieve all classes and properties in the graph."""
    query = """
    SELECT DISTINCT ?class ?property
    WHERE {
      { ?s a ?class } UNION { ?s ?property ?o }
    }
    """
    #print("Fetching classes and properties from GraphDB...")
    r = requests.post(GRAPHDB_ENDPOINT, data={"query": query}, headers=HEADERS)
    if r.status_code != 200:
        raise Exception(f"Error retrieving classes/properties: {r.text}")
    
    results = r.json().get("results", {}).get("bindings", [])
    classes = set()
    properties = set()
    for res in results:
        if "class" in res:
            classes.add(res["class"]["value"])
        if "property" in res:
            properties.add(res["property"]["value"])
    
    print(f"Detected classes: {classes}")
    print(f"Detected properties: {properties}")
    return list(classes), list(properties)

def execute_sparql(query: str):
    """Execute SPARQL query and return results."""
    r = requests.post(GRAPHDB_ENDPOINT, data={"query": query}, headers=HEADERS)
    if r.status_code != 200:
        raise Exception(f"Error executing SPARQL: {r.text}")
    return r.json().get("results", {}).get("bindings", [])

def extract_texts_from_results(results):
    """Retrieve textExcerpt or label values."""
    texts = []
    for row in results:
        if "textExcerpt" in row:
            texts.append(row["textExcerpt"]["value"])
        elif "label" in row:
            texts.append(row["label"]["value"])
    return texts

def get_semantic_similarity(document_uri):
    """Retrieve documents similar to a given document."""
    query = f"""
    SELECT ?similar ?score
    WHERE {{
        <{document_uri}> <http://example.org/kg#isSemanticallySimilarTo> ?similar .
        <{document_uri}> <http://example.org/kg#similarityScore> ?score .
    }}
    ORDER BY DESC(?score)
    LIMIT 5
    """
    try:
        results = execute_sparql(query)
        return [(r["similar"]["value"], float(r["score"]["value"])) for r in results]
    except:
        return []

# ----------------------------
# Main Loop
# ----------------------------
def dynamic_graph_query():
    classes, properties = get_classes_and_properties()
    print("\nWelcome to GraphDB + Gemini Chat! Type 'exit' to quit.\n")
    
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() == "exit":
            print("Chatbot: Goodbye!")
            break

        # ----------------------------
        # Step 1: Generate SPARQL via Gemini
        # ----------------------------
        prompt = f"""
You are an expert in SPARQL and ontologies.
The user wants to query a graph with the following classes: {classes} 
and properties: {properties}.

Generate a SPARQL query to retrieve relevant nodes and text excerpts for the user's question:
'{user_input}'

Return only the SPARQL query, without any explanation.
"""
        sparql_query = chat_with_gemini(prompt)
        sparql_query = sparql_query.strip().replace("```sparql", "").replace("```", "")
        #print("\nGenerated SPARQL query:\n", sparql_query)

        # ----------------------------
        # Step 2: Execute SPARQL
        # ----------------------------
        try:
            results = execute_sparql(sparql_query)
            if not results:
                print("No results found. Trying to fetch all Document nodes as fallback...")
                fallback_query = """
                SELECT ?document ?textExcerpt
                WHERE {
                    ?document a <http://example.org/kg#Document> .
                    OPTIONAL { ?document <http://example.org/kg#textExcerpt> ?textExcerpt . }
                }
                LIMIT 10
                """
                results = execute_sparql(fallback_query)

            if not results:
                print("No documents found in the graph.")
                continue

            # ----------------------------
            # Step 3: Retrieve text excerpts
            # ----------------------------
            texts = extract_texts_from_results(results)
            
            # ----------------------------
            # Step 4: Use Gemini to summarize / answer
            # ----------------------------
            answer_prompt = f"""
You are an expert assistant.
Based on the following information extracted from the graph:
{texts}

Answer the user's question: '{user_input}'
"""
            answer = chat_with_gemini(answer_prompt)
            print("Chatbot:", answer)

            # ----------------------------
            # Step 5: Show semantic similarity if possible
            # ----------------------------
            for row in results:
                if "document" in row:
                    doc_uri = row["document"]["value"]
                    similar_docs = get_semantic_similarity(doc_uri)
                    if similar_docs:
                        print(f"Top similar documents to {doc_uri}:")
                        for sim_doc, score in similar_docs:
                            print(f"  {sim_doc} (score: {score})")

        except Exception as e:
            print("Error executing SPARQL or processing results:", str(e))

# ----------------------------
# Run chatbot
# ----------------------------
if __name__ == "__main__":
    dynamic_graph_query()
