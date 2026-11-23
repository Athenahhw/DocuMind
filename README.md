# DocuMind

**A full-stack AI document knowledge base built with FastAPI, PostgreSQL, pgvector, and Google Gemini.**

DocuMind transforms uploaded PDF documents into a searchable knowledge base.
Users can upload and manage documents, perform semantic search, and ask
natural-language questions through a Retrieval-Augmented Generation (RAG)
pipeline with supporting source passages.

This project was independently designed and developed to explore backend
development, relational database design, vector search, automated testing,
containerization, and AI integration.

## Key Features

- Upload, view, download, and delete PDF documents
- Validate PDF format and enforce a 10 MB upload limit
- Extract document text and page count using PyMuPDF
- Split extracted text into overlapping chunks
- Generate 384-dimensional embeddings using Sentence Transformers
- Store document metadata, text chunks, and vector embeddings in PostgreSQL
- Perform semantic search using pgvector and cosine distance
- Generate document-grounded answers using Google Gemini
- Display supporting source passages alongside AI-generated answers
- Run the frontend, backend, and PostgreSQL services using Docker Compose
- Test API routes, chunking logic, validation, and semantic search using Pytest

## Tech Stack

| Category | Technologies |
|---|---|
| Programming Language | Python, SQL |
| Backend | FastAPI, SQLAlchemy |
| Frontend | Streamlit |
| Database | PostgreSQL |
| Vector Search | pgvector |
| PDF Processing | PyMuPDF |
| Embeddings | Sentence Transformers (`all-MiniLM-L6-v2`) |
| Language Model | Google Gemini API |
| Testing | Pytest, FastAPI TestClient |
| Containerization | Docker, Docker Compose |
| Development Tools | Git, GitHub, Unix Command Line, VS Code |
## System Architecture

```mermaid
flowchart TD
    A[Streamlit Frontend] --> B[FastAPI Backend]
    B --> C[PDF Processing]
    C --> D[Text Chunking]
    D --> E[Sentence Transformers]
    E --> F[(PostgreSQL + pgvector)]
    A --> G[Search or Question]
    G --> B
    B --> F
    F --> H[Relevant Chunks]
    H --> I[Gemini API]
    I --> A
```

The Streamlit frontend communicates with the FastAPI backend through REST APIs.
Uploaded PDFs are processed, divided into chunks, converted into vector embeddings,
and stored in PostgreSQL. During a search or question-answering request, pgvector
retrieves relevant chunks and provides them to Gemini as grounded context.

## Application Screenshots

### Dashboard

![DocuMind dashboard](docs/screenshots/dashboard.png)

The dashboard provides an overview of uploaded documents, processed pages,
searchable text chunks, and system status.

### PDF Upload

![DocuMind PDF upload interface](docs/screenshots/upload.png)

Users can upload PDF documents for automatic validation, text extraction,
chunking, and vector embedding generation.

### Semantic Search

![DocuMind semantic search interface](docs/screenshots/semantic-search.png)

Semantic search converts a natural-language query into a vector embedding and
retrieves relevant document passages using pgvector cosine similarity.

### AI Question Answering

![DocuMind AI question answering interface](docs/screenshots/ask-ai.png)

The RAG pipeline retrieves relevant passages and provides them to Gemini as
context. Generated answers include supporting source passages for verification.

### Getting Started

### Prerequisites

Before running DocuMind, install:

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- Docker Compose
- Git
- A Google Gemini API key

### 1. Clone the repository

```bash
git clone https://github.com/Athenahhw/DocuMind.git
cd DocuMind
```

### 2. Configure environment variables

Create a local environment file from the provided template:

```bash
cp .env.example .env
```

Open `.env` and replace the example values:

