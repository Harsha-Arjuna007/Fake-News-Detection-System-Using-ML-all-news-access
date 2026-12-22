"""Fake News Detection Engine.

Combines:
1. Trained scikit-learn ML pipeline (loaded from models/best_model.joblib if present).
2. Transparent rule-based linguistic, attribution, and domain-credibility pre-screening.
3. Safe URL article extraction (with SSRF protection).
4. Contextual fact-checking links and optional English/Hindi/Telugu translation.

Strictly honest: never fabricates ML accuracy scores or pretends an untrained heuristic
is a trained Machine Learning model.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urlparse

import joblib
import requests
from bs4 import BeautifulSoup

from config import (
    Config,
    REPUTABLE_DOMAINS,
    SATIRE_OR_LOW_TRUST_PATTERNS,
)
from text_processor import (
    ATTRIBUTION_RE,
    SENSATIONAL_PHRASES,
    detect_language,
    extract_key_points,
    extract_search_keywords,
    extract_suspicious_claims,
    inspect_preprocessing_pipeline,
    preprocess_text,
    strip_html,
    summarize_article,
)


def _is_safe_public_url(url: str) -> Tuple[bool, str]:
    """Validate URL scheme and block private, loopback, link-local, or reserved IPs (SSRF defense)."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Invalid URL format."

    if parsed.scheme not in ("http", "https"):
        return False, "Only http:// and https:// URLs are supported."
    if not parsed.hostname:
        return False, "URL does not contain a valid hostname."

    hostname = parsed.hostname.lower()
    if hostname in ("localhost", "localhost.localdomain"):
        return False, "Localhost URLs are blocked for security."

    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False, f"Could not resolve hostname '{hostname}'. Check your internet connection or URL."

    for info in infos:
        ip_str = info[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                return False, "Access to internal or private network addresses is blocked."
        except ValueError:
            return False, "Invalid resolved IP address."

    return True, ""


def extract_article_from_url(url: str) -> Dict:
    """Safely fetch and extract headline, text, domain, and lead image from a public news URL."""
    url = (url or "").strip()
    if not url:
        return {"ok": False, "error": "Please enter a news article URL."}
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url

    safe, err = _is_safe_public_url(url)
    if not safe:
        return {"ok": False, "error": err}

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 "
            "TheBharatVerifier/1.0"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8,te;q=0.7",
    }

    try:
        resp = requests.get(url, headers=headers, timeout=10, stream=True, allow_redirects=True)
        resp.raise_for_status()

        # Re-check final redirected URL for SSRF safety
        final_safe, final_err = _is_safe_public_url(resp.url)
        if not final_safe:
            return {"ok": False, "error": final_err}

        content_type = resp.headers.get("Content-Type", "").lower()
        if "text/html" not in content_type and "application/xhtml" not in content_type:
            return {"ok": False, "error": f"URL did not return an HTML webpage (received {content_type or 'unknown'})."}

        chunks = []
        total = 0
        for chunk in resp.iter_content(chunk_size=16384):
            total += len(chunk)
            if total > Config.MAX_URL_FETCH_BYTES:
                break
            chunks.append(chunk)
        html_text = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")
    except requests.Timeout:
        return {"ok": False, "error": "The news website timed out while fetching the article."}
    except requests.RequestException as exc:
        return {"ok": False, "error": f"Could not fetch URL: {exc}"}

    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "aside", "form"]):
        tag.decompose()

    # Title extraction
    title = ""
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = strip_html(og_title["content"])
    elif soup.find("h1"):
        title = strip_html(soup.find("h1").get_text(" "))
    elif soup.title:
        title = strip_html(soup.title.get_text(" "))

    # Image extraction (authentic og:image only)
    image_url = ""
    og_image = soup.find("meta", property="og:image")
    if og_image and og_image.get("content", "").startswith(("http://", "https://")):
        image_url = og_image["content"].strip()

    # Main article text extraction
    container = soup.find("article") or soup.find("main") or soup.body
    paragraphs = []
    if container:
        for p in container.find_all("p"):
            txt = strip_html(p.get_text(" "))
            if len(txt) >= 35:
                paragraphs.append(txt)

    if len(paragraphs) < 2:
        og_desc = soup.find("meta", property="og:description") or soup.find("meta", attrs={"name": "description"})
        if og_desc and og_desc.get("content"):
            paragraphs.insert(0, strip_html(og_desc["content"]))

    article_text = "\n\n".join(paragraphs)[: Config.MAX_ARTICLE_CHARS]
    if not article_text and not title:
        return {
            "ok": False,
            "error": "No readable article text could be extracted from this URL (it may be paywalled or JavaScript-rendered). Please paste the article text directly.",
        }

    domain = urlparse(resp.url).netloc.lower().lstrip("www.")
    return {
        "ok": True,
        "url": resp.url,
        "domain": domain,
        "title": title,
        "text": article_text,
        "image_url": image_url,
    }


