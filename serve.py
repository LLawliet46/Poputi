"""Linux container entry point. The mounted volume can be owned by root."""
import os
from pathlib import Path

import uvicorn


if __name__ == "__main__":
    if os.geteuid() == 0:
        # Only the application directory, never the entire mount or a user-supplied path.
        storage = Path("/data/app")
        storage.mkdir(mode=0o700, parents=True, exist_ok=True)
        if storage.is_symlink():
            raise RuntimeError("Expected a directory at /data/app")
        os.chown(storage, 10001, 10001)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    os.umask(0o077)
    os.environ["POPUTI_CHECK"] = "0"
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8017")))
