# Hướng dẫn Deploy Agent lên Vertex AI Agent Engine

## Yêu cầu

- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) đã cài đặt và đăng nhập
- Quyền truy cập vào project `learningenglish-96556`
- Python 3.11+

---

## Cấu trúc project

```
GoogleAgents/
├── agents/
│   └── greeting_agent/
│       ├── agent.py          # Định nghĩa agent (single source of truth)
│       └── __init__.py
├── cloudbuild.yaml           # Pipeline Cloud Build
├── deploy.py                 # Script deploy lên Agent Engine
├── pyproject.toml            # Package config cho uv build
└── requirements.txt          # Python dependencies cho deploy script
```

---

## Lần đầu thiết lập

### 1. Bật các API cần thiết

```bash
gcloud services enable \
  cloudbuild.googleapis.com \
  aiplatform.googleapis.com \
  artifactregistry.googleapis.com \
  --project=learningenglish-96556
```

### 2. Cấp quyền cho Cloud Build Service Account

```bash
SA="189937206574@cloudbuild.gserviceaccount.com"
PROJECT="learningenglish-96556"

# Quyền deploy lên Vertex AI Agent Engine
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$SA" \
  --role="roles/aiplatform.admin"

# Quyền tạo và ghi vào GCS staging bucket
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$SA" \
  --role="roles/storage.admin"

# Quyền tạo, push và pull Artifact Registry
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$SA" \
  --role="roles/artifactregistry.admin"
```

> Chạy một lần duy nhất.

---

## Deploy

### Trigger thủ công từ command line

```bash
gcloud builds submit . \
  --project=learningenglish-96556 \
  --config=cloudbuild.yaml \
  --substitutions="_REGION=us-central1,_AGENT_DISPLAY_NAME=greeting-agent,_STAGING_BUCKET=gs://learningenglish-96556-agent-staging"
```

> Pipeline tự động detect: nếu agent **chưa tồn tại** → tạo mới, nếu **đã tồn tại** → update.

### Tham số có thể tuỳ chỉnh

| Tham số | Mặc định | Mô tả |
|---|---|---|
| `_REGION` | `us-central1` | Region deploy agent |
| `_AGENT_DISPLAY_NAME` | `greeting-agent` | Tên hiển thị trên Vertex AI |
| `_STAGING_BUCKET` | `gs://PROJECT_ID-agent-staging` | GCS bucket chứa artifacts |
| `_AR_REPO` | `ar-agents` | Tên Artifact Registry repository |

> Version package được tự động tạo theo timestamp (`0.1.YYYYMMDDHHMMSS`) mỗi lần build.

---

## Các bước pipeline (cloudbuild.yaml)

```
Step 0: create-staging-bucket
  └── Tạo GCS bucket staging nếu chưa tồn tại

Step 1: create-ar-repo
  └── Tạo Artifact Registry Python repo 'ar-agents' nếu chưa tồn tại

Step 2: build-package  (image: ghcr.io/astral-sh/uv)
  ├── Tạo version tự động: 0.1.YYYYMMDDHHMMSS
  └── uv build → greeting_agents-<version>-py3-none-any.whl

Step 3: push-to-ar  (image: cloud-sdk + twine)
  └── twine upload wheel lên ar-agents

Step 4: download-from-ar  (image: cloud-sdk + pip)
  └── pip download greeting-agents==<version> từ ar-agents
        → lưu vào /workspace/packages/

Step 5: deploy  (image: python:3.11-slim)
  ├── pip install requirements.txt
  ├── Giải nén wheel → /workspace/agents_extracted/
  ├── deploy.py:
  │     ├── sys.path.insert(0, agents_extracted/) → import bình thường
  │     ├── pkgutil.walk_packages() đệ quy toàn bộ submodule của agents/
  │     ├── cloudpickle.register_pickle_by_value() cho từng module
  │     │     → cloudpickle serialize bằng BYTECODE (không phụ thuộc module path)
  │     │     → hỗ trợ agent phức tạp: nhiều file, relative import, nested package
  │     ├── Kiểm tra agent đã tồn tại chưa
  │     ├── Nếu chưa có → agent_engines.create()
  │     └── Nếu đã có  → agent.update()
  └── Agent Engine khởi động thành công
```

