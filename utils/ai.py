"""IA : résumé, mots-clés, chat avec le PDF (RAG simple). DeepSeek si clé présente, sinon mode hors ligne."""
import math
import re
from collections import Counter
from typing import Dict, List, Optional

from app.config import settings

STOPWORDS = set("""le la les un une des du de d l et ou à au aux en dans par pour sur avec sans sous ce cet cette ces
son sa ses leur leurs nous vous ils elles je tu il elle on qui que quoi dont où est sont été être a ont avoir
the a an and or of to in on for with by from is are was were be been this that these those it its as at not
mais donc car ni plus moins très aussi comme si se ne pas y""".split())

SYSTEM_PROMPT = ("Vous êtes un assistant expert en analyse de documents PDF. Répondez dans la langue de "
                 "l'utilisateur, de façon claire et concise. Appuyez-vous uniquement sur le document fourni.")


def _words(text: str) -> List[str]:
    return [w for w in re.findall(r"[A-Za-zÀ-ÿ0-9']{3,}", text.lower()) if w not in STOPWORDS]


def top_keywords(text: str, n: int = 10) -> List[str]:
    return [w for w, _ in Counter(_words(text)).most_common(n)]


def extractive_summary(text: str, n_sentences: int = 5) -> str:
    """Résumé extractif hors ligne : phrases les mieux notées selon la fréquence des termes."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n{2,}", text) if len(s.strip()) > 40]
    if len(sentences) <= n_sentences:
        return " ".join(sentences) or text[:600]
    freq = Counter(_words(text))
    scored = []
    for i, s in enumerate(sentences):
        ws = _words(s)
        score = sum(freq[w] for w in ws) / (len(ws) ** 0.5 + 1)
        scored.append((score, i, s))
    best = sorted(sorted(scored, reverse=True)[:n_sentences], key=lambda t: t[1])
    return " ".join(s for _, _, s in best)


def chunk_text(text: str, size: int = 900, overlap: int = 120) -> List[str]:
    text = re.sub(r"\s+", " ", text).strip()
    chunks, i = [], 0
    while i < len(text):
        chunks.append(text[i:i + size])
        i += size - overlap
    return chunks


def top_chunks(question: str, text: str, k: int = 4) -> List[str]:
    """Récupération simple (TF-IDF léger) des passages les plus pertinents."""
    chunks = chunk_text(text)
    if not chunks:
        return []
    q = set(_words(question))
    df = Counter(w for c in chunks for w in set(_words(c)))
    n = len(chunks)
    scored = []
    for c in chunks:
        cw = Counter(_words(c))
        score = sum(cw[w] * math.log(1 + n / (1 + df[w])) for w in q if w in cw)
        scored.append((score, c))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [c for s, c in scored[:k] if s > 0] or [chunks[0]]


async def _deepseek(messages: List[Dict[str, str]], max_tokens: int = 900) -> Optional[str]:
    if not settings.DEEPSEEK_API_KEY:
        return None
    try:
        import httpx
        async with httpx.AsyncClient(timeout=45) as client:
            r = await client.post(
                settings.DEEPSEEK_URL,
                headers={"Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}"},
                json={"model": settings.DEEPSEEK_MODEL, "messages": messages,
                      "temperature": 0.3, "max_tokens": max_tokens})
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"].strip()
        print(f"DeepSeek HTTP {r.status_code}")
    except Exception as e:  # noqa: BLE001
        print(f"DeepSeek indisponible: {e}")
    return None


async def analyze(text: str, task: str = "summary", custom_prompt: str = "") -> Dict:
    """task: summary | extract (mots-clés) | keywords | custom (consigne libre)."""
    text = (text or "").strip()
    if not text:
        return {"status": "error", "error": "Aucun texte exploitable dans ce PDF (essayez l'OCR d'abord)."}
    excerpt = text[:12000]
    words = len(text.split())

    if task == "custom" and custom_prompt.strip():
        ai = await _deepseek([{"role": "system", "content": SYSTEM_PROMPT},
                              {"role": "user", "content": f"{custom_prompt.strip()[:1000]}\n\nDocument :\n{excerpt}"}], 800)
        result = ai or ("Mode hors ligne : consigne personnalisée indisponible sans clé IA.\n\n"
                        + "\n\n".join(f"• {p[:300]}" for p in top_chunks(custom_prompt, text, 3)))
    elif task in ("extract", "keywords"):
        ai = await _deepseek([{"role": "system", "content": SYSTEM_PROMPT},
                              {"role": "user", "content": f"Donne 10 mots-clés et les entités importantes (personnes, lieux, dates, montants) de ce document :\n\n{excerpt}"}], 500)
        result = ai or "Mots-clés : " + ", ".join(top_keywords(text, 12))
    else:
        ai = await _deepseek([{"role": "system", "content": SYSTEM_PROMPT},
                              {"role": "user", "content": f"Résume ce document en 6 à 8 lignes, puis liste 5 points clés :\n\n{excerpt}"}], 700)
        result = ai or (extractive_summary(text) + "\n\nMots-clés : " + ", ".join(top_keywords(text, 8)))
    return {"status": "success", "task": task, "result": result, "word_count": words,
            "provider": "deepseek" if ai else "offline"}


async def chat(text: str, question: str) -> Dict:
    """Répond à une question sur le document (RAG)."""
    passages = top_chunks(question, text)
    context = "\n---\n".join(passages)
    ai = await _deepseek([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Extraits du document :\n{context}\n\nQuestion : {question}\n\nSi la réponse n'est pas dans les extraits, dis-le."}], 600)
    if ai:
        return {"status": "success", "answer": ai, "provider": "deepseek", "sources": passages}
    return {"status": "success", "provider": "offline", "sources": passages,
            "answer": "Mode hors ligne (aucune clé IA configurée). Passages les plus pertinents :\n\n" + "\n\n".join(f"• {p[:400]}" for p in passages)}
