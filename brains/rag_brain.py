from tools.rag_coordinator import execute_rag
from core.config import load_config


class RAGBrain:

    def run(self, data):

        text = data.get("text", "")

        if len(text.split()) <= 2:
            return ""

        # Hormati config.yaml rag.max_sources (dulu di-ignore; execute_rag default 8).
        try:
            max_sources = int((load_config().get("rag", {}) or {}).get("max_sources", 8))
        except Exception:
            max_sources = 8
        return execute_rag(text, max_sources=max_sources)