---

## Tại sao dùng register_pickle_by_value?

Vertex AI Agent Engine serialize agent bằng `cloudpickle`. Khi import từ module ngoài, cloudpickle mặc định lưu **module path reference**. Khi Agent Engine runtime cố import lại module này → `ModuleNotFoundError: No module named 'agents'` vì package không có trong `.venv` của runtime.

`cloudpickle.register_pickle_by_value(module)` bảo cloudpickle serialize object của module đó bằng **bytecode** thay vì module path — Agent Engine runtime không cần cài thêm package nào.

So với cách cũ (`exec()`):

| | `exec()` | `register_pickle_by_value` |
|---|---|---|
| Agent 1 file | ✅ | ✅ |
| Nhiều file + relative import | ❌ | ✅ |
| Nested subpackage | ❌ | ✅ |

**Luồng thực tế:**
```
AR wheel  →  giải nén  →  sys.path  →  import bình thường
                              ↓
              register_pickle_by_value (mọi submodule)
                              ↓
              cloudpickle serialize bằng bytecode  →  Agent Engine ✓
```

---

## Xem kết quả deploy

### Xem packages trong Artifact Registry

```bash
gcloud artifacts packages list \
  --repository=ar-agents \
  --location=us-central1 \
  --project=learningenglish-96556
```

### Xem các versions của package

```bash
gcloud artifacts versions list \
  --repository=ar-agents \
  --location=us-central1 \
  --package=greeting-agents \
  --project=learningenglish-96556
```

### Xem log build gần nhất

```bash
gcloud builds list --project=learningenglish-96556 --limit=5
```

### Xem log chi tiết của một build

```bash
gcloud logging read \
  'resource.type="build" AND resource.labels.build_id="<BUILD_ID>"' \
  --project=learningenglish-96556 \
  --format="value(textPayload)" \
  --limit=200
```

### Xem log runtime của agent (khi agent lỗi)

```bash
gcloud logging read \
  'resource.type="aiplatform.googleapis.com/ReasoningEngine"' \
  --project=learningenglish-96556 \
  --format="value(textPayload)" \
  --limit=50
```

---

## Thêm agent mới

1. Tạo thư mục agent mới trong `agents/`:

```
agents/
└── ten_agent_moi/
    ├── __init__.py
    └── agent.py      # Định nghĩa root_agent và các tools
```

2. Cập nhật `deploy.py`: trỏ `_agent_source` đến `agent.py` của agent mới.

3. Deploy với `_AGENT_DISPLAY_NAME` khác:

```bash
gcloud builds submit . \
  --project=learningenglish-96556 \
  --config=cloudbuild.yaml \
  --substitutions="_AGENT_DISPLAY_NAME=ten-agent-moi"
```

---

## Troubleshooting

| Lỗi | Nguyên nhân | Fix |
|---|---|---|
| `staging_bucket` required | Thiếu bucket trong `vertexai.init()` | Đảm bảo `_STAGING_BUCKET` được truyền đúng |
| `ModuleNotFoundError: No module named 'agents'` | Import trực tiếp thay vì exec() | Dùng `exec(agent.py, globals())` trong deploy.py |
| `failed to start and cannot serve traffic` | Runtime lỗi khi load agent | Xem log ReasoningEngine trong Cloud Logging |
| `Permission denied` on AR | Cloud Build SA thiếu quyền AR | Cấp lại `roles/artifactregistry.admin` |
| `Permission denied` on Vertex AI | Cloud Build SA thiếu quyền AI Platform | Cấp lại `roles/aiplatform.admin` |
| `UnsupportedConfiguration: --skip-existing` | AR không hỗ trợ flag này với twine | Bỏ `--skip-existing`, dùng timestamp version thay thế |
| `key ... is not a valid built-in substitution` | Bash-local variable dùng `$VAR` thay vì `$$VAR` | Dùng `$$VAR` trong YAML cho biến bash nội bộ |
