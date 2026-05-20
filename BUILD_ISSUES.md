# Build Issues — Lịch sử lỗi và fix

Tài liệu này ghi lại các lỗi đã gặp trong quá trình xây dựng pipeline AR-based deploy, cùng nguyên nhân gốc rễ và cách khắc phục.

---

## Build `ad487a5b` — Step 5 failed (exit 1)

**Thời điểm:** Retry v6 — sau khi fix `--skip-existing` và thêm `set -e`

### Triệu chứng

```
Step #5 - "deploy": Extra packages từ AR: ['/workspace/packages/greeting_agents-0.1.20260520183442-py3-none-any.whl']
Step #5 - "deploy": Creating in-memory tarfile of extra_packages
Step #5 - "deploy": Wrote to gs://.../agent_engine/agent_engine.pkl
Step #5 - "deploy": google.api_core.exceptions.InvalidArgument: 400 The Reasoning Engine failed to be updated.
```

Runtime log của Agent Engine:

```
ModuleNotFoundError: No module named 'agents'
ERROR: Pickle load failed: Missing module. Service terminating.
```

### Nguyên nhân gốc rễ

Hai vấn đề xảy ra đồng thời:

**1. cloudpickle lưu module path thay vì bytecode**

`deploy.py` lúc này import agent từ installed package:
```python
from agents.greeting_agent.agent import root_agent
```
Vì `root_agent` đến từ một *installed module* (không phải `__main__`), cloudpickle serialize nó bằng **module path reference** (`agents.greeting_agent.agent`). Khi Agent Engine runtime load pkl, nó phải thực hiện `import agents` — nhưng module này không có sẵn.

**2. `extra_packages` không được cài vào `.venv` của runtime**

Agent Engine runtime chạy app bên trong virtualenv riêng tại `/code/.venv`. Khi SDK truyền wheel qua `extra_packages`, Agent Engine cài wheel vào **system Python**, không phải vào `.venv`:

```
/code/.venv/lib/python3.11/site-packages/  ← app chạy ở đây (KHÔNG có 'agents')
                   ↑
          system Python/site-packages/      ← extra_packages được cài ở đây
```

### Trạng thái lúc đó

`deploy.py` truyền wheel file vào `extra_packages`:
```python
extra_packages = glob.glob(f"{extra_packages_dir}/*.whl")
# → ['/workspace/packages/greeting_agents-0.1.xxx-py3-none-any.whl']
```

### Fix áp dụng ở builds sau

Chuyển sang `exec()` (xem build `eec1daef`).

---

## Build `515ad2e7` — Step 5 failed (exit 127)

**Thời điểm:** Retry v8 — sau khi thử dùng directory thay vì wheel cho `extra_packages`

### Triệu chứng

```
Step #5 - "deploy": bash: line 10: unzip: command not found
```

Exit code 127 = command not found.

### Nguyên nhân gốc rễ

Image `python:3.11-slim` là bản tối giản của Python Docker image — chỉ chứa Python runtime và pip. Các tool shell thông thường như `unzip`, `curl`, `wget`, `git` **không được cài sẵn**.

Lệnh bị lỗi trong cloudbuild.yaml:
```bash
mkdir -p /workspace/agents_extracted
cd /workspace/agents_extracted && unzip -o /workspace/packages/*.whl  # ← không có unzip
cd /workspace
```

Wheel file (`.whl`) thực chất là một ZIP archive — có thể giải nén bằng bất kỳ tool nào hiểu ZIP.

### Fix

Thay `unzip` bằng Python's built-in module `zipfile` (luôn có sẵn trong mọi Python environment):

```bash
# Trước (lỗi):
mkdir -p /workspace/agents_extracted
cd /workspace/agents_extracted && unzip -o /workspace/packages/*.whl

# Sau (fix):
python3 -c "import zipfile,glob,pathlib; \
  pathlib.Path('/workspace/agents_extracted').mkdir(parents=True,exist_ok=True); \
  [zipfile.ZipFile(w).extractall('/workspace/agents_extracted') \
   or print('Extracted:',w) for w in glob.glob('/workspace/packages/*.whl')]"
```

