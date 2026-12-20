"""Launch the local Studio with the deterministic test worker plugin for browser tests."""

from __future__ import annotations

import sys
from pathlib import Path

import uvicorn

from objectloom.studio.api import create_app


def main() -> int:
    if len(sys.argv) != 4:
        return 2
    runs_root, state_root, port = sys.argv[1:4]
    plugin = Path(__file__).parent / "fake_worker_plugin.py"
    app = create_app(
        Path(runs_root),
        Path("studio/web/dist"),
        state_root=Path(state_root),
        worker_plugin=plugin,
        job_timeout_seconds=60.0,
        max_queue=4,
    )
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(port),
        log_level="warning",
        access_log=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
