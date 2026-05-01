from mcp.server.fastmcp import FastMCP
import pdfplumber
from dotenv import load_dotenv
from pymongo import MongoClient
from openai import OpenAI
from sentence_transformers import SentenceTransformer
import sys
import certifi
import os

load_dotenv()  # Carga el .env automáticamente

# Initialize FastMCP server
mcp = FastMCP("upload")


# =========================
# 🔐 CONFIG
# =========================

MONGO_URI = os.getenv("MONGO_URI")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

DB_NAME = "sample_mflix"
COLLECTION_NAME = "Volkswagen"
VECTOR_INDEX_NAME = "vector_index"


try:
    embedding_model = SentenceTransformer(
        "all-MiniLM-L6-v2"
    )  # Modelo de embeddings local
    print("✅ Modelo de embeddings cargado correctamente")
except Exception as e:
    print(f"❌ Error al cargar el modelo de embeddings: {e}")
    sys.exit(1)

try:
    mongo_client = MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000,
        tls=True,
        tlsCAFile=certifi.where(),
    )
    db = mongo_client[DB_NAME]
    collection = db[COLLECTION_NAME]
    print("✅ Conexión a MongoDB exitosa")
except Exception as e:
    print(f"❌ Error al conectar con MongoDB: {e}")
    sys.exit(1)

try:
    groq_client = OpenAI(
        api_key=GROQ_API_KEY,
        base_url="https://api.groq.com/openai/v1",
    )
    print("✅ Cliente Groq inicializado correctamente")
except Exception as e:
    print(f"❌ Error al inicializar el cliente Groq: {e}")
    sys.exit(1)


# =========================
# 🧹 UTILS
# =========================


def clean(text):
    if not text:
        return ""
    return text.replace("\n", " ").strip()


# =========================
# 🧠 EMBEDDINGS (LOCAL)
# =========================


def get_embedding(text):
    try:
        return embedding_model.encode(text).tolist()
    except Exception as e:
        print(f"❌ Error al generar embedding: {e}")
        return None


# =========================
# 📄 EXTRAER PDF
# =========================


def extract_documents_from_pdf(path):
    documents = []

    if not os.path.exists(path):
        print(f"❌ El archivo PDF no existe: {path}")
        return documents

    try:
        with pdfplumber.open(path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                try:
                    tables = page.extract_tables()

                    for table in tables:
                        if not table or len(table) < 2:
                            continue

                        rows = table[1:]

                        for row in rows:
                            if not row or all(cell is None for cell in row):
                                continue

                            try:
                                doc = f"""
                                El concesionario {clean(row[1])} pertenece a {clean(row[0])}.
                                Está ubicado en {clean(row[2])} en {clean(row[3])}, provincia de {clean(row[4])}.
                                Teléfono: {clean(row[5])}.
                                Email: {clean(row[6])}.
                                """
                                documents.append(doc.strip())

                            except IndexError as e:
                                print(
                                    f"⚠️ Fila con columnas insuficientes en página {page_num + 1}, se omite: {e}"
                                )
                                continue

                except Exception as e:
                    print(f"⚠️ Error procesando página {page_num + 1}: {e}")
                    continue

    except Exception as e:
        print(f"❌ Error al abrir el PDF: {e}")
        return []

    print(f"📄 {len(documents)} documentos extraídos del PDF")
    return documents


@mcp.tool()
def upload_data(pdf_path: str) -> dict:
    documents = extract_documents_from_pdf(pdf_path)

    if not documents:
        print("⚠️ No hay documentos para cargar")
        return {}

    docs_to_insert = []
    total_inserted = 0
    errors = 0

    for i, doc in enumerate(documents):
        embedding = get_embedding(doc)

        if embedding is None:
            print(f"⚠️ Se omite documento {i} por fallo en embedding")
            errors += 1
            continue

        docs_to_insert.append({"_id": f"id{i}", "text": doc, "embedding": embedding})

        if len(docs_to_insert) == 50:
            try:
                collection.insert_many(docs_to_insert, ordered=False)
                total_inserted += len(docs_to_insert)
                print(f"📦 {total_inserted} documentos insertados hasta ahora...")
            except Exception as e:
                print(f"❌ Error al insertar batch en MongoDB: {e}")
            docs_to_insert = []

    if docs_to_insert:
        try:
            collection.insert_many(docs_to_insert, ordered=False)
            total_inserted += len(docs_to_insert)
        except Exception as e:
            print(f"❌ Error al insertar el último batch en MongoDB: {e}")

    print(
        f"✅ Carga finalizada: {total_inserted} insertados, {errors} omitidos por errores"
    )
    
    return {
    "inserted": total_inserted,
    "errors": errors
}


if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport="stdio")