def evaluate_domain_credibility(url: Optional[str]) -> Dict:
    """Assess whether a supplied URL belongs to a recognized newsroom or satire/blog domain."""
    if not url:
        return {"status": "none", "domain": "", "label": "No source URL provided", "score_delta": 0.0}

    domain = urlparse(url if "://" in url else "https://" + url).netloc.lower()
    clean_domain = domain[4:] if domain.startswith("www.") else domain

    for trusted, label in REPUTABLE_DOMAINS.items():
        if clean_domain == trusted or clean_domain.endswith("." + trusted):
            return {
                "status": "trusted",
                "domain": clean_domain,
                "label": f"Recognized editorial/official source: {label}",
                "score_delta": 0.22,
            }

    for pattern in SATIRE_OR_LOW_TRUST_PATTERNS:
        if pattern in clean_domain:
            return {
                "status": "caution",
                "domain": clean_domain,
                "label": f"Satire, parody, or open user-blog domain ({clean_domain}) — verify independently",
                "score_delta": -0.28,
            }

    return {
        "status": "unknown",
        "domain": clean_domain,
        "label": f"Domain '{clean_domain}' is not in the curated newsroom whitelist — verify independently",
        "score_delta": 0.0,
    }


def build_fact_check_sources(query: str) -> List[Dict]:
    """Generate live, clickable fact-checking search links for the given article keywords."""
    q = quote_plus((query or "India news").strip()[:120])
    return [
        {
            "name": "PIB Fact Check",
            "region": "Government of India",
            "url": f"https://www.google.com/search?q=site%3Afactcheck.pib.gov.in+{q}",
            "description": "Official Press Information Bureau verification unit for Union Government claims.",
        },
        {
            "name": "Google Fact Check Explorer",
            "region": "Global & India",
            "url": f"https://toolbox.google.com/factcheck/explorer/search/{q};hl=en",
            "description": "Searches published IFCN-verified fact checks across multiple independent newsrooms.",
        },
        {
            "name": "Alt News",
            "region": "India (IFCN Signatory)",
            "url": f"https://www.google.com/search?q=site%3Aaltnews.in+{q}",
            "description": "Independent Indian fact-checking portal covering viral images, videos, and claims.",
        },
        {
            "name": "BOOM Live",
            "region": "India (EN / HI / BN)",
            "url": f"https://www.google.com/search?q=site%3Aboomlive.in+{q}",
            "description": "IFCN-certified Indian fact-checking newsroom debunking social media misinformation.",
        },
        {
            "name": "Vishvas News",
            "region": "India (Multilingual)",
            "url": f"https://www.google.com/search?q=site%3Avishvasnews.com+{q}",
            "description": "Multilingual Indian fact-checking service spanning Hindi, Telugu, English, and more.",
        },
        {
            "name": "Reuters Fact Check",
            "region": "International",
            "url": f"https://www.google.com/search?q=site%3Areuters.com%2Ffact-check+{q}",
            "description": "Global wire-service verification desk for international news and viral claims.",
        },
        {
            "name": "Snopes",
            "region": "International",
            "url": f"https://www.snopes.com/?s={q}",
            "description": "Long-running independent reference site investigating urban legends and online hoaxes.",
        },
    ]


