import faiss
import pickle
from sentence_transformers import SentenceTransformer

MODEL = SentenceTransformer("all-MiniLM-L6-v2")

INDEX_PATH = "rag/vector_store/code.index"
FILES_PATH = "rag/vector_store/files.pkl"

index = faiss.read_index(INDEX_PATH)
files = pickle.load(open(FILES_PATH, "rb"))

def retrieve_context(query, k=3):
    """
    Legacy retriever (text only).
    Use retrieve_context_bundle for advanced reasoning.
    """
    q_embedding = MODEL.encode([query])
    _, indices = index.search(q_embedding, k)

    results = []
    for i in indices[0]:
        try:
            with open(files[i], "r", encoding="utf-8", errors="ignore") as f:
                results.append(f.read())
        except:
            pass

    return "\n\n".join(results)[:4000]

def retrieve_context_bundle(query, k=3):
    q_embedding = MODEL.encode([query])
    _, indices = index.search(q_embedding, k)

    contexts = []

    for i in indices[0]:
        path = files[i]
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            contexts.append({
                "path": path,
                "content": f.read()
            })

    return contexts
