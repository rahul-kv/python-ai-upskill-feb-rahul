# Advanced Features — File Upload, Celery & OpenAI Integration

## The Big Picture — What Problem Are We Solving?

Your users have lab report PDFs. Instead of making them manually type in every number
(Hb, TSH, glucose, cholesterol), you let them **upload the PDF** and the system
**automatically extracts** the health metrics using AI and saves them as records.

But here's the challenge: calling OpenAI to analyze a PDF takes several seconds.
You can't make the user stare at a loading spinner while that happens. So you use
**Celery** to process the file in the **background** — the user gets an instant
"File accepted" response, and the actual processing happens behind the scenes.

```
User uploads PDF
       │
       ▼
   [FastAPI API]  ──  Reads file, hashes it, extracts text, sends task to Celery
       │              Returns immediately: "File accepted"
       │
       ▼
   [Redis]  ──  Acts as the message queue (holds the task until a worker picks it up)
       │
       ▼
   [Celery Worker]  ──  Picks up task, sends text to OpenAI, parses response,
                        saves UploadedFile + Record entries to PostgreSQL
```

---

## 1. File Upload (FastAPI)

**File:** `app/routes/upload.py`

### How does a browser send a file?

When you submit a file from the browser, it can't be sent as JSON. Instead, it uses
a format called **multipart/form-data**. Think of it like a postal package — the file
bytes are packed into the HTTP request body along with metadata (filename, content type).

In the frontend (`ui/home.html`), the upload works like this:

```javascript
const formData = new FormData();
formData.append("file", fileInput.files[0]);

const res = await fetch(`${API}/files/upload`, {
  method: "POST",
  headers: { Authorization: `Bearer ${token}` },
  body: formData,
});
```

Key things to notice:
- `FormData` is used instead of `JSON.stringify` — this is how browsers package files
- `formData.append("file", fileInput.files[0])` — the key `"file"` must match the
  parameter name in FastAPI
- No `"Content-Type": "application/json"` header — the browser automatically sets
  `Content-Type: multipart/form-data` when you send FormData

### How does FastAPI receive it?

```python
@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
```

- `UploadFile` — FastAPI's special type for handling file uploads. It gives you the
  file as a stream you can read.
- `File(...)` — The `...` means "required". This tells FastAPI this parameter comes
  from the form data, not the JSON body.
- The parameter name `file` matches the `formData.append("file", ...)` key from the
  frontend.
- `python-multipart` package (in requirements.txt) is what enables FastAPI to parse
  multipart form data.

The function is `async` because reading the file (`await file.read()`) is an I/O
operation. The `await` lets the server handle other requests while waiting for the
file bytes to be read.

### What happens after receiving the file?

**Step 1: Read the file into memory**

```python
content = await file.read()
```

This reads the entire PDF file as raw bytes (e.g., `b'%PDF-1.4...'`).
The result is a Python `bytes` object.

**Step 2: Hash for deduplication**

```python
file_hash = hash_file(content)
```

Which calls (`app/utils/hash.py`):

```python
import hashlib

def hash_file(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()
```

`hashlib.sha256()` takes the file bytes and produces a fixed-length fingerprint — a
64-character hex string like `"5cfd0e771..."`. The critical property of SHA-256 is:
**the same file always produces the same hash, and different files produce different
hashes**. So if a user uploads the same PDF twice, both uploads produce the identical
hash.

**Step 3: Check if this file was already uploaded**

```python
exists = db.query(UploadedFile).filter_by(hash=file_hash, user_id=current_user.id).first()
if exists:
    raise HTTPException(status_code=400, detail="File already uploaded")
```

This queries the `uploaded_files` table: "Is there already a row with this hash for
this user?" If yes, reject the upload. This prevents wasting OpenAI API calls (which
cost money) on duplicate files.

**Step 4: Extract text from the PDF**

```python
text_to_process = extract_text_from_pdf(content)[:4000]
```

Which calls (`app/utils/pdf.py`):

```python
from PyPDF2 import PdfReader
import io

def extract_text_from_pdf(contents: bytes) -> str:
    reader = PdfReader(io.BytesIO(contents))
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    return text.strip()
```

- `io.BytesIO(contents)` — `PdfReader` expects a file-like object (something with
  `.read()`), not raw bytes. `BytesIO` wraps the bytes to look like a file.
- `PdfReader` — From the `PyPDF2` library. It parses the PDF structure and lets you
  access individual pages.
- `page.extract_text()` — Pulls the visible text from each page. Returns `None` if a
  page is image-only (like a scanned document), hence the `or ""` fallback.
- `[:4000]` — Truncates to 4000 characters. OpenAI models have token limits, and your
  prompt + report text needs to fit. 4000 chars is a safe limit for this use case.

**Step 5: Send to Celery and return immediately**

```python
process_uploaded_file.delay(file_hash, text_to_process, str(current_user.id))

return {"message": "File accepted. Processing will run in background."}
```

`.delay()` is the key — it doesn't **call** the function. It sends a **message** to
Redis saying "please run this function with these arguments". The API returns
immediately without waiting for OpenAI. This is where Celery comes in.

---

## 2. Celery (Background Task Processing)

**File:** `app/tasks/process_file.py`

### What is Celery and why do you need it?

Imagine a restaurant. The **waiter** (FastAPI) takes your order and brings it to the
**kitchen** (Celery worker). The waiter doesn't cook the food — they go back to serve
other customers. The kitchen cooks in the background and rings a bell when it's done.

Without Celery, the waiter would have to stand in the kitchen waiting for the food to
cook, unable to serve anyone else. In code terms: your FastAPI endpoint would block for
5-10 seconds while OpenAI processes the text, and during that time it can't handle
other requests efficiently.

### The three components

#### a) Redis — The message broker (the order ticket system)

```python
celery_app = Celery(
    "worker",
    broker=os.getenv("REDIS_URL", "redis://localhost:6379/0")
)
```

Redis is an in-memory data store that acts as the **message queue** between FastAPI
and the Celery worker. When FastAPI calls `.delay()`, it puts a message into Redis.
The Celery worker continuously watches Redis for new messages.

Think of Redis as a bulletin board: FastAPI pins a note ("process this file"), and the
worker checks the board, takes the note, and does the work.

In `docker-compose.yml`:

```yaml
redis:
  image: redis
  ports:
    - 6379:6379
```

This runs Redis as a Docker container on port 6379.

#### b) The task definition — What work to do

```python
@celery_app.task
def process_uploaded_file(file_hash: str, content: str, user_id: str):
```

`@celery_app.task` is a decorator that registers this function with Celery. It
transforms a regular Python function into something that can be:
- Called normally: `process_uploaded_file("abc", "text", "user1")` — runs immediately
  in the current process
- Called asynchronously: `process_uploaded_file.delay("abc", "text", "user1")` — sends
  a message to Redis, runs later in a worker

Important constraint: **the arguments must be serializable** (strings, numbers, lists,
dicts). You can't pass a SQLAlchemy database session or a file object through Redis.
That's why:
- We pass `file_hash` (string) instead of the file bytes
- We pass `content` (the extracted text string) instead of the PDF
- We pass `str(current_user.id)` — converting the UUID to a string

#### c) The worker — The separate process that does the work

The worker is started with:

```bash
celery -A app.tasks.process_file:celery_app worker --loglevel=info
```

Breaking this down:
- `celery` — The Celery command-line tool
- `-A app.tasks.process_file:celery_app` — "Find the Celery app object named
  `celery_app` in the module `app.tasks.process_file`"
- `worker` — "Run as a worker" (listen for tasks and execute them)
- `--loglevel=info` — Show informational log messages

The worker runs as a **completely separate process** from your FastAPI server. It has
its own Python runtime, its own database connections, its own everything. It just
happens to run the same code. That's why on line 22, the task creates its own database
session:

```python
db = SessionLocal()
```

It can't use FastAPI's `get_db()` dependency — it's not inside a FastAPI request. It
must create and manage its own session.