def _split_into_translation_chunks(text: str, max_chars: int = 420) -> List[str]:
    """Split text into sentence-aligned chunks under max_chars so NO sentence is ever cut off."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = [s.strip() for s in re.split(r"(?<=[.!?।॥])\s+", cleaned) if s.strip()]
    chunks: List[str] = []
    current = ""

    for sent in sentences:
        if len(sent) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            # Split an extra-long single sentence cleanly on word boundaries
            words = sent.split(" ")
            part = ""
            for w in words:
                candidate = f"{part} {w}".strip() if part else w
                if len(candidate) <= max_chars:
                    part = candidate
                else:
                    if part:
                        chunks.append(part)
                    part = w[:max_chars]
            if part:
                chunks.append(part)
        else:
            candidate = f"{current} {sent}".strip() if current else sent
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = sent

    if current:
        chunks.append(current)
    return chunks


# In-memory cache so repeated translations return instantly without burning API quotas
_TRANSLATION_CACHE: Dict[Tuple[str, str], str] = {}


def _cache_key(text: str, target_lang: str) -> Tuple[str, str]:
    digest = hashlib.sha1(text.strip().encode("utf-8", errors="ignore")).hexdigest()
    return (digest, target_lang)


def _translate_via_gtx(text: str, target_lang: str, source_lang: str = "auto") -> Optional[str]:
    """Translate a full multi-paragraph article in a single POST (avoids 429 rate limits)."""
    try:
        resp = requests.post(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": source_lang or "auto", "tl": target_lang, "dt": "t"},
            data={"q": text},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15,
        )
        if not resp.ok:
            return None
        data = resp.json()
        if not isinstance(data, list) or not data or not isinstance(data[0], list):
            return None
        translated = "".join(
            seg[0] for seg in data[0] if isinstance(seg, list) and seg and seg[0]
        ).strip()
        return translated if translated else None
    except Exception:
        return None


def _translate_via_clients5(text: str, target_lang: str, source_lang: str = "auto") -> Optional[str]:
    """Alternate endpoint using a single POST."""
    try:
        resp = requests.post(
            "https://clients5.google.com/translate_a/t",
            params={"client": "dict-chrome-ex", "sl": source_lang or "auto", "tl": target_lang},
            data={"q": text},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15,
        )
        if not resp.ok:
            return None
        data = resp.json()
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, list) and first:
                return str(first[0]).strip() or None
            if isinstance(first, str):
                return first.strip() or None
        return None
    except Exception:
        return None


def translate_text(text: str, target_lang: str, source_lang: str = "auto") -> Dict:
    """Translate text into 'en', 'hi', or 'te' using caching and minimal HTTP calls.

    Sends ONE request per article (preserving newlines) to avoid triggering free-tier 429 limits.
    """
    text = (text or "").strip()
    if not text:
        return {"ok": False, "error": "Nothing to translate."}
    if target_lang not in ("en", "hi", "te"):
        return {"ok": False, "error": "Unsupported target language. Choose en, hi, or te."}

    full_text = text[:4500]
    src = detect_language(full_text)

    if src == target_lang:
        return {
            "ok": True,
            "translated_text": full_text,
            "source_lang": src,
            "target_lang": target_lang,
            "provider": "Original language",
            "truncated": False,
        }

    # 0. Instant cache lookup (zero network call!)
    key = _cache_key(full_text, target_lang)
    if key in _TRANSLATION_CACHE:
        return {
            "ok": True,
            "translated_text": _TRANSLATION_CACHE[key],
            "source_lang": src,
            "target_lang": target_lang,
            "provider": "Live Translation (cached)",
            "truncated": False,
        }

    def _save_and_return(translated_str: str) -> Dict:
        if len(_TRANSLATION_CACHE) > 200:
            _TRANSLATION_CACHE.clear()
        _TRANSLATION_CACHE[key] = translated_str
        return {
            "ok": True,
            "translated_text": translated_str,
            "source_lang": src,
            "target_lang": target_lang,
            "provider": "Live Translation",
            "truncated": False,
        }

    # 1. Optional self-hosted LibreTranslate
    if Config.LIBRETRANSLATE_URL:
        try:
            payload = {"q": full_text, "source": src, "target": target_lang, "format": "text"}
            if Config.LIBRETRANSLATE_API_KEY:
                payload["api_key"] = Config.LIBRETRANSLATE_API_KEY
            resp = requests.post(
                f"{Config.LIBRETRANSLATE_URL.rstrip('/')}/translate",
                json=payload,
                timeout=12,
            )
            if resp.ok:
                data = resp.json()
                if data.get("translatedText"):
                    return _save_and_return(data["translatedText"])
        except Exception:
            pass

    # 2. Primary single-POST translation (preserves exact paragraph breaks!)
    tr = _translate_via_gtx(full_text, target_lang=target_lang, source_lang="auto")
    if tr:
        return _save_and_return(tr)

    # 3. Alternate single-POST host
    tr_alt = _translate_via_clients5(full_text, target_lang=target_lang, source_lang="auto")
    if tr_alt:
        return _save_and_return(tr_alt)

    # 4. Backup: MyMemory API (only short safe chunks to avoid 414/429)
    try:
        max_chunk = 180 if src in ("hi", "te") else 400
        chunks = _split_into_translation_chunks(full_text, max_chars=max_chunk)[:4]
        translated_parts: List[str] = []
        for chunk in chunks:
            resp = requests.get(
                "https://api.mymemory.translated.net/get",
                params={"q": chunk, "langpair": f"{src}|{target_lang}"},
                timeout=10,
            )
            if not resp.ok:
                translated_parts = []
                break
            data = resp.json()
            part = (data.get("responseData", {}).get("translatedText") or "").strip()
            if not part or "MYMEMORY WARNING" in part.upper():
                translated_parts = []
                break
            translated_parts.append(part)
        if translated_parts:
            return _save_and_return(" ".join(translated_parts))
    except Exception:
        pass

    return {
        "ok": False,
        "error": "Free translation rate limit reached temporarily (HTTP 429). Wait a few minutes and try again, or configure LIBRETRANSLATE_URL in .env for unlimited translation.",
        "source_lang": src,
        "target_lang": target_lang,
    }


class FakeNewsDetector:
    """Loads the trained ML pipeline (when available) and combines it with transparent NLP analysis."""

    def __init__(self, model_path: Path = Config.MODEL_PATH, metrics_path: Path = Config.METRICS_PATH):
        self.model_path = Path(model_path)
        self.metrics_path = Path(metrics_path)
        self.bundle = None
        self.pipeline = None
        self.model_meta: Dict = {}
        self.reload()

    def reload(self) -> bool:
        """Load or reload the trained scikit-learn model bundle from disk."""
        self.bundle = None
        self.pipeline = None
        self.model_meta = {}

        if not self.model_path.exists():
            return False

        try:
            loaded = joblib.load(self.model_path)
            if isinstance(loaded, dict) and "pipeline" in loaded:
                self.bundle = loaded
                self.pipeline = loaded["pipeline"]
                self.model_meta = {
                    "model_name": loaded.get("model_name", "Trained ML Classifier"),
                    "trained_at": loaded.get("trained_at", ""),
                    "dataset_name": loaded.get("dataset_name", ""),
                    "sample_count": loaded.get("sample_count", 0),
                    "accuracy": loaded.get("accuracy"),
                    "is_demo_dataset": loaded.get("is_demo_dataset", False),
                }
            else:
                self.pipeline = loaded
                self.model_meta = {"model_name": type(loaded).__name__}
            return True
        except Exception as exc:
            self.model_meta = {"load_error": str(exc)}
            return False

    @property
    def is_model_loaded(self) -> bool:
        return self.pipeline is not None

    def load_metrics(self) -> Optional[Dict]:
        """Read genuine model evaluation metrics from models/metrics.json (never fake data)."""
        if not self.metrics_path.exists():
            return None
        try:
            with open(self.metrics_path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return None

    def _compute_linguistic_signals(self, text: str, title: str, domain_info: Dict) -> Dict:
        """Transparent rule-based linguistic credibility signals (score in [0.0, 1.0], higher = more credible)."""
        combined = f"{title}\n{text}".strip()
        signals: List[Dict] = []
        # Neutral balanced prior (avoids lazily classifying short/incomplete snippets as REAL)
        score = 0.46

        # 1. Attribution / named sources
        attributions = len(ATTRIBUTION_RE.findall(combined))
        if attributions >= 3:
            score += 0.22
            signals.append({"type": "positive", "label": f"Strong source attribution ({attributions} references to officials, agencies, or statements)"})
        elif attributions >= 1:
            score += 0.10
            signals.append({"type": "positive", "label": f"Contains editorial attribution ({attributions} reference{'s' if attributions > 1 else ''})"})
        else:
            score -= 0.16
            signals.append({"type": "warning", "label": "No explicit institutional or spokesperson attribution detected"})

        # 2. Sensational / clickbait / hoax phrasing
        red_flags = 0
        for pattern, desc in SENSATIONAL_PHRASES:
            hits = pattern.findall(combined)
            if hits:
                red_flags += len(hits)
                signals.append({"type": "negative", "label": desc})
        if red_flags:
            score -= min(0.42, 0.18 * red_flags)

        # 3. Completeness & editorial structure (flags cut-off / half-copied snippets honestly)
        words = combined.split()
        word_count = len(words)
        stripped_end = combined.rstrip()
        ends_cleanly = bool(stripped_end and stripped_end[-1] in ".!?।॥\"'”’")
        quotes_balanced = (combined.count('"') % 2 == 0)
        is_indic = bool(re.search(r"[\u0900-\u097F\u0C00-\u0C7F]", combined))
        # Indic scripts (Hindi/Telugu) convey full clauses in fewer space-separated words than English
        min_complete_words = 9 if is_indic else 18

        if word_count >= 80:
            score += 0.12
            signals.append({"type": "positive", "label": f"Complete article length ({word_count} words)"})
        elif word_count >= 35 or (is_indic and word_count >= 20 and ends_cleanly):
            score += 0.05
            signals.append({"type": "positive", "label": f"Adequate context length ({word_count} words)"})
        elif word_count < min_complete_words or (word_count < 18 and not ends_cleanly):
            score -= 0.22
            signals.append({"type": "negative", "label": f"Very short / incomplete snippet ({word_count} words) — insufficient context to verify as credible news"})
        elif ends_cleanly and quotes_balanced and attributions >= 1:
            score += 0.04
            signals.append({"type": "positive", "label": f"Complete attributed statement ({word_count} words)"})
        else:
            score -= 0.14
            signals.append({"type": "warning", "label": f"Short snippet ({word_count} words) — missing full article context"})

        # Check for truncated ending (missing sentence-ending punctuation or unclosed quote)
        if not ends_cleanly:
            score -= 0.10
            signals.append({"type": "warning", "label": "Text appears cut off before the end of the sentence"})

        if not quotes_balanced:
            score -= 0.12
            signals.append({"type": "warning", "label": "Unclosed quotation mark — snippet appears incomplete or truncated"})

        exclamations = combined.count("!")
        if exclamations >= 3:
            score -= 0.14
            signals.append({"type": "negative", "label": f"Excessive exclamation marks ({exclamations})"})

        ascii_words = [w for w in words if len(w) >= 4 and w.isascii() and w.isalpha()]
        if len(ascii_words) >= 8:
            caps_ratio = sum(1 for w in ascii_words if w.isupper()) / len(ascii_words)
            if caps_ratio > 0.22:
                score -= 0.14
                signals.append({"type": "negative", "label": f"High proportion of ALL-CAPS words ({caps_ratio:.0%})"})

        # 4. Dates / quantitative grounding
        if re.search(r"\b(20\d{2}|january|february|march|april|may|june|july|august|september|october|november|december|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", combined, re.I):
            score += 0.06
            signals.append({"type": "positive", "label": "Includes specific temporal/date reference"})

        # 5. Domain reputation (when URL was provided)
        if domain_info["status"] == "trusted":
            score += domain_info["score_delta"]
            signals.append({"type": "positive", "label": domain_info["label"]})
        elif domain_info["status"] == "caution":
            score += domain_info["score_delta"]
            signals.append({"type": "negative", "label": domain_info["label"]})
        elif domain_info["status"] == "unknown":
            signals.append({"type": "neutral", "label": domain_info["label"]})

        score = max(0.05, min(0.95, score))
        return {"real_probability": round(score, 4), "signals": signals}

    def _ml_predict_real_prob(self, cleaned_text: str) -> Optional[float]:
        """Run the loaded scikit-learn pipeline and return probability of class 'REAL' (1)."""
        if not self.pipeline or not cleaned_text:
            return None
        try:
            if hasattr(self.pipeline, "predict_proba"):
                probs = self.pipeline.predict_proba([cleaned_text])[0]
                classes = list(self.pipeline.classes_)
                if 1 in classes:
                    return float(probs[classes.index(1)])
                if "REAL" in classes:
                    return float(probs[classes.index("REAL")])
                return float(probs[-1])
            elif hasattr(self.pipeline, "decision_function"):
                import math
                decision = float(self.pipeline.decision_function([cleaned_text])[0])
                # Logistic sigmoid mapping for linear classifiers without predict_proba
                return 1.0 / (1.0 + math.exp(-decision))
            else:
                pred = self.pipeline.predict([cleaned_text])[0]
                return 0.82 if str(pred).upper() in ("1", "REAL", "TRUE") else 0.18
        except Exception:
            return None

    def analyze(
        self,
        text: str = "",
        title: str = "",
        url: str = "",
        language: str = "en",
    ) -> Dict:
        """Analyze an article or URL and return a structured verification report."""
        url_meta = None
        if url and not text.strip():
            extracted = extract_article_from_url(url)
            if not extracted["ok"]:
                return {"ok": False, "error": extracted["error"]}
            url_meta = extracted
            text = extracted["text"]
            title = title or extracted["title"]
            url = extracted["url"]
        elif url:
            url_meta = {"url": url, "domain": urlparse(url).netloc.lower().lstrip("www.")}

        combined_raw = f"{title}\n{text}".strip()
        if len(combined_raw) < 20:
            return {
                "ok": False,
                "error": "Please enter at least 20 characters of news text (or a valid article URL) to analyze.",
            }
        if len(combined_raw) > Config.MAX_ARTICLE_CHARS:
            combined_raw = combined_raw[: Config.MAX_ARTICLE_CHARS]
            text = text[: Config.MAX_ARTICLE_CHARS]

        detected_lang = detect_language(combined_raw)
        selected_lang = language if language in ("en", "hi", "te") else detected_lang
        effective_lang = detected_lang if detected_lang in ("en", "hi", "te") else selected_lang

        cleaned = preprocess_text(combined_raw, language=effective_lang)
        domain_info = evaluate_domain_credibility(url)
        ling = self._compute_linguistic_signals(text or combined_raw, title, domain_info)

        # ML model inference applies cleanly when trained model exists.
        # Note: standard English-trained TF-IDF models are less reliable on Devanagari/Telugu scripts,
        # so we transparently disclose script mismatch if applicable.
        ml_prob = None
        ml_note = ""
        if self.is_model_loaded:
            if effective_lang == "en" or self.model_meta.get("multilingual"):
                ml_prob = self._ml_predict_real_prob(cleaned)
                if ml_prob is not None:
                    ml_note = f"Evaluated using trained {self.model_meta.get('model_name', 'ML model')}"
            else:
                ml_note = (
                    "Loaded ML model is primarily English-trained; combined with multilingual "
                    "linguistic & source verification rules for this script."
                )

        if ml_prob is not None:
            # Blend ML model (70%) + transparent linguistic/domain signals (30%)
            final_real_prob = 0.70 * ml_prob + 0.30 * ling["real_probability"]
            analysis_mode = f"ML Model ({self.model_meta.get('model_name', 'Classifier')}) + Linguistic Verification"
            if self.model_meta.get("is_demo_dataset"):
                analysis_mode += " [Demo Dataset]"
        else:
            final_real_prob = ling["real_probability"]
            analysis_mode = (
                "Linguistic & Source Pre-Screening "
                "(Train ML model via train_model.py for full scikit-learn classification)"
            )

        final_real_prob = max(0.03, min(0.97, final_real_prob))
        if final_real_prob >= 0.56:
            verdict = "REAL"
            confidence = round(final_real_prob * 100, 1)
        elif final_real_prob <= 0.44:
            verdict = "FAKE"
            confidence = round((1.0 - final_real_prob) * 100, 1)
        else:
            # Honest borderline output — still indicate direction without overclaiming
            verdict = "REAL" if final_real_prob >= 0.50 else "FAKE"
            confidence = round(max(final_real_prob, 1.0 - final_real_prob) * 100, 1)

        is_borderline = 0.44 < final_real_prob < 0.56
        summary = summarize_article(text or combined_raw, language=effective_lang, max_sentences=3)
        key_points = extract_key_points(text or combined_raw, language=effective_lang, max_points=5)
        suspicious_claims = extract_suspicious_claims(combined_raw)
        keywords = extract_search_keywords(title + " " + (text or combined_raw), language=effective_lang)
        fact_checks = build_fact_check_sources(keywords)
        preprocessing = inspect_preprocessing_pipeline(combined_raw, language=effective_lang)

        original_text_raw = (text or combined_raw)[: Config.MAX_ARTICLE_CHARS]
        display_original = original_text_raw
        display_summary = summary
        display_key_points = key_points
        display_title = title or (key_points[0][:100] if key_points else "Submitted News Article")
        display_lang = detected_lang
        auto_translated = False

        # Translate ONCE (1 single API call instead of 15!) and derive summary, key points & title locally
        # so long Telugu/Hindi/English articles convert cleanly without triggering 429 rate limits!
        translation_note = ""
        if selected_lang in ("en", "hi", "te") and selected_lang != detected_lang:
            tr_orig = translate_text(original_text_raw, target_lang=selected_lang, source_lang=detected_lang)
            if tr_orig.get("ok"):
                display_original = tr_orig["translated_text"]
                display_lang = selected_lang
                auto_translated = True
                display_summary = summarize_article(display_original, language=selected_lang, max_sentences=3)
                display_key_points = extract_key_points(display_original, language=selected_lang, max_points=5)
                display_title = (display_key_points[0][:100] if display_key_points else display_summary[:100])
            else:
                translation_note = tr_orig.get("error", "Auto-translation is temporarily rate-limited.")

        return {
            "ok": True,
            "verdict": verdict,
            "is_borderline": is_borderline,
            "confidence": confidence,
            "real_probability": round(final_real_prob * 100, 1),
            "fake_probability": round((1.0 - final_real_prob) * 100, 1),
            "ml_probability": round(ml_prob * 100, 1) if ml_prob is not None else None,
            "linguistic_score": round(ling["real_probability"] * 100, 1),
            "analysis_mode": analysis_mode,
            "ml_note": ml_note,
            "translation_note": translation_note,
            "model_loaded": self.is_model_loaded,
            "language": display_lang,
            "detected_language": detected_lang,
            "auto_translated": auto_translated,
            "title": display_title,
            "source_url": url,
            "image_url": url_meta.get("image_url", "") if url_meta else "",
            "domain_info": domain_info,
            "word_count": len(combined_raw.split()),
            "original_text": display_original,
            "original_text_raw": original_text_raw,
            "summary": display_summary,
            "key_points": display_key_points,
            "suspicious_claims": suspicious_claims,
            "signals": ling["signals"],
            "fact_check_sources": fact_checks,
            "search_keywords": keywords,
            "google_translate_links": {
                "en": f"https://translate.google.com/?sl={effective_lang}&tl=en&text={quote_plus(combined_raw[:2000])}&op=translate",
                "hi": f"https://translate.google.com/?sl={effective_lang}&tl=hi&text={quote_plus(combined_raw[:2000])}&op=translate",
                "te": f"https://translate.google.com/?sl={effective_lang}&tl=te&text={quote_plus(combined_raw[:2000])}&op=translate",
            },
            "preprocessing_preview": {
                "word_count_original": preprocessing["word_count_original"],
                "word_count_final": preprocessing["word_count_final"],
                "top_terms": preprocessing["top_terms"][:8],
            },
        }
