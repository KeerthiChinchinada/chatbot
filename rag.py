import os
import faiss
import numpy as np
import requests
from pypdf import PdfReader

UPLOAD_FOLDER = "uploads"
INDEX_FOLDER = "vectorstore"

EMBED_MODEL = "nomic-embed-text"
LLM_MODEL = "llama3.2:1b"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(INDEX_FOLDER, exist_ok=True)

index = None
chunks = []


# Convert text into embeddings using Ollama
def get_embeddings(texts):

    response = requests.post(
        "http://localhost:11434/api/embed",
        json={
            "model": EMBED_MODEL,
            "input": texts
        },
        timeout=120
    )

    response.raise_for_status()

    embeddings = np.array(
        response.json()["embeddings"],
        dtype="float32"
    )

    return embeddings


# Process uploaded PDF
def process_pdf(filepath):

    global index, chunks

    reader = PdfReader(filepath)
    text = ""

    for page in reader.pages:
        text += page.extract_text() or ""

    chunks = [
        text[i:i + 500]
        for i in range(0, len(text), 400)
        if text[i:i + 500].strip()
    ]

    if not chunks:
        return "No readable text found in PDF."

    embeddings = get_embeddings(chunks)

    index = faiss.IndexFlatL2(embeddings.shape[1])
    index.add(embeddings)

    faiss.write_index(
        index,
        os.path.join(INDEX_FOLDER, "docs.index")
    )

    np.save(
        os.path.join(INDEX_FOLDER, "chunks.npy"),
        np.array(chunks, dtype=object)
    )

    return f"Successfully processed {len(chunks)} document chunks."


# Answer employee questions
def ask_question(question):

    global index, chunks

    if index is None:
        return "Please upload a company PDF first."

    query = get_embeddings([question])

    distances, positions = index.search(
        query,
        k=min(3, len(chunks))
    )

    context = "\n".join(
        chunks[i] for i in positions[0] if i >= 0
    )

    prompt = f"""
Answer the employee's question using only the
following company document information.

If the information is unavailable, say so clearly.

Document information:
{context}

Employee question:
{question}
"""

    response = requests.post(
        "http://localhost:11434/api/generate",
        json={
            "model": LLM_MODEL,
            "prompt": prompt,
            "stream": False
        },
        timeout=120
    )

    response.raise_for_status()

    return response.json()["response"]