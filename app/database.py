"""SQLite database helper, schema bootstrap, and initial seed data."""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from typing import Iterator

from app.config import settings
from app.seed_assets import generate_cover_image, generate_sample_pdf

DEFAULT_CATEGORIES: list[tuple[str, str]] = [
    ("Python Programming", "Core Python, OOP, scripting, data structures, and clean engineering."),
    ("Data Science", "End-to-end data pipelines, exploratory analysis, and predictive modeling."),
    ("Statistics", "Probability, hypothesis testing, Bayesian methods, and experimental design."),
    ("Machine Learning", "Supervised and unsupervised learning, ensembles, and model evaluation."),
    ("Deep Learning", "Neural network architectures, backpropagation, optimization, and PyTorch."),
    ("CNN, RNN, ANN and LSTM", "Computer vision and sequence modeling architectures in depth."),
    ("NLP and LLMs", "Transformers, embeddings, prompting, evaluation, and LLM deployment."),
    ("Generative AI", "Text, image, audio, and multimodal generative model workflows."),
    ("RAG", "Retrieval-Augmented Generation, vector databases, chunking, and reranking."),
    ("Fine-Tuning", "LoRA, QLoRA, SFT, preference alignment, and domain adaptation."),
    ("Agentic AI", "Autonomous tool-using agents, planning loops, memory, and orchestration."),
    ("MCP", "Model Context Protocol servers, tools, resources, and AI automation."),
    ("Time Series", "Forecasting, ARIMA, Prophet, deep sequence forecasting, and anomaly detection."),
    ("Data Analytics", "SQL, BI dashboards, KPI storytelling, and decision analytics."),
    ("Financial Analytics", "Quantitative modeling, risk analysis, portfolio metrics, and fintech AI."),
    ("Electrical Engineering", "AI and analytics applications in power systems, IoT, and signals."),
    ("Mechanical Engineering", "Predictive maintenance, CAD/CAE optimization, and digital twins."),
    ("MBA Finance", "Corporate finance, valuation, FP&A automation, and financial strategy."),
    ("Forward Deployed Engineering", "Production delivery, enterprise integration, and client-facing AI."),
    ("Industry-Specific AI Applications", "Healthcare, retail, logistics, manufacturing, and enterprise AI."),
]

DEFAULT_SETTINGS: list[tuple[str, str, str]] = [
    ("institute_name", "NEURAL NEXUS AI INSTITUTE", "Institute Name"),
    ("tagline", "Empowering the Future with Artificial Intelligence.", "Tagline"),
    (
        "homepage_intro",
        "Master industry-ready Artificial Intelligence, Machine Learning, Generative AI, RAG, "
        "and Agentic Automation through structured hands-on programs and downloadable training manuals.",
        "Homepage Introduction",
    ),
    (
        "institute_description",
        "Neural Nexus AI Institute bridges rigorous academic foundations with real-world enterprise "
        "AI engineering. Our curriculum covers everything from Python Programming and Statistics to "
        "Large Language Models, Retrieval-Augmented Generation, Model Context Protocol (MCP), and "
        "Forward Deployed Engineering—equipping students and professionals to build production systems.",
        "About the Institute",
    ),
    ("contact_number", "9717466928", "Contact Number"),
    ("contact_email", "admissions@neuralnexusai.edu", "Contact Email"),
    ("contact_location", "India • Live Online & Classroom Programs", "Location / Mode"),
    (
        "announcement_banner",
        "New 2026 cohorts open for Generative AI, RAG, Agentic AI & MCP Automation. Explore free training manuals below.",
        "Announcement Banner",
    ),
    ("announcement_enabled", "true", "Show Announcement Banner"),
    (
        "footer_text",
        "© 2026 Neural Nexus AI Institute. All rights reserved. Empowering the Future with Artificial Intelligence.",
        "Footer Text",
    ),
    (
        "courses_json",
        '[{"name":"AI and Data Science Programs","category":"Data Science","duration":"6 Months","summary":"Complete foundation from Python and Statistics to production ML and dashboards."},'
        '{"name":"Machine Learning","category":"Machine Learning","duration":"12 Weeks","summary":"Supervised, unsupervised, ensemble methods, feature engineering, and MLOps."},'
        '{"name":"Deep Learning","category":"Deep Learning","duration":"10 Weeks","summary":"ANN, CNN, RNN, LSTM, transformers, and GPU training pipelines in PyTorch."},'
        '{"name":"Generative AI","category":"Generative AI","duration":"10 Weeks","summary":"Prompt engineering, multimodal generation, evaluation, and enterprise safety."},'
        '{"name":"NLP and LLMs","category":"NLP and LLMs","duration":"12 Weeks","summary":"Modern NLP, embeddings, fine-tuning (LoRA/QLoRA), and inference optimization."},'
        '{"name":"RAG and Agentic AI","category":"RAG","duration":"10 Weeks","summary":"Vector search, hybrid retrieval, reranking, and autonomous multi-step agents."},'
        '{"name":"Time Series","category":"Time Series","duration":"8 Weeks","summary":"Forecasting with statistical models, ML ensembles, and neural sequence models."},'
        '{"name":"MCP and AI Automation","category":"MCP","duration":"8 Weeks","summary":"Build custom Model Context Protocol servers, tool integrations, and workflows."}]',
        "Featured Programs (JSON)",
    ),
]


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "category"


