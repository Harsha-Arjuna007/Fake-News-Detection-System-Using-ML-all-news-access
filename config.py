"""Application configuration, project metadata, and multilingual RSS directory."""

import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Centralized configuration for The Bharat portal."""

    BASE_DIR = BASE_DIR
    DATA_DIR = BASE_DIR / "data"
    MODELS_DIR = BASE_DIR / "models"
    DB_PATH = BASE_DIR / "data" / "portal.db"
    MODEL_PATH = BASE_DIR / "models" / "best_model.joblib"
    METRICS_PATH = BASE_DIR / "models" / "metrics.json"

    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    HOST = os.environ.get("HOST", "127.0.0.1")
    PORT = int(os.environ.get("PORT", "5000"))
    DEBUG = os.environ.get("FLASK_DEBUG", "False").lower() in ("true", "1", "yes")
    IS_PRODUCTION = os.environ.get("FLASK_ENV", "").lower() == "production" or bool(os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("FLY_APP_NAME"))
    SITE_URL = os.environ.get("SITE_URL", "").strip().rstrip("/")
    DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
    TRUST_PROXY = os.environ.get("TRUST_PROXY", "True" if IS_PRODUCTION else "False").lower() in ("true", "1", "yes")

    # Initial bootstrap admin credentials (used only if admin table is empty)
    DEFAULT_ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    DEFAULT_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "BharatAdmin@2026")

    # RSS Feed settings
    RSS_CACHE_TTL = int(os.environ.get("RSS_CACHE_TTL", "600"))
    RSS_REQUEST_TIMEOUT = int(os.environ.get("RSS_REQUEST_TIMEOUT", "8"))
    RSS_MAX_ITEMS_PER_FEED = int(os.environ.get("RSS_MAX_ITEMS_PER_FEED", "18"))
    ENABLE_OG_IMAGE_FETCH = os.environ.get("ENABLE_OG_IMAGE_FETCH", "False").lower() in ("true", "1", "yes")

    # Security limits
    MAX_ARTICLE_CHARS = 30000
    MAX_URL_FETCH_BYTES = 2 * 1024 * 1024  # 2 MB
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "True" if IS_PRODUCTION else "False").lower() in ("true", "1", "yes")

    # Optional LibreTranslate API
    LIBRETRANSLATE_URL = os.environ.get("LIBRETRANSLATE_URL", "").strip()
    LIBRETRANSLATE_API_KEY = os.environ.get("LIBRETRANSLATE_API_KEY", "").strip()


# Official MCA Project Metadata (displayed consistently on homepage, /project, and footer)
PROJECT_INFO = {
    "brand_name": "The Bharat",
    "brand_tagline": "Fake News Detection System Using Machine Learning",
    "title": "Fake News Detection System Using Machine Learning",
    "domain": "Data Science, AI",
    "objective": "Detect fake news articles automatically",
    "technologies": ["Python", "NLP", "ML"],
    "stack_details": [
        "Python 3.10+ & Flask Web Framework",
        "scikit-learn (TF-IDF, Passive Aggressive, Logistic Regression, Linear SVM, Multinomial NB, Random Forest)",
        "Natural Language Processing (tokenization, stopword removal, n-grams, extractive summarization)",
        "Live Multilingual RSS Aggregation (English, Hindi, Telugu)",
        "SQLite Persistent Storage & Editorial Admin Console",
    ],
    "features": [
        {
            "number": "01",
            "title": "Text Preprocessing",
            "description": (
                "Cleans HTML, URLs, social forward artifacts, emojis, and punctuation; performs "
                "script-aware tokenization and stopword filtering across English, Hindi, and Telugu."
            ),
        },
        {
            "number": "02",
            "title": "News Classification",
            "description": (
                "Combines a trained TF-IDF + scikit-learn classifier with transparent linguistic "
                "verification signals, source credibility checks, and suspicious-claim extraction."
            ),
        },
        {
            "number": "03",
            "title": "Accuracy Comparison of Models",
            "description": (
                "Benchmarks Logistic Regression, Passive Aggressive, Multinomial Naive Bayes, "
                "Linear SVM, and Random Forest with real precision, recall, F1, and confusion matrix outputs."
            ),
        },
        {
            "number": "04",
            "title": "Admin Dashboard",
            "description": (
                "Monitors live RSS feed health, reviews logged verification checks, inspects model "
                "evaluation metrics, exports CSV audit logs, and tests NLP preprocessing stages."
            ),
        },
    ],
}

# Supported Portal Languages
LANGUAGES = {
    "en": {"code": "en", "name": "English", "native": "English", "dir": "ltr"},
    "hi": {"code": "hi", "name": "Hindi", "native": "हिन्दी", "dir": "ltr"},
    "te": {"code": "te", "name": "Telugu", "native": "తెలుగు", "dir": "ltr"},
}

# Canonical Portal Categories
CATEGORIES = [
    {"slug": "india", "label": "India", "label_hi": "भारत", "label_te": "భారతదేశం", "color": "#1a56db"},
    {"slug": "world", "label": "World", "label_hi": "विश्व", "label_te": "ప్రపంచం", "color": "#0f4c81"},
    {"slug": "business", "label": "Business", "label_hi": "व्यापार", "label_te": "వ్యాపారం", "color": "#0e7490"},
    {"slug": "technology", "label": "Technology", "label_hi": "प्रौद्योगिकी", "label_te": "సాంకేతికత", "color": "#4f46e5"},
    {"slug": "sports", "label": "Sports", "label_hi": "खेल", "label_te": "క్రీడలు", "color": "#15803d"},
    {"slug": "entertainment", "label": "Entertainment", "label_hi": "मनोरंजन", "label_te": "వినోదం", "color": "#7c3aed"},
    {"slug": "education", "label": "Education", "label_hi": "शिक्षा", "label_te": "విద్య", "color": "#b45309"},
]

CATEGORY_MAP = {c["slug"]: c for c in CATEGORIES}

# Public, reputable RSS feeds by language & category.
# Only real live RSS responses are displayed; if a feed is unreachable, the UI shows an unavailable notice.
RSS_FEEDS = [
    # --- ENGLISH FEEDS ---
    {
        "id": "en-india-thehindu",
        "name": "The Hindu - National",
        "language": "en",
        "category": "india",
        "url": "https://www.thehindu.com/news/national/feeder/default.rss",
        "homepage": "https://www.thehindu.com/news/national/",
    },
    {
        "id": "en-india-ie",
        "name": "The Indian Express - India",
        "language": "en",
        "category": "india",
        "url": "https://indianexpress.com/section/india/feed/",
        "homepage": "https://indianexpress.com/section/india/",
    },
    {
        "id": "en-world-thehindu",
        "name": "The Hindu - International",
        "language": "en",
        "category": "world",
        "url": "https://www.thehindu.com/news/international/feeder/default.rss",
        "homepage": "https://www.thehindu.com/news/international/",
    },
    {
        "id": "en-world-bbc",
        "name": "BBC News - World",
        "language": "en",
        "category": "world",
        "url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "homepage": "https://www.bbc.com/news/world",
    },
    {
        "id": "en-business-thehindu",
        "name": "The Hindu - Business",
        "language": "en",
        "category": "business",
        "url": "https://www.thehindu.com/business/feeder/default.rss",
        "homepage": "https://www.thehindu.com/business/",
    },
    {
        "id": "en-business-mint",
        "name": "Livemint - Markets & Economy",
        "language": "en",
        "category": "business",
        "url": "https://www.livemint.com/rss/economy",
        "homepage": "https://www.livemint.com/economy",
    },
    {
        "id": "en-tech-thehindu",
        "name": "The Hindu - Sci-Tech",
        "language": "en",
        "category": "technology",
        "url": "https://www.thehindu.com/sci-tech/technology/feeder/default.rss",
        "homepage": "https://www.thehindu.com/sci-tech/technology/",
    },
    {
        "id": "en-tech-ie",
        "name": "The Indian Express - Technology",
        "language": "en",
        "category": "technology",
        "url": "https://indianexpress.com/section/technology/feed/",
        "homepage": "https://indianexpress.com/section/technology/",
    },
    {
        "id": "en-sports-thehindu",
        "name": "The Hindu - Sport",
        "language": "en",
        "category": "sports",
        "url": "https://www.thehindu.com/sport/feeder/default.rss",
        "homepage": "https://www.thehindu.com/sport/",
    },
    {
        "id": "en-sports-ie",
        "name": "The Indian Express - Sports",
        "language": "en",
        "category": "sports",
        "url": "https://indianexpress.com/section/sports/feed/",
        "homepage": "https://indianexpress.com/section/sports/",
    },
    {
        "id": "en-ent-thehindu",
        "name": "The Hindu - Entertainment",
        "language": "en",
        "category": "entertainment",
        "url": "https://www.thehindu.com/entertainment/feeder/default.rss",
        "homepage": "https://www.thehindu.com/entertainment/",
    },
    {
        "id": "en-ent-ie",
        "name": "The Indian Express - Entertainment",
        "language": "en",
        "category": "entertainment",
        "url": "https://indianexpress.com/section/entertainment/feed/",
        "homepage": "https://indianexpress.com/section/entertainment/",
    },
    {
        "id": "en-edu-ie",
        "name": "The Indian Express - Education",
        "language": "en",
        "category": "education",
        "url": "https://indianexpress.com/section/education/feed/",
        "homepage": "https://indianexpress.com/section/education/",
    },
    {
        "id": "en-edu-thehindu",
        "name": "The Hindu - Education",
        "language": "en",
        "category": "education",
        "url": "https://www.thehindu.com/education/feeder/default.rss",
        "homepage": "https://www.thehindu.com/education/",
    },
    # --- HINDI FEEDS ---
    {
        "id": "hi-india-bbc",
        "name": "BBC Hindi - भारत",
        "language": "hi",
        "category": "india",
        "url": "https://feeds.bbci.co.uk/hindi/rss.xml",
        "homepage": "https://www.bbc.com/hindi",
    },
    {
        "id": "hi-india-gnews",
        "name": "Google News Hindi - भारत",
        "language": "hi",
        "category": "india",
        "url": "https://news.google.com/rss/headlines/section/topic/NATION?hl=hi&gl=IN&ceid=IN:hi",
        "homepage": "https://news.google.com/?hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "hi-world-gnews",
        "name": "Google News Hindi - विश्व",
        "language": "hi",
        "category": "world",
        "url": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=hi&gl=IN&ceid=IN:hi",
        "homepage": "https://news.google.com/?hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "hi-business-gnews",
        "name": "Google News Hindi - व्यापार",
        "language": "hi",
        "category": "business",
        "url": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=hi&gl=IN&ceid=IN:hi",
        "homepage": "https://news.google.com/?hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "hi-tech-gnews",
        "name": "Google News Hindi - प्रौद्योगिकी",
        "language": "hi",
        "category": "technology",
        "url": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=hi&gl=IN&ceid=IN:hi",
        "homepage": "https://news.google.com/?hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "hi-sports-gnews",
        "name": "Google News Hindi - खेल",
        "language": "hi",
        "category": "sports",
        "url": "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=hi&gl=IN&ceid=IN:hi",
        "homepage": "https://news.google.com/?hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "hi-ent-gnews",
        "name": "Google News Hindi - मनोरंजन",
        "language": "hi",
        "category": "entertainment",
        "url": "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=hi&gl=IN&ceid=IN:hi",
        "homepage": "https://news.google.com/?hl=hi&gl=IN&ceid=IN:hi",
    },
    {
        "id": "hi-edu-gnews",
        "name": "Google News Hindi - शिक्षा",
        "language": "hi",
        "category": "education",
        "url": "https://news.google.com/rss/search?q=%E0%A4%B6%E0%A4%BF%E0%A4%95%E0%A5%8D%E0%A4%B7%E0%A4%BE+%E0%A4%AD%E0%A4%BE%E0%A4%B0%E0%A4%A4&hl=hi&gl=IN&ceid=IN:hi",
        "homepage": "https://news.google.com/?hl=hi&gl=IN&ceid=IN:hi",
    },
    # --- TELUGU FEEDS ---
    {
        "id": "te-india-bbc",
        "name": "BBC Telugu - వార్తలు",
        "language": "te",
        "category": "india",
        "url": "https://feeds.bbci.co.uk/telugu/rss.xml",
        "homepage": "https://www.bbc.com/telugu",
    },
    {
        "id": "te-india-gnews",
        "name": "Google News Telugu - భారతదేశం",
        "language": "te",
        "category": "india",
        "url": "https://news.google.com/rss/headlines/section/topic/NATION?hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://news.google.com/?hl=te&gl=IN&ceid=IN:te",
    },
    {
        "id": "te-world-gnews",
        "name": "Google News Telugu - ప్రపంచం",
        "language": "te",
        "category": "world",
        "url": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://news.google.com/?hl=te&gl=IN&ceid=IN:te",
    },
    {
        "id": "te-business-gnews",
        "name": "Google News Telugu - వ్యాపారం",
        "language": "te",
        "category": "business",
        "url": "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://news.google.com/?hl=te&gl=IN&ceid=IN:te",
    },
    {
        "id": "te-tech-gnews",
        "name": "Google News Telugu - సాంకేతికత",
        "language": "te",
        "category": "technology",
        "url": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://news.google.com/?hl=te&gl=IN&ceid=IN:te",
    },
    {
        "id": "te-sports-gnews",
        "name": "Google News Telugu - క్రీడలు",
        "language": "te",
        "category": "sports",
        "url": "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://news.google.com/?hl=te&gl=IN&ceid=IN:te",
    },
    {
        "id": "te-ent-gnews",
        "name": "Google News Telugu - వినోదం",
        "language": "te",
        "category": "entertainment",
        "url": "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://news.google.com/?hl=te&gl=IN&ceid=IN:te",
    },
    {
        "id": "te-edu-gnews",
        "name": "Google News Telugu - విద్య",
        "language": "te",
        "category": "education",
        "url": "https://news.google.com/rss/search?q=%E0%B0%B5%E0%B0%BF%E0%B0%A6%E0%B1%8D%E0%B0%AF+%E0%B0%AD%E0%B0%BE%E0%B0%B0%E0%B0%A4%E0%B1%8D&hl=te&gl=IN&ceid=IN:te",
        "homepage": "https://news.google.com/?hl=te&gl=IN&ceid=IN:te",
    },
]

# Reputable & recognized Indian / Global news domains (used strictly as a transparent credibility signal)
REPUTABLE_DOMAINS = {
    "thehindu.com": "The Hindu",
    "indianexpress.com": "The Indian Express",
    "bbc.com": "BBC News",
    "bbc.co.uk": "BBC News",
    "reuters.com": "Reuters",
    "apnews.com": "Associated Press",
    "pib.gov.in": "Press Information Bureau (Govt. of India)",
    "factcheck.pib.gov.in": "PIB Fact Check",
    "ddnews.gov.in": "DD News",
    "newsonair.gov.in": "All India Radio News",
    "livemint.com": "Mint",
    "business-standard.com": "Business Standard",
    "economictimes.indiatimes.com": "The Economic Times",
    "ndtv.com": "NDTV",
    "hindustantimes.com": "Hindustan Times",
    "timesofindia.indiatimes.com": "The Times of India",
    "deccanherald.com": "Deccan Herald",
    "scroll.in": "Scroll.in",
    "eenadu.net": "Eenadu",
    "sakshi.com": "Sakshi",
    "amarujala.com": "Amar Ujala",
    "bhaskar.com": "Dainik Bhaskar",
    "altnews.in": "Alt News (IFCN Fact-Checker)",
    "boomlive.in": "BOOM Live (IFCN Fact-Checker)",
    "factchecker.in": "FactChecker.in",
    "vishvasnews.com": "Vishvas News (IFCN Fact-Checker)",
    "newschecker.in": "Newschecker",
    "factcrescendo.com": "Fact Crescendo",
    "thequint.com": "The Quint (WebQoof)",
    "snopes.com": "Snopes",
    "politifact.com": "PolitiFact",
    "nature.com": "Nature",
    "who.int": "World Health Organization",
    "isro.gov.in": "ISRO",
    "rbi.org.in": "Reserve Bank of India",
    "supremecourtofindia.nic.in": "Supreme Court of India",
}

# Known satire / parody / unverified blog patterns (informational flag, never defamatory)
SATIRE_OR_LOW_TRUST_PATTERNS = [
    "theonion.com",
    "babylonbee.com",
    "fakingnews.com",
    "theunrealtimes.com",
    "clickhole.com",
    "blogspot.",
    "wordpress.com",
    "medium.com",
]
