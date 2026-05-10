import os
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from mcp.server.fastmcp import FastMCP
import pdfplumber
from dotenv import load_dotenv
import sys
import certifi

load_dotenv()

mcp = FastMCP("upload")

# =========================
# 🔐 CONFIG
# =========================
MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = "sample_mflix"
# COLLECTION_NAME = "Volkswagen"
COLLECTION_NAME = "MT535"

# Variables globales, se inicializan lazy
_embedding_model = None
_collection = None


def get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
        print("✅ Modelo de embeddings cargado", file=sys.stderr)
    return _embedding_model


def get_collection():
    global _collection
    if _collection is None:
        from pymongo import MongoClient
        client = MongoClient(
            MONGO_URI,
            serverSelectionTimeoutMS=5000,
            tls=True,
            tlsCAFile=certifi.where(),
        )
        _collection = client[DB_NAME][COLLECTION_NAME]
        print("✅ Conexión a MongoDB exitosa", file=sys.stderr)
    return _collection


# =========================
# 🧹 UTILS
# =========================
def clean(text):
    if not text:
        return ""
    return text.replace("\n", " ").strip()


def get_embedding(text):
    try:
        return get_embedding_model().encode(text).tolist()
    except Exception as e:
        print(f"❌ Error al generar embedding: {e}", file=sys.stderr)
        return None


# =========================
# 📄 EXTRAER PDF (TABLA y se convierte a TEXTO)
# =========================
def extract_documents_from_pdf(path):
    documents = []

    if not os.path.exists(path):
        print(f"❌ El archivo PDF no existe: {path}", file=sys.stderr)
        return documents

    try:
        with pdfplumber.open(path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                try:
                    tables = page.extract_tables()
                    for table in tables:
                        if not table or len(table) < 2:
                            continue
                        for row in table[1:]:
                            if not row or all(cell is None for cell in row):
                                continue
                            try:
                                doc = (
                                    f"El concesionario {clean(row[1])} pertenece a {clean(row[0])}. "
                                    f"Está ubicado en {clean(row[2])} en {clean(row[3])}, "
                                    f"provincia de {clean(row[4])}. "
                                    f"Teléfono: {clean(row[5])}. "
                                    f"Email: {clean(row[6])}."
                                )
                                documents.append(doc)
                            except IndexError as e:
                                print(f"⚠️ Fila con columnas insuficientes en página {page_num + 1}: {e}", file=sys.stderr)
                except Exception as e:
                    print(f"⚠️ Error procesando página {page_num + 1}: {e}", file=sys.stderr)
    except Exception as e:
        print(f"❌ Error al abrir el PDF: {e}", file=sys.stderr)
        return []

    print(f"📄 {len(documents)} documentos extraídos del PDF", file=sys.stderr)
    return documents

# =========================
# 📄 EXTRAER PDF (SOLO TEXTO)
# =========================
def extract_documents(path):
    documents = []

    if not os.path.exists(path):
        print(f"❌ El archivo PDF no existe: {path}", file=sys.stderr)
        return documents

    try:
        with pdfplumber.open(path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                try:
                    text = clean(page.extract_text())
                    if text:
                        documents.append(text)
                except Exception as e:
                    print(f"⚠️ Error procesando página {page_num + 1}: {e}", file=sys.stderr)
    except Exception as e:
        print(f"❌ Error al abrir el PDF: {e}", file=sys.stderr)
        return []

    print(f"📄 {len(documents)} documentos extraídos del PDF", file=sys.stderr)
    return documents


# =========================
# 🛠️ TOOL
# =========================
@mcp.tool()
def upload_data(pdf_path: str, fromTable: bool) -> dict:
    """
    Procesa un archivo PDF y lo indexa en MongoDB con embeddings vectoriales para búsqueda semántica.

    Lee el PDF desde la ruta indicada, lo divide en fragmentos de texto, genera un embedding
    vectorial para cada fragmento y los inserta en la colección de MongoDB en lotes de 50.

    Args:
        pdf_path: Ruta absoluta o relativa al archivo PDF a procesar.
        fromTable: Bandera para indicar si se deben extraer documentos de tablas.

    Returns:
        dict con:
            - inserted (int): cantidad de fragmentos insertados exitosamente.
            - errors (int): cantidad de fragmentos que fallaron al generar el embedding.
            - message (str): presente solo si el PDF no contiene documentos extraíbles.
    """
    
    if fromTable:
        documents = extract_documents_from_pdf(pdf_path)
    else:
        documents = extract_documents(pdf_path)
    if not documents:
        return {"inserted": 0, "errors": 0, "message": "No hay documentos para cargar"}

    collection = get_collection()
    docs_to_insert = []
    total_inserted = 0
    errors = 0

    for i, doc in enumerate(documents):
        embedding = get_embedding(doc)
        if embedding is None:
            errors += 1
            continue
        docs_to_insert.append({"_id": f"id{i}", "text": doc, "embedding": embedding})

        if len(docs_to_insert) == 50:
            try:
                collection.insert_many(docs_to_insert, ordered=False)
                total_inserted += len(docs_to_insert)
            except Exception as e:
                print(f"❌ Error al insertar batch: {e}", file=sys.stderr)
            docs_to_insert = []

    if docs_to_insert:
        try:
            collection.insert_many(docs_to_insert, ordered=False)
            total_inserted += len(docs_to_insert)
        except Exception as e:
            print(f"❌ Error al insertar último batch: {e}", file=sys.stderr)

    return {"inserted": total_inserted, "errors": errors}


if __name__ == "__main__":
    mcp.run(transport="stdio")