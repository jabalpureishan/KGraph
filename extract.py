import os
import json
import pdfplumber
import pandas as pd
from docx import Document as Docx
from pptx import Presentation
from tqdm import tqdm
from datetime import datetime
from pathlib import Path
from sentence_transformers import SentenceTransformer, util
import torch
import re
from urllib.parse import quote
from pathlib import Path
from datetime import datetime

# optional fallback for corrupted DOCX
try:
    import textract
    TEXTRACT_AVAILABLE = True
except ImportError:
    TEXTRACT_AVAILABLE = False

# ---------------- CONFIG ----------------
DATA_DIR = "data"
OUTPUT_JSON = "extracted_documents.json"
OUTPUT_TTL = "documents.ttl"
EX_PREFIX = "http://example.org/kg#"
EXCERPT_LIMIT = 2000
SIMILARITY_THRESHOLD = 0.45
MODEL_NAME = "all-mpnet-base-v2"
MAX_TTL_CHUNK_SIZE = 2000
# --------------------------
# ----------------------------------------


def extract_docx(path):
    try:
        doc = Docx(path)
        text = "\n".join([p.text.strip() for p in doc.paragraphs if p.text.strip()])
        if not text.strip() and TEXTRACT_AVAILABLE:
            text = textract.process(path).decode("utf-8")
        return text
    except Exception as e:
        if TEXTRACT_AVAILABLE:
            try:
                return textract.process(path).decode("utf-8")
            except Exception as e2:
                return f"[ERROR extracting DOCX via textract: {e2}]"
        return f"[ERROR extracting DOCX: {e}]"


def extract_pptx(path):
    try:
        prs = Presentation(path)
        slides = []
        for i, slide in enumerate(prs.slides, start=1):
            texts = [shape.text.strip() for shape in slide.shapes if hasattr(shape, "text") and shape.text.strip()]
            slides.append(f"Slide {i}:\n" + "\n".join(texts))
        return "\n\n".join(slides)
    except Exception as e:
        return f"[ERROR extracting PPTX: {e}]"


def extract_pdf(path):
    try:
        text = ""
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text.strip()
    except Exception as e:
        return f"[ERROR extracting PDF: {e}]"


def extract_csv(path):
    try:
        df = pd.read_csv(path)
        summary = {
            "columns": df.columns.tolist(),
            "row_count": len(df),
            "sample_rows": df.head(3).to_dict(orient="records")
        }
        return json.dumps(summary, indent=2)
    except Exception as e:
        return f"[ERROR reading CSV: {e}]"


def extract_xlsx(path):
    try:
        xls = pd.ExcelFile(path)
        summary = {}
        for sheet in xls.sheet_names:
            df = xls.parse(sheet)
            summary[sheet] = {
                "columns": df.columns.tolist(),
                "row_count": len(df),
                "sample_rows": df.head(3).to_dict(orient="records")
            }
        return json.dumps(summary, indent=2)
    except Exception as e:
        return f"[ERROR reading XLSX: {e}]" 


def get_file_metadata(path):
    stats = os.stat(path)
    return {
        "file_name": os.path.basename(path),
        "file_size_kb": round(stats.st_size / 1024, 2),
        "modified_date": datetime.fromtimestamp(stats.st_mtime).isoformat(),
        "created_date": datetime.fromtimestamp(stats.st_ctime).isoformat()
    }


# ... [keep all your extract_ functions as is] ...





MAX_TTL_CHUNK_SIZE = 2000  # keep this for consistency
EX_PREFIX = "http://example.org/kg#"

def make_safe_uri(name: str) -> str:
    """
    Convert file names to safe URI fragments:
    - Replace spaces with underscores
    - Remove unsafe characters
    - Remove leading dots
    """
    safe_name = name.strip()
    if safe_name.startswith("."):
        safe_name = safe_name[1:]
    # replace spaces with underscores
    safe_name = safe_name.replace(" ", "_")
    # remove characters that are not alphanumeric, underscore, dash, or dot
    safe_name = re.sub(r"[^a-zA-Z0-9_\-\.]", "", safe_name)
    return safe_name

def clean_text_literal(text: str) -> str:
    """
    Escape triple quotes and backslashes for safe TTL string literals
    """
    text = text.replace('"""', '\\"""')
    text = text.replace("\\", "\\\\")
    return text

