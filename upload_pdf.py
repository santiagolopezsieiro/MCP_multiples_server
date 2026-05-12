import os
import sys

sys.stderr = open(os.devnull, "w")

# os.environ["TRANSFORMERS_OFFLINE"] = "1"

from mcp.server.fastmcp import FastMCP
import pdfplumber
from dotenv import load_dotenv
import certifi


_log_file = None
try:
    _log_file = open("upload_pdf_debug.log", "a", encoding="utf-8")
except Exception:
    pass

# Esta funcion sirve para loggear mensajes de debug en un archivo, evitando que se mezclen con la comunicación JSON-RPC por stdout.
def log(msg):
    try:
        if _log_file:
            _log_file.write(f"{msg}\n")
            _log_file.flush()
    except Exception:
        pass


load_dotenv()

mcp = FastMCP("upload")

# =========================
# 🔐 CONFIG
# =========================
MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = "sample_mflix"
COLLECTION_NAME = "MT535"

# Variables globales, se inicializan lazy
_embedding_model = None
_collection = None


def get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer

        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
        log("✅ Modelo de embeddings cargado")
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
        log("✅ Conexión a MongoDB exitosa")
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
        log("⏳ get_embedding: obteniendo modelo...")
        model = get_embedding_model()
        log("⏳ get_embedding: encodeando...")
        emb = model.encode(text)
        log("⏳ get_embedding: convirtiendo a lista...")
        return emb.tolist()
    except Exception as e:
        log(f"❌ Error al generar embedding: {e}")
        return None


# =========================
# 📄 EXTRAER PDF (TABLA y se convierte a texto)
# =========================
def extract_documents_from_pdf(path):
    documents = []

    if not os.path.exists(path):
        log(f"❌ El archivo PDF no existe: {path}")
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
                                log(
                                    f"⚠️ Fila con columnas insuficientes en página {page_num + 1}: {e}"
                                )
                except Exception as e:
                    log(f"⚠️ Error procesando página {page_num + 1}: {e}")
    except Exception as e:
        log(f"❌ Error al abrir el PDF: {e}")
        return []

    log(f"📄 {len(documents)} documentos extraídos del PDF")
    return documents


def extract_documents(path):
    documents = []

    if not os.path.exists(path):
        log(f"❌ El archivo PDF no existe: {path}")
        return documents

    try:
        with pdfplumber.open(path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                try:
                    text = clean(page.extract_text())
                    if text:
                        documents.append(text)
                except Exception as e:
                    log(f"⚠️ Error procesando página {page_num + 1}: {e}")
    except Exception as e:
        log(f"❌ Error al abrir el PDF: {e}")
        return []

    log(f"📄 {len(documents)} documentos extraídos del PDF")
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
    try:
        if fromTable:
            documents = extract_documents_from_pdf(pdf_path)
        else:
            documents = extract_documents(pdf_path)
        if not documents:
            return {
                "inserted": 0,
                "errors": 0,
                "message": "No hay documentos para cargar",
            }

        collection = get_collection()
        docs_to_insert = []
        total_inserted = 0
        errors = 0

        log(f"⏳ Iniciando loop de embeddings ({len(documents)} docs)...")
        for i, doc in enumerate(documents):
            embedding = get_embedding(doc)
            if embedding is None:
                errors += 1
                continue
            docs_to_insert.append(
                {"_id": f"id{i}", "text": doc, "embedding": embedding}
            )

            if len(docs_to_insert) == 50:
                log(f"⏳ Insertando batch de 50...")
                try:
                    collection.insert_many(docs_to_insert, ordered=False)
                    total_inserted += len(docs_to_insert)
                    log(f"✅ Batch insertado OK")
                except Exception as e:
                    log(f"❌ Error al insertar batch: {e}")
                docs_to_insert = []

        if docs_to_insert:
            log(f"⏳ Insertando batch final de {len(docs_to_insert)}...")
            try:
                collection.insert_many(docs_to_insert, ordered=False)
                total_inserted += len(docs_to_insert)
                log(f"✅ Batch final insertado OK")
            except Exception as e:
                log(f"❌ Error al insertar último batch: {e}")

        return {"inserted": total_inserted, "errors": errors}
    except Exception as e:
        log(f"❌ Error en upload_data: {e}")
        return {"inserted": 0, "errors": 0, "message": f"Error interno: {e}"}


# =========================
# 🚀 MAIN - Manual stdio loop (evita bug de asyncio+ProactorEventLoop en Windows)
# =========================
if __name__ == "__main__":
    import json

    TOOL_NAME = "upload_data"
    TOOL_DESC = upload_data.__doc__
    TOOL_SCHEMA = {
        "type": "object",
        "properties": {
            "pdf_path": {"title": "Pdf Path", "type": "string"},
            "fromTable": {"title": "Fromtable", "type": "boolean"},
        },
        "required": ["pdf_path", "fromTable"],
    }

    initialized = False

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue

        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue

        msg_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params", {})

        if method == "initialize":
            initialized = True
            resp = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "experimental": {},
                        "prompts": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "tools": {"listChanged": False},
                    },
                    "serverInfo": {"name": "upload", "version": "1.0"},
                },
            }

        elif method == "notifications/initialized":
            continue

        elif method == "notifications/cancelled":
            continue

        elif method == "tools/list":
            if not initialized:
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32000, "message": "Server not initialized"},
                }
            else:
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "tools": [
                            {
                                "name": TOOL_NAME,
                                "description": TOOL_DESC,
                                "inputSchema": TOOL_SCHEMA,
                            }
                        ]
                    },
                }

        elif method == "tools/call":
            if not initialized:
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32000, "message": "Server not initialized"},
                }
            else:
                try:
                    name = params.get("name", "")
                    args = params.get("arguments", {})
                    if name == TOOL_NAME:
                        result = upload_data(
                            args.get("pdf_path", ""),
                            args.get("fromTable", False),
                        )
                        resp = {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": {
                                "content": [
                                    {"type": "text", "text": json.dumps(result)}
                                ]
                            },
                        }
                    else:
                        resp = {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "error": {
                                "code": -32601,
                                "message": f"Unknown tool: {name}",
                            },
                        }
                except Exception as e:
                    log(f"❌ Error en tools/call: {e}")
                    resp = {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {"code": -32603, "message": str(e)},
                    }

        else:
            resp = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }

        try:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
        except Exception:
            break
