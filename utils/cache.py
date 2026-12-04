"""Cache disque de résultats d'analyse (JSON uniquement — jamais de pickle)."""
import hashlib
import json
import os
import tempfile
from datetime import datetime, timedelta
from typing import Any, Optional


class PDFCache:
    def __init__(self, cache_dir: str = None, max_age_hours: int = 24):
        self.cache_dir = cache_dir or os.path.join(tempfile.gettempdir(), "umbrella_cache")
        self.max_age = timedelta(hours=max_age_hours)
        os.makedirs(self.cache_dir, exist_ok=True)

    def _key(self, file_path: str, operation: str, params: dict = None) -> str:
        content = f"{file_path}:{os.path.getmtime(file_path)}:{operation}"
        if params:
            content += f":{sorted(params.items())}"
        return hashlib.sha256(content.encode()).hexdigest()

    def _file(self, file_path, operation, params) -> str:
        return os.path.join(self.cache_dir, f"{self._key(file_path, operation, params)}.json")

    def get(self, file_path: str, operation: str, params: dict = None) -> Optional[Any]:
        cache_file = self._file(file_path, operation, params)
        if not os.path.exists(cache_file):
            return None
        if datetime.now() - datetime.fromtimestamp(os.path.getmtime(cache_file)) >= self.max_age:
            return None
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def set(self, file_path: str, operation: str, result: Any, params: dict = None):
        try:
            with open(self._file(file_path, operation, params), "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, default=str)
        except (OSError, TypeError, ValueError) as e:
            print(f"⚠️ Erreur cache: {e}")

    def clear(self):
        for f in os.listdir(self.cache_dir):
            if f.endswith(".json"):
                os.remove(os.path.join(self.cache_dir, f))

    def get_stats(self) -> dict:
        files = [f for f in os.listdir(self.cache_dir) if f.endswith(".json")]
        total = sum(os.path.getsize(os.path.join(self.cache_dir, f)) for f in files)
        return {"total_files": len(files), "total_size_mb": round(total / (1024 * 1024), 2),
                "cache_dir": self.cache_dir}


pdf_cache = PDFCache()