```env
POSTGRES_PASSWORD=replace_with_secure_password
GEMINI_API_KEY=replace_with_your_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

`DATABASE_URL` and `DOCUMIND_API_URL` already contain defaults for running
services outside Docker. Docker Compose automatically supplies the internal
container addresses used by the backend and frontend.

> Never commit the completed `.env` file or expose a real API key.

### 3. Build and start the application

Make sure Docker Desktop is running, then execute:

```bash
docker compose up -d --build
```

Docker Compose starts three services:

- `db`: PostgreSQL 17 with pgvector
- `backend`: FastAPI application
- `frontend`: Streamlit interface

The database schema in `database/init.sql` is initialized automatically when
the PostgreSQL volume is created for the first time.

### 4. Check the running services

```bash
docker compose ps
```

All three services should display a running status. The database service should
also display a healthy status.

If a service fails to start, inspect its logs:

```bash
docker compose logs --tail=100
```

To inspect one service only:

```bash
docker compose logs --tail=100 backend
docker compose logs --tail=100 frontend
docker compose logs --tail=100 db
```

### 5. Open the application

- Streamlit frontend: <http://localhost:8501>
- FastAPI documentation: <http://localhost:8000/docs>
- Backend health check: <http://localhost:8000/health>

### 6. Stop the application

```bash
docker compose down
```

Docker volumes preserve the PostgreSQL database and uploaded documents between
ordinary restarts.

To stop the services and permanently delete the stored database and uploads:

```bash
docker compose down -v
```

> Warning: The `-v` option permanently removes locally stored application data.

## Testing

Create and activate a Python virtual environment if one is not already active:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the dependencies:

```bash
python -m pip install -r requirements.txt
```

Run the complete test suite:

```bash
python -m pytest tests/ -v
```

The current test suite contains 14 test cases covering:

- API endpoint availability and response codes
- Empty, short, long, and overlapping text chunks
- Invalid chunk sizes and overlap values
- Empty search queries and invalid result limits
- Semantic-search behavior using mocked embeddings

## How RAG Works

1. A user uploads a PDF document.
2. The backend validates the file type, signature, and size.
3. PyMuPDF extracts the text and page count.
4. The extracted text is divided into overlapping chunks.
5. Sentence Transformers converts each chunk into a 384-dimensional embedding.
6. PostgreSQL stores the document metadata, chunks, and vector embeddings.
7. A user submits a natural-language search query or question.
8. The query is converted into an embedding using the same model.
9. pgvector retrieves the most semantically relevant document chunks.
10. The retrieved passages are supplied to Gemini as document context.
11. Gemini generates an answer with references to the supporting passages.

## Database Design

DocuMind uses three primary database tables:

| Table | Purpose |
|---|---|
| `categories` | Organizes documents into optional categories |
| `documents` | Stores filenames, processing status, extracted content, and page counts |
| `document_chunks` | Stores text chunks and 384-dimensional vector embeddings |

Each document can contain multiple chunks. The foreign-key relationship uses
`ON DELETE CASCADE`, so deleting a document also removes its associated chunks.

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Check the backend service status |
| `POST` | `/documents` | Create document metadata |
| `GET` | `/documents` | List all documents |
| `POST` | `/documents/upload` | Upload and process a PDF |
| `GET` | `/documents/{document_id}` | Retrieve document metadata |
| `GET` | `/documents/{document_id}/content` | Retrieve extracted document text |
| `GET` | `/documents/{document_id}/chunks` | Retrieve document chunks |
| `GET` | `/documents/{document_id}/download` | Download an uploaded document |
| `DELETE` | `/documents/{document_id}` | Delete a document and its chunks |
| `POST` | `/search` | Perform semantic search |
| `POST` | `/ask` | Ask a document-grounded question |

FastAPI generates interactive OpenAPI documentation at:

```text
http://localhost:8000/docs
```

## Project Structure

```text
DocuMind/
├── backend/
│   ├── app/
│   │   ├── chunking.py
│   │   ├── database.py
│   │   ├── embeddings.py
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── pdf_processor.py
│   │   ├── rag.py
│   │   ├── schemas.py
│   │   └── search.py
│   ├── scripts/
│   └── requirements.txt
├── database/
│   └── init.sql
├── docs/
│   └── screenshots/
│       ├── ask-ai.png
│       ├── dashboard.png
│       ├── semantic-search.png
│       └── upload.png
├── frontend/
│   └── app.py
├── tests/
│   ├── test_api.py
│   ├── test_chunking.py
│   └── test_search.py
├── .env.example
├── .gitignore
├── compose.yaml
├── Dockerfile.backend
├── Dockerfile.frontend
├── README.md
└── requirements.txt
```

## Security and Reliability

The current implementation includes:

- Environment variables for credentials and API keys
- PDF extension and file-signature validation
- A 10 MB upload limit
- Randomized stored filenames
- Database rollback when document processing fails
- Removal of incomplete files after processing errors
- Document-grounded prompting with supporting source passages
- Instructions that treat uploaded document content as data rather than commands
- Local-only port binding for the frontend and backend containers

## Limitations

- The current version is designed primarily for local, single-user use.
- Authentication and user-specific document isolation are not implemented.
- Scanned PDFs require OCR before their contents can be processed.
- A public cloud deployment is not currently available.
- Retrieval quality has not yet been evaluated using a formal benchmark dataset.
- AI-generated answers may still contain inaccuracies.

## Future Improvements

- Add user authentication and document access control
- Support OCR for scanned PDFs
- Add hybrid keyword and vector search
- Evaluate retrieval precision and answer quality
- Add GitHub Actions for automated testing
- Support additional document formats
- Deploy the application to a public cloud platform

## Author

**Athena Wang**  
Computer Science Undergraduate

- GitHub: [@Athenahhw](https://github.com/Athenahhw)
- Repository: [DocuMind](https://github.com/Athenahhw/DocuMind)