def checkpoint_db() -> None:
    """Flush WAL journal frames permanently into the main SQLite database file."""
    if not settings.DATABASE_PATH.exists():
        return
    conn = sqlite3.connect(str(settings.DATABASE_PATH), timeout=30.0, check_same_thread=False)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    finally:
        conn.close()


def _ensure_blob_columns(conn: sqlite3.Connection) -> None:
    """Safely migrate existing databases to store PDFs and cover images permanently inside SQLite."""
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(manuals)").fetchall()}
    if "pdf_data" not in cols:
        conn.execute("ALTER TABLE manuals ADD COLUMN pdf_data BLOB;")
    if "cover_image_data" not in cols:
        conn.execute("ALTER TABLE manuals ADD COLUMN cover_image_data BLOB;")


def _sync_manual_assets_with_db(conn: sqlite3.Connection) -> None:
    """Ensure every manual's PDF and cover image exist permanently in BOTH SQLite BLOBs and disk."""
    rows = conn.execute(
        "SELECT id, pdf_filename, pdf_data, cover_image_filename, cover_image_data FROM manuals"
    ).fetchall()
    for row in rows:
        # Sync PDF
        pdf_name = row["pdf_filename"]
        if pdf_name:
            pdf_file = (settings.MANUALS_STORAGE_DIR / pdf_name).resolve()
            if row["pdf_data"] is None and pdf_file.exists():
                raw = pdf_file.read_bytes()
                conn.execute(
                    "UPDATE manuals SET pdf_data = ?, pdf_size_bytes = ? WHERE id = ?",
                    (raw, len(raw), row["id"]),
                )
            elif row["pdf_data"] is not None and not pdf_file.exists():
                pdf_file.parent.mkdir(parents=True, exist_ok=True)
                pdf_file.write_bytes(row["pdf_data"])

        # Sync Cover Image
        cover_name = row["cover_image_filename"]
        if cover_name:
            cover_file = (settings.COVERS_STORAGE_DIR / cover_name).resolve()
            if row["cover_image_data"] is None and cover_file.exists():
                conn.execute(
                    "UPDATE manuals SET cover_image_data = ? WHERE id = ?",
                    (cover_file.read_bytes(), row["id"]),
                )
            elif row["cover_image_data"] is not None and not cover_file.exists():
                cover_file.parent.mkdir(parents=True, exist_ok=True)
                cover_file.write_bytes(row["cover_image_data"])


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    settings.ensure_directories()
    conn = sqlite3.connect(str(settings.DATABASE_PATH), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = FULL;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize schema, seed categories, settings, initial admin user, and starter manuals."""
    from app.auth import hash_password

    settings.ensure_directories()
    schema_sql = settings.SCHEMA_PATH.read_text(encoding="utf-8")

    with get_db() as conn:
        conn.executescript(schema_sql)
        _ensure_blob_columns(conn)

        # Seed 20 manual categories
        for idx, (cat_name, cat_desc) in enumerate(DEFAULT_CATEGORIES, start=1):
            conn.execute(
                """
                INSERT OR IGNORE INTO manual_categories (name, slug, description, display_order, is_active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (cat_name, slugify(cat_name), cat_desc, idx),
            )

        # Seed default website settings
        for key, value, label in DEFAULT_SETTINGS:
            conn.execute(
                """
                INSERT OR IGNORE INTO website_settings (setting_key, setting_value, setting_label)
                VALUES (?, ?, ?)
                """,
                (key, value, label),
            )

        # One-time initial admin user setup (only when table is empty)
        admin_count = conn.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0]
        if admin_count == 0:
            conn.execute(
                """
                INSERT INTO admin_users (username, password_hash, full_name, must_change_password)
                VALUES (?, ?, ?, 0)
                """,
                (
                    settings.ADMIN_INITIAL_USERNAME,
                    hash_password(settings.ADMIN_INITIAL_PASSWORD),
                    "Institute Administrator",
                ),
            )

        # Seed 6 attractive starter manuals with REAL PDF files and PNG covers (only when empty)
        manual_count = conn.execute("SELECT COUNT(*) FROM manuals").fetchone()[0]
        if manual_count == 0:
            _seed_starter_manuals(conn)

        # Guarantee all PDFs and cover images are saved permanently inside SQLite as well as on disk
        _sync_manual_assets_with_db(conn)

    checkpoint_db()