In Docker, the worker runs as its own container:

```yaml
worker:
  image: python:3.10
  container_name: health-worker
  command: sh -c "pip install -r requirements.txt && celery -A app.tasks.process_file:celery_app worker --loglevel=info"
  working_dir: /app
  volumes:
    - .:/app
  depends_on:
    - redis
    - db
  env_file:
    - docker.env
```

- `depends_on: redis, db` — Docker starts Redis and Postgres before starting the worker
- `volumes: .:/app` — Mounts your project code into the container so the worker can
  import your modules
- `env_file: docker.env` — Gives the worker access to database credentials and API keys

### What happens when .delay() is called?

Here's the exact sequence:

1. **FastAPI** calls `process_uploaded_file.delay(file_hash, text, user_id)`
2. Celery **serializes** the arguments to JSON:
   `{"args": ["5cfd0e...", "City Health...", "d9b67..."], ...}`
3. This JSON message is pushed into a **Redis queue**
4. FastAPI **returns** `{"message": "File accepted..."}` to the user — the request is done
5. The Celery worker is polling Redis. It **picks up** the message
6. The worker **deserializes** the arguments and calls
   `process_uploaded_file("5cfd0e...", "City Health...", "d9b67...")`
7. The function runs (OpenAI call, database saves)
8. Worker logs "Task succeeded"

---

## 3. OpenAI Integration (AI-Powered Data Extraction)

**File:** `app/tasks/process_file.py` (lines 11, 27-50)

### Setting up the client

```python
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
```

This creates an OpenAI API client. `os.getenv("OPENAI_API_KEY")` reads your API key
from the environment. The client is created at module level (when the file is first
imported) so it's reused across all task executions rather than creating a new one each
time.

### Prompt engineering — Telling the AI what to do

```python
prompt = (
    "Extract the following metrics from the lab report content below:\n"
    "- Date (format: YYYY-MM-DD)\n"
    "- Hemoglobin (Hb) in g/dL\n"
    "- TSH in μIU/mL\n"
    "- Glucose in mg/dL\n"
    "- Cholesterol in mg/dL\n"
    "Return them as valid JSON — an array of objects like this:\n"
    "[{\"date\": \"YYYY-MM-DD\", \"hb\": 13.5, \"tsh\": 2.4, \"glucose\": 110, \"cholesterol\": 180}]\n"
    "Do NOT return percentages or any other units. Use standard units only.\n\n"
    f"Report:\n{content}"
)
```

This is called **prompt engineering** — writing precise instructions for the AI.
Key design choices:

- **Specifies exact metrics** — Tells the model which 4 values to look for
- **Specifies exact units** — "g/dL", "μIU/mL", "mg/dL" — prevents the model from
  returning values in the wrong units
- **Specifies exact output format** — Shows a JSON example so the response can be
  machine-parsed
- **Says "Do NOT return percentages"** — Prevents common AI mistakes
- **Appends the actual report text** at the end with `f"Report:\n{content}"`

The prompt is essentially: "Here's the raw text from a lab report. Find these 4
numbers and give them back as structured JSON."

### Calling the API

```python
response = client.chat.completions.create(
    model="gpt-4o",
    messages=[{"role": "user", "content": prompt}],
    max_tokens=500
)
```

- `client.chat.completions.create()` — Makes an HTTP request to OpenAI's API
- `model="gpt-4o"` — Uses GPT-4o, which is good at structured data extraction
- `messages=[{"role": "user", "content": prompt}]` — The Chat API expects a list of
  messages. `"role": "user"` means this is a user message (as opposed to a system or
  assistant message)
- `max_tokens=500` — Limits the response length. Since we're expecting a small JSON
  array, 500 tokens is plenty. This also controls cost — you pay per token

### Parsing the response

```python
raw = response.choices[0].message.content.strip()
if raw.startswith("```json"):
    raw = raw.strip("```json").strip("```").strip()