**Lý do chọn one-liner:** Tránh vấn đề YAML parsing — Python code nhiều dòng trong YAML block scalar gây lỗi indentation nếu không được indent đúng cách.

---

## Build `eec1daef` — Step 5 failed (exit 1)

**Thời điểm:** Retry v9 — sau khi fix `unzip → zipfile`

### Triệu chứng

```
Step #5 - "deploy": Extracted: /workspace/packages/greeting_agents-0.1.20260520184945-py3-none-any.whl
Step #5 - "deploy": Extra packages từ AR (extracted): ['/workspace/agents_extracted/agents']
Step #5 - "deploy": Creating in-memory tarfile of extra_packages
Step #5 - "deploy": google.api_core.exceptions.InvalidArgument: 400 The Reasoning Engine failed to be updated.
```

Runtime log:
```
ModuleNotFoundError: No module named 'agents'
ERROR: Pickle load failed: Missing module. Service terminating.
```

### Nguyên nhân gốc rễ

Lần này đã chuyển từ wheel sang directory cho `extra_packages`:
```python
extra_packages = ["/workspace/agents_extracted/agents"]
```

Nhưng kết quả vẫn giống `ad487a5b` — `No module named 'agents'`. Nguyên nhân:

**extra_packages (dù là wheel hay directory) không bao giờ được cài vào `.venv` của Agent Engine runtime.**

Vertex AI Agent Engine dùng venv riêng (`/code/.venv`) để chạy app. Dù SDK có upload `dependencies.tar.gz` lên GCS và Agent Engine có extract ra, quá trình cài package xảy ra ngoài `.venv` — app không thấy module.

Đây là limitation của cơ chế `extra_packages` trong Vertex AI Agent Engine SDK (confirmed qua runtime traceback):
```
File "/code/.venv/lib/python3.11/site-packages/uvicorn/..."
    ↑ app chạy trong .venv
...
ModuleNotFoundError: No module named 'agents'
    ↑ agents không có trong .venv
```

### Fix

Bỏ hoàn toàn `extra_packages`. Thay vì import module (cloudpickle lưu module path), dùng `exec()` để chạy code agent trực tiếp trong `__main__` scope (cloudpickle lưu bytecode):

**`deploy.py` trước:**
```python
from agents.greeting_agent.agent import root_agent
# cloudpickle → "import agents.greeting_agent.agent" → runtime fail
```

**`deploy.py` sau:**
```python
_agent_source = os.path.join(
    os.environ.get("AGENTS_EXTRACTED_DIR", "agents"),
    "greeting_agent", "agent.py"
)
with open(_agent_source) as _f:
    exec(_f.read(), globals())
# cloudpickle → bytecode của greet_user + Agent object → runtime OK
```

**Tại sao `exec()` giải quyết được vấn đề:**

| Cách | cloudpickle lưu gì | Runtime cần gì |
|---|---|---|
| `import root_agent` | Module path `agents.greeting_agent.agent` | `import agents` → fail |
| `exec(agent.py)` | Bytecode của function/class trong `__main__` | Không cần import gì thêm → OK |

**`cloudbuild.yaml` sau:** Bỏ `extra_packages`, chỉ dùng extract để đọc file:
```bash
# Extract wheel từ AR để lấy agent.py
python3 -c "import zipfile,glob,pathlib; ..."

# deploy.py tự đọc agent.py qua AGENTS_EXTRACTED_DIR
python deploy.py
```

---

## Tổng kết

| Build | Step lỗi | Exit code | Lỗi | Fix |
|---|---|---|---|---|
| `ad487a5b` | Step 5 Agent Engine runtime | 1 | `No module named 'agents'` — wheel trong `extra_packages` không vào `.venv` | Chuyển sang `exec()` |
| `515ad2e7` | Step 5 bash | 127 | `unzip: command not found` — `python:3.11-slim` không có `unzip` | Dùng `python3 -c "import zipfile..."` |
| `eec1daef` | Step 5 Agent Engine runtime | 1 | `No module named 'agents'` — directory trong `extra_packages` cũng không vào `.venv` | Xác nhận root cause, apply `exec()` fix |

**Build thành công:** `424ee6bd` — STATUS: SUCCESS (6m36s)