def generate_ttl(data, similarities, output_ttl):
    with open(output_ttl, "w", encoding="utf-8") as ttl:
        # Prefixes
        ttl.write("@prefix dcterms: <http://purl.org/dc/terms/> .\n")
        ttl.write("@prefix ex: <http://example.org/kg#> .\n")
        ttl.write("@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n")
        ttl.write("@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n\n")

        for doc in data:
            # Safe URI for GraphDB
            safe_name = make_safe_uri(Path(doc['file_path']).stem)
            doc_uri = f"<{EX_PREFIX}{safe_name}>"

            ttl.write(f"{doc_uri} a ex:Document ;\n")
            ttl.write(f'    rdfs:label "{Path(doc["file_path"]).name}"^^xsd:string ;\n')
            ttl.write(f'    ex:fileSizeKB "{doc["metadata"]["file_size_kb"]}"^^xsd:float ;\n')

            # Clean text for TTL
            content = clean_text_literal(doc["text_excerpt"])
            ttl.write(f'    ex:textExcerpt """{content}"""^^xsd:string ;\n')

            # Metadata
            created_dt = datetime.fromisoformat(doc["metadata"]["created_date"])
            modified_dt = datetime.fromisoformat(doc["metadata"]["modified_date"])
            if modified_dt < created_dt:
                modified_dt = created_dt

            ttl.write(f'    ex:fullContentPath "{doc["full_content_path"]}"^^xsd:string ;\n')
            ttl.write(f'    dcterms:created "{created_dt.isoformat()}"^^xsd:dateTime ;\n')
            ttl.write(f'    dcterms:modified "{modified_dt.isoformat()}"^^xsd:dateTime ;\n')
            ttl.write(f'    dcterms:format "{doc["file_type"]}"^^xsd:string .\n\n')

        # Semantic similarity relationships
        ttl.write("# --- Semantic Similarity Relationships ---\n\n")
        for d1, d2, score in similarities:
            safe_d1 = make_safe_uri(d1.split(".")[0]) + (f".{d1.split('.')[-1]}" if "." in d1 else "")
            safe_d2 = make_safe_uri(d2.split(".")[0]) + (f".{d2.split('.')[-1]}" if "." in d2 else "")
            ttl.write(
                f"<{EX_PREFIX}{safe_d1}> ex:isSemanticallySimilarTo <{EX_PREFIX}{safe_d2}> ; "
                f'ex:similarityScore "{score:.3f}"^^xsd:float ; '
                f'rdfs:comment "Documents share similar content or structure."^^xsd:string .\n'
            )




def compute_semantic_similarity(data):
    """
    Compute semantic similarity for all chunks, including:
    - Between different documents
    - Between chunks of the same document (recursive)
    """
    model = SentenceTransformer(MODEL_NAME)
    texts = []
    uris = []

    for doc in data:
        content = doc["extracted_text"]
        if len(content) <= MAX_TTL_CHUNK_SIZE:
            texts.append(content)
            uris.append(Path(doc['file_path']).name)
        else:
            chunks = [content[i:i + MAX_TTL_CHUNK_SIZE] for i in range(0, len(content), MAX_TTL_CHUNK_SIZE)]
            for idx, chunk in enumerate(chunks, start=1):
                texts.append(chunk)
                uris.append(f"{Path(doc['file_path']).stem}.Content{idx}")

    embeddings = model.encode(texts, convert_to_tensor=True, show_progress_bar=True)
    sim_matrix = util.pytorch_cos_sim(embeddings, embeddings)

    similarities = []
    n = len(texts)
    for i in range(n):
        for j in range(i + 1, n):
            score = sim_matrix[i][j].item()
            if score >= SIMILARITY_THRESHOLD:
                similarities.append((uris[i], uris[j], score))

    # Optional: include recursive similarity within same document
    # (chunks of the same document can also link to each other)
    doc_to_chunks = {}
    for uri in uris:
        doc_name = uri.split(".Content")[0]
        doc_to_chunks.setdefault(doc_name, []).append(uri)

    for chunks in doc_to_chunks.values():
        for i in range(len(chunks)):
            for j in range(i + 1, len(chunks)):
                if (chunks[i], chunks[j],) not in [(s[0], s[1]) for s in similarities]:
                    # compute similarity between these chunks
                    idx_i = uris.index(chunks[i])
                    idx_j = uris.index(chunks[j])
                    score = sim_matrix[idx_i][idx_j].item()
                    if score >= SIMILARITY_THRESHOLD:
                        similarities.append((chunks[i], chunks[j], score))

    return similarities



def main():
    results = []
    files = [f for f in os.listdir(DATA_DIR) if not f.startswith("~$")]

    print(f"\n🔍 Scanning {len(files)} files in '{DATA_DIR}'...\n")
    for file in tqdm(files):
        path = os.path.join(DATA_DIR, file)
        ext = file.lower().split(".")[-1]
        metadata = get_file_metadata(path)

        if ext == "docx":
            content = extract_docx(path)
        elif ext == "pptx":
            content = extract_pptx(path)
        elif ext == "pdf":
            content = extract_pdf(path)
        elif ext == "csv":
            content = extract_csv(path)
        elif ext in ["xlsx", "xls"]:
            content = extract_xlsx(path)
        else:
            content = f"[UNSUPPORTED FILE TYPE: {ext}]"

        text_excerpt = content[:EXCERPT_LIMIT] if len(content) > EXCERPT_LIMIT else content

        result = {
            "file_path": path,
            "file_type": ext,
            "metadata": metadata,
            "extracted_text": content,
            "text_excerpt": text_excerpt,
            "full_content_path": os.path.abspath(OUTPUT_JSON)
        }
        results.append(result)

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\n Extraction complete Saved to {OUTPUT_JSON}")

    print("\nComputing semantic similarity between documents...")
    similarities = compute_semantic_similarity(results)
    print(f"Found {len(similarities)} strong semantic links (>{SIMILARITY_THRESHOLD})")

    generate_ttl(results, similarities, OUTPUT_TTL)
    print(f" TTL generated with semantic links: {OUTPUT_TTL}")


if __name__ == "__main__":
    main()