records = json.loads(raw)
```

- `response.choices[0].message.content` — The API returns a `response` object.
  `.choices` is a list of possible completions (usually just one).
  `.message.content` is the actual text the model generated.
- The `if raw.startswith("```json")` check handles a quirk: GPT often wraps JSON in
  markdown code fences. We strip those away to get clean JSON.
- `json.loads(raw)` — Parses the JSON string into a Python list of dictionaries.

For the sample lab report, this would produce:

```python
[{"date": "2026-02-21", "hb": 14.2, "tsh": 3.1, "glucose": 105, "cholesterol": 195}]
```

### Saving to the database

```python
# Save the file entry
file = UploadedFile(user_id=user_id, hash=file_hash)
db.add(file)
db.commit()
db.refresh(file)

# Save individual metric records
for rec in records:
    for metric in ["hb", "tsh", "glucose", "cholesterol"]:
        value = rec.get(metric)
        if value is not None:
            record = Record(
                date=datetime.fromisoformat(rec["date"]).date(),
                metric=metric,
                value=float(value),
                user_id=user_id,
                file_id=file.id
            )
            db.add(record)

db.commit()
```

**First**, it saves the `UploadedFile` entry — this records that this file (identified
by its hash) was uploaded by this user. The `db.commit()` + `db.refresh(file)` ensures
the file gets its auto-generated `id`, which is needed next.

**Then**, it loops through the AI's parsed output. For each metric
(`hb`, `tsh`, `glucose`, `cholesterol`):
- `rec.get(metric)` — Gets the value, or `None` if that metric wasn't found
- `if value is not None` — Only saves metrics that actually exist in the report
- Creates a `Record` with `file_id=file.id` — Links this record back to the uploaded
  file

So from one PDF upload, you get **4 separate Record entries** (one per metric), all
linked to the same `UploadedFile`.

**Finally**, `db.close()` in the `finally` block ensures the database connection is
always closed, even if an error occurs.

### Error handling

```python
except Exception:
    logger.exception("❌ Error while processing file")
finally:
    db.close()
```

If anything fails (OpenAI is down, JSON parsing fails, database error), the exception
is caught and logged. The task doesn't crash the worker — it just logs the error and
moves on. This is important because the worker needs to stay alive to process future
tasks.

---

## The Database Model That Ties It Together

```python
class UploadedFile(Base):
    __tablename__ = "uploaded_files"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    hash = Column(String, unique=True, nullable=False)
    uploaded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="files")
    records = relationship("Record", back_populates="file")
```

And `Record` has a `file_id` foreign key:

```python
file_id = Column(String, ForeignKey("uploaded_files.id"), nullable=True)
file = relationship("UploadedFile", back_populates="records")
```

`file_id` is `nullable=True` because records can be created in two ways:
1. **Manual entry** (from the "Add Record" form) — no file involved, `file_id` is `None`
2. **From a PDF upload** (via Celery) — `file_id` points to the `UploadedFile` that
   generated it

---

## Summary — The Complete Flow

```
1. User clicks "Upload Report" → selects PDF → clicks "Upload"

2. Browser sends POST /files/upload with the PDF as FormData

3. FastAPI endpoint (upload.py):
   a. Reads the PDF bytes                          → content = await file.read()
   b. Computes SHA-256 hash                         → "5cfd0e771..."
   c. Checks DB: already uploaded?                  → No → continue
   d. Extracts text using PyPDF2                    → "City Health Diagnostics..."
   e. Sends task to Redis via .delay()              → message queued
   f. Returns immediately                           → {"message": "File accepted..."}

4. Celery Worker (process_file.py) — runs in a SEPARATE PROCESS:
   a. Picks up task from Redis
   b. Sends extracted text to OpenAI GPT-4o
   c. Gets back structured JSON                     → [{"hb": 14.2, "tsh": 3.1, ...}]
   d. Saves UploadedFile row to DB
   e. Saves 4 Record rows (hb, tsh, glucose, cholesterol) to DB
   f. Logs success

5. User refreshes the records page → sees the 4 extracted metrics in the table
```

The beauty of this architecture is that step 3f happens in under a second (the user
isn't waiting), while step 4 can take 5-10 seconds in the background.
