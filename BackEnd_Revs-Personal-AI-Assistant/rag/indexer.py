import os
import pickle
import faiss
from sentence_transformers import SentenceTransformer

MODEL = SentenceTransformer("all-MiniLM-L6-v2")

# Folder yang DIABAIKAN (PENTING untuk Laravel)
IGNORED_DIRS = {
    "vendor",
    "node_modules",
    "storage",
    "bootstrap/cache",
    ".git",
    "__pycache__",
}

ALLOWED_EXTENSIONS = (".php", ".js", ".py")


def is_ignored_path(path: str) -> bool:
    return any(ignored in path.replace("\\", "/") for ignored in IGNORED_DIRS)


def index_project(path):
    texts = []
    files = []

    for root, _, filenames in os.walk(path):
        if is_ignored_path(root):
            continue

        for file in filenames:
            if file.endswith(ALLOWED_EXTENSIONS):
                full_path = os.path.join(root, file)

                try:
                    with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()

                        if not content.strip():
                            continue

                        # 🔥 PENTING: simpan PATH + ISI FILE
                        texts.append(
                            f"FILE_PATH: {full_path}\n\n{content}"
                        )
                        files.append(full_path)

                except Exception as e:
                    print(f"⚠️ Skip file: {full_path} ({e})")

    if not texts:
        print("❌ Tidak ada file yang bisa di-index.")
        return

    print("🔄 Membuat embedding...")
    embeddings = MODEL.encode(texts, show_progress_bar=True)

    dim = embeddings.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(embeddings)

    os.makedirs("rag/vector_store", exist_ok=True)

    faiss.write_index(index, "rag/vector_store/code.index")

    with open("rag/vector_store/files.pkl", "wb") as f:
        pickle.dump(files, f)

    print(f"✅ Indexed {len(files)} files")


if __name__ == "__main__":
    project_path = input("Masukkan path project (misal Laravel): ").strip()
    index_project(project_path)