def _seed_starter_manuals(conn: sqlite3.Connection) -> None:
    starters = [
        {
            "code": "MAN-2026-001",
            "title": "Machine Learning Professional Manual",
            "short_description": "Complete Machine Learning syllabus covering supervised, unsupervised, ensembles, and Python projects.",
            "detailed_description": (
                "A comprehensive industry-oriented Machine Learning manual covering exploratory data analysis, "
                "feature engineering, regression, classification, clustering, gradient boosting ensembles, "
                "hyperparameter tuning, model evaluation, and end-to-end deployment patterns in Python."
            ),
            "category": "Machine Learning",
            "pages": 148,
            "level": "Intermediate",
            "accent": "#2563EB",
            "pub_date": "2026-11-15",
            "tags": "machine learning, scikit-learn, xgboost, regression, classification",
            "modules": [
                ("Foundations & Data Preparation", "Cleaning pipelines, scaling, encoding, leakage prevention, and train/validation splits."),
                ("Supervised Learning", "Linear models, logistic regression, SVMs, decision trees, random forests, and XGBoost."),
                ("Unsupervised Learning", "K-Means, hierarchical clustering, DBSCAN, PCA, and anomaly detection workflows."),
                ("Evaluation & Deployment", "ROC-AUC, precision-recall, cross-validation, monitoring drift, and API serving."),
            ],
        },
        {
            "code": "MAN-2026-002",
            "title": "Generative AI & Prompt Engineering Guide",
            "short_description": "Practical handbook for foundation models, structured prompting, safety guardrails, and multimodal apps.",
            "detailed_description": (
                "Designed for builders and analysts adopting Generative AI in production. Covers prompt patterns, "
                "structured JSON outputs, multimodal workflows, evaluation benchmarks, cost optimization, and "
                "enterprise governance guardrails."
            ),
            "category": "Generative AI",
            "pages": 124,
            "level": "Beginner",
            "accent": "#7C3AED",
            "pub_date": "2026-11-28",
            "tags": "generative ai, prompting, multimodal, llms, evaluation",
            "modules": [
                ("Modern Generative Models", "How transformers, diffusion models, and multimodal encoders work intuitively."),
                ("Structured Prompting", "Few-shot templates, system instructions, tool schemas, and deterministic JSON output."),
                ("Evaluation & Guardrails", "Hallucination detection, rubric-based evals, red-teaming, and privacy controls."),
            ],
        },
        {
            "code": "MAN-2026-003",
            "title": "RAG & Vector Search Architecture Manual",
            "short_description": "Design accurate Retrieval-Augmented Generation systems with chunking, hybrid search, and reranking.",
            "detailed_description": (
                "A deep engineering manual on building enterprise RAG systems. Includes document parsing, "
                "semantic chunking, embedding model selection, BM25 + vector hybrid retrieval, cross-encoder "
                "reranking, citation grounding, and latency tuning."
            ),
            "category": "RAG",
            "pages": 112,
            "level": "Advanced",
            "accent": "#06B6D4",
            "pub_date": "2026-12-05",
            "tags": "rag, vector database, embeddings, reranking, retrieval",
            "modules": [
                ("Document Ingestion & Chunking", "Layout-aware parsing, metadata enrichment, and sliding-window chunking."),
                ("Hybrid Retrieval", "Combining dense vector embeddings with sparse BM25 lexical matching."),
                ("Reranking & Grounding", "Cross-encoder rerankers, citation attribution, and faithfulness metrics."),
            ],
        },
        {
            "code": "MAN-2026-004",
            "title": "Agentic AI & MCP Automation Playbook",
            "short_description": "Build autonomous AI agents and custom Model Context Protocol (MCP) tool servers for automation.",
            "detailed_description": (
                "Learn to architect reliable multi-step AI agents that plan, call APIs, inspect tool outputs, "
                "and collaborate with humans safely. Features complete blueprints for custom MCP servers, "
                "memory layers, and enterprise workflow automation."
            ),
            "category": "MCP",
            "pages": 96,
            "level": "Advanced",
            "accent": "#2563EB",
            "pub_date": "2026-12-10",
            "tags": "mcp, agentic ai, tool calling, automation, workflows",
            "modules": [
                ("Agent Design Patterns", "ReAct loops, planner-executor architectures, and human-in-the-loop checkpoints."),
                ("Model Context Protocol (MCP)", "Defining tools, resources, schemas, auth, and transport layers cleanly."),
                ("Observability & Reliability", "Tracing, retry budgets, sandboxing, and deterministic test harnesses."),
            ],
        },
        {
            "code": "MAN-2026-005",
            "title": "Python Programming for AI & Data Science",
            "short_description": "From Python fundamentals and OOP to NumPy, Pandas, visualization, and clean project packaging.",
            "detailed_description": (
                "A structured beginner-to-intermediate manual establishing strong software engineering habits "
                "for AI and Data Science. Covers data structures, functional patterns, NumPy vectorization, "
                "Pandas wrangling, testing, and virtual environments."
            ),
            "category": "Python Programming",
            "pages": 164,
            "level": "Beginner",
            "accent": "#06B6D4",
            "pub_date": "2026-10-20",
            "tags": "python, numpy, pandas, oop, data science",
            "modules": [
                ("Core Python & OOP", "Types, comprehensions, iterators, decorators, classes, and error handling."),
                ("Data Stack Mastery", "Vectorized NumPy arrays, Pandas joins/aggregations, and exploratory plotting."),
                ("Engineering Essentials", "Project layout, typing, logging, unit tests, and reproducible environments."),
            ],
        },
        {
            "code": "MAN-2026-006",
            "title": "Time Series Forecasting & Financial Analytics",
            "short_description": "Forecast demand, prices, and KPIs using ARIMA, Prophet, ML features, and deep LSTM models.",
            "detailed_description": (
                "Practical manual connecting classical econometrics and modern machine learning for time-series "
                "forecasting. Covers seasonality decomposition, stationarity, backtesting, lag features, and "
                "real financial analytics case studies."
            ),
            "category": "Time Series",
            "pages": 132,
            "level": "Intermediate",
            "accent": "#7C3AED",
            "pub_date": "2026-11-02",
            "tags": "time series, forecasting, arima, lstm, financial analytics",
            "modules": [
                ("Time Series Decomposition", "Trend, seasonality, autocorrelation, stationarity, and ADF testing."),
                ("Statistical & ML Forecasting", "SARIMAX, exponential smoothing, lag features, and rolling backtests."),
                ("Financial & Demand Case Studies", "Volatility estimation, anomaly alerts, and forecast uncertainty intervals."),
            ],
        },
    ]

    for item in starters:
        cat_row = conn.execute(
            "SELECT id, name FROM manual_categories WHERE name = ?", (item["category"],)
        ).fetchone()
        cat_id = cat_row["id"] if cat_row else None
        cat_name = cat_row["name"] if cat_row else item["category"]

        cover_filename = f"{item['code'].lower()}_cover.png"
        pdf_filename = f"{item['code'].lower()}.pdf"
        cover_path = settings.COVERS_STORAGE_DIR / cover_filename
        pdf_path = settings.MANUALS_STORAGE_DIR / pdf_filename
        generate_cover_image(
            cover_path,
            item["title"],
            cat_name,
            item["level"],
            item["accent"],
        )
        size_bytes = generate_sample_pdf(
            pdf_path,
            item["title"],
            cat_name,
            item["level"],
            item["short_description"],
            item["modules"],
        )
        cover_bytes = cover_path.read_bytes() if cover_path.exists() else None
        pdf_bytes = pdf_path.read_bytes() if pdf_path.exists() else None

        conn.execute(
            """
            INSERT INTO manuals (
                manual_code, title, short_description, detailed_description,
                category_id, category_name_snapshot, page_count, difficulty_level,
                author, cover_image_filename, cover_image_data, pdf_filename, pdf_original_name,
                pdf_size_bytes, pdf_data, publication_date, tags, status, download_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Published', 0)
            """,
            (
                item["code"],
                item["title"],
                item["short_description"],
                item["detailed_description"],
                cat_id,
                cat_name,
                item["pages"],
                item["level"],
                "Neural Nexus AI Institute",
                cover_filename,
                cover_bytes,
                pdf_filename,
                f"{slugify(item['title'])}.pdf",
                size_bytes,
                pdf_bytes,
                item["pub_date"],
                item["tags"],
            ),
        )
