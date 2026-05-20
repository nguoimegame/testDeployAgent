"""Deploy agent package (tải từ AR) lên Vertex AI Agent Engine.

Cách hoạt động:
1. Wheel agent đã được tải về từ Artifact Registry và extract vào
   AGENTS_EXTRACTED_DIR (thư mục chứa package `agents/`).
2. Thêm AGENTS_EXTRACTED_DIR vào sys.path → import bình thường.
3. Dùng cloudpickle.register_pickle_by_value() cho mọi submodule của `agents`
   để cloudpickle serialize bằng BYTECODE thay vì module reference.
   → Agent Engine runtime không cần cài lại package `agents` (vốn không
   nằm trong `.venv` của runtime).

Cách này cho phép agent có cấu trúc phức tạp: nhiều file, relative import,
nested subpackage — tất cả đều hoạt động khi deploy.
"""

import importlib
import os
import pkgutil
import sys

import cloudpickle
import vertexai
from vertexai import agent_engines
from vertexai.preview.reasoning_engines import AdkApp


def _load_agents_package():
    """Load agent code từ wheel đã extract và đăng ký pickle-by-value.

    Trả về module `agents` đã import.
    """
    extracted_dir = os.environ.get("AGENTS_EXTRACTED_DIR", "/workspace/agents_extracted")
    if extracted_dir not in sys.path:
        sys.path.insert(0, extracted_dir)

    agents_pkg = importlib.import_module("agents")

    # Đăng ký toàn bộ cây submodule để cloudpickle serialize by VALUE.
    cloudpickle.register_pickle_by_value(agents_pkg)
    for _finder, name, _ispkg in pkgutil.walk_packages(
        agents_pkg.__path__, prefix="agents."
    ):
        try:
            mod = importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001
            print(f"Bỏ qua submodule {name}: {exc}")
            continue
        cloudpickle.register_pickle_by_value(mod)
        print(f"Đã đăng ký pickle-by-value: {name}")

    return agents_pkg


def get_existing_agent(display_name: str):
    for agent in agent_engines.list():
        if agent.display_name == display_name:
            return agent
    return None


def main():
    project_id = os.environ["PROJECT_ID"]
    region = os.environ.get("REGION", "us-central1")
    display_name = os.environ.get("AGENT_DISPLAY_NAME", "greeting-agent")
    agent_module = os.environ.get("AGENT_MODULE", "agents.greeting_agent.agent")
    agent_attr = os.environ.get("AGENT_ATTR", "root_agent")
    staging_bucket = os.environ.get("STAGING_BUCKET", f"gs://{project_id}-agent-staging")

    vertexai.init(project=project_id, location=region, staging_bucket=staging_bucket)

    _load_agents_package()

    module = importlib.import_module(agent_module)
    root_agent = getattr(module, agent_attr)

    adk_app = AdkApp(agent=root_agent, enable_tracing=True)

    requirements = [
        "google-adk>=1.0.0",
        "google-cloud-aiplatform[adk,agent_engines]>=1.88.0",
    ]

    existing = get_existing_agent(display_name)

    if existing:
        print(f"Cập nhật agent hiện có: {existing.resource_name}")
        existing.update(
            agent_engine=adk_app,
            requirements=requirements,
        )
        result = existing
        print("Cập nhật thành công.")
    else:
        print(f"Tạo mới agent: {display_name}")
        result = agent_engines.create(
            agent_engine=adk_app,
            requirements=requirements,
            display_name=display_name,
            description="Agent chào hỏi và trả lời lời chào của người dùng bằng tiếng Việt.",
        )
        print("Tạo mới thành công.")

    print(f"Resource name: {result.resource_name}")


if __name__ == "__main__":
    main()
