Here is a complete list of all available tools you can use:

---

## 🗄️ MongoDB Connection
| Tool | Description |
|------|-------------|
| `connect` | Connect to a MongoDB instance using a connection string |
| `atlas-local-connect-deployment` | Connect to a MongoDB Atlas Local deployment |

---

## 🏗️ Atlas Local Deployments
| Tool | Description |
|------|-------------|
| `atlas-local-create-deployment` | Create a new MongoDB Atlas local deployment |
| `atlas-local-delete-deployment` | Delete a MongoDB Atlas local deployment |
| `atlas-local-list-deployments` | List all MongoDB Atlas local deployments |

---

## 🗃️ Database & Collection Management
| Tool | Description |
|------|-------------|
| `list-databases` | List all databases in the connected MongoDB instance |
| `drop-database` | Drop a database and delete its associated data files |
| `db-stats` | Get statistics for a single database |
| `list-collections` | List all collections in a given database |
| `create-collection` | Create a new collection in a database |
| `drop-collection` | Drop a collection and all its associated indexes |
| `rename-collection` | Rename a collection in a MongoDB database |
| `collection-schema` | Describe the schema for a collection (sample-based) |
| `collection-storage-size` | Get the storage size of a collection |

---

## 📄 Document Operations
| Tool | Description |
|------|-------------|
| `find` | Run a find query against a MongoDB collection |
| `count` | Count documents in a collection with an optional filter |
| `insert-many` | Insert multiple documents into a collection |
| `update-many` | Update all documents matching a filter |
| `delete-many` | Remove all documents matching a filter |
| `export` | Export query or aggregation results in EJSON format |

---

## 🔍 Indexing & Search
| Tool | Description |
|------|-------------|
| `create-index` | Create a classic, vector search, or Atlas Search index |
| `drop-index` | Drop an index from a collection |
| `collection-indexes` | Describe all indexes for a collection |
| `aggregate` | Run an aggregation pipeline (supports `$vectorSearch`) |
| `explain` | Get query execution statistics for a find or aggregation |

---

## 📦 Data Upload & AI
| Tool | Description |
|------|-------------|
| `upload_data` | Process a PDF and index it in MongoDB with vector embeddings for semantic search |

---

## 📚 Knowledge Base
| Tool | Description |
|------|-------------|
| `list-knowledge-sources` | List available data sources in the MongoDB knowledge base |
| `search-knowledge` | Search MongoDB documentation, expert guidance, and resources |

---

## 🪵 Logs
| Tool | Description |
|------|-------------|
| `mongodb-logs` | Retrieve the most recent MongoDB log events |

---