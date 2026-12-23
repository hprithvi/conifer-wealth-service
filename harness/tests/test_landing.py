"""The landing page's privacy statements, checked against what the schema can actually hold."""

import re
from pathlib import Path

from conifer_harness import landing, landing_sample
from conifer_harness.interest import AUDIENCES
from conifer_harness.landing_charts import hero_art

DB = Path(__file__).parents[2] / "backend" / "conifer" / "db"
CLIENT_TABLES = ("clients", "portfolios", "holdings", "runs", "user_settings")
HERO_WORDS = (
    landing.HEADLINE,
    landing.HERO_SUPPORT,
    *landing.QUESTIONS.values(),
)


def columns(tables=CLIENT_TABLES) -> dict[str, set[str]]:
    """Every column these tables can have, from create table and add column."""
    sql = "\n".join(p.read_text() for p in sorted(DB.glob("*.sql")))
    sql = re.sub(r"--[^\n]*", "", sql)
    out: dict[str, set[str]] = {}
    for m in re.finditer(r"create table if not exists (?:public\.)?(\w+) \((.*?)\n\);", sql, re.S):
        cols = set()
        for line in m.group(2).split(",\n"):
            word = line.strip().split(" ")[0]
            if word and word not in ("constraint", "primary", "unique", "check"):
                cols.add(word)
        out[m.group(1)] = cols
    for m in re.finditer(r"alter table (?:public\.)?(\w+) add column if not exists (\w+)", sql):
        out.setdefault(m.group(1), set()).add(m.group(2))
    return {t: c for t, c in out.items() if t in tables}


def test_holdings_store_only_isin_and_weight():
    assert columns()["holdings"] == {"portfolio_id", "isin", "weight"}


def test_no_table_can_hold_personal_or_statement_details():
    forbidden = {
        "pan",
        "name",
        "email",
        "phone",
        "address",
        "folio",
        "units",
        "value",
        "amount",
        "password",
        "file",
        "dob",
        "dp",
        "demat",
    }
    for table, cols in columns().items():
        bad = {c for c in cols if forbidden & set(c.split("_"))}
        assert not bad, (table, bad)


def test_client_tables_are_the_ones_described():
    assert set(columns()) == set(CLIENT_TABLES)
    assert columns()["clients"] >= {"nickname", "owner_id"}
    assert "label" in columns()["portfolios"]


def test_landing_tables_hold_only_what_the_page_says():
    tags = {"id", "audience", "campaign", "variant", "created_at"}
    found = columns(("landing_events", "access_requests"))
    assert found["landing_events"] == tags | {"event"}
    assert found["access_requests"] == tags | {"email", "role", "note"}
    for word in ("email", "role", "note", "link", "12 months"):
        assert word in landing.REQUEST_STORED
    details = " ".join(landing.PRIVACY_REQUESTS)
    assert "campaign tags" in details and "12 months" in details and "IP address" in details


def test_both_versions_are_complete_and_dont_promise_branding():
    assert set(landing.QUESTIONS) == set(AUDIENCES)
    assert set(landing.PRIVACY_LEADS) == set(AUDIENCES)
    for words in (landing.QUESTIONS, landing.PRIVACY_LEADS):
        assert not re.search("advi[sc]e|advisory", words["distributor"], re.I)
    pairs = [*landing.INSIGHTS, *landing.STEPS]
    words = " ".join([*HERO_WORDS, *(x for p in pairs for x in p)]).lower()
    assert "white-label" not in words and "your logo" not in words and "your brand" not in words


def test_the_widget_never_names_a_real_product():
    names = " ".join(h.label for h in landing.MIX_HOLDINGS)
    real = (
        "HDFC|ICICI|SBI|Motilal|Parag|Tata|DSP|Nippon|Nifty|Reliance|Infosys|TCS|Consultancy|Hindustan|"
        "Unilever|Maruti|Suzuki|ONGC|Oil|Airtel|Bharti|Titan|Pharmaceutical|S&P"
    )
    assert not re.search(real, names, re.I)
    assert not re.search(r"IN[EF][0-9A-Z]{9}", names)


def test_the_widget_list_is_sound():
    for values in zip(*[(h.isin, h.name) for h in landing.MIX_HOLDINGS], strict=True):
        assert len(set(values)) == len(landing.MIX_HOLDINGS)
    assert len(set(landing.MIX_START)) == 5 and max(landing.MIX_START) < len(landing.MIX_HOLDINGS)
    assert "Gold ETF" in [landing.MIX_HOLDINGS[k].kind for k in landing.MIX_START]


def test_the_message_is_insight_not_a_document():
    pairs = [*landing.INSIGHTS, *landing.STEPS]
    titles = [landing.MIX_TITLE, landing.INSIGHTS_TITLE, landing.INSIGHTS_CLOSE, landing.STEPS_TITLE]
    words = " ".join([*HERO_WORDS, *titles, *(x for p in pairs for x in p)])
    assert not re.search(r"hand the client|\bCAS\b|\bPDF\b", words, re.I)


def test_privacy_text_matches():
    stored = " ".join(landing.PRIVACY_STORED)
    assert "only its ISIN" in stored and "percentage weight" in stored
    for claim in (
        "only each holding's ISIN and its percentage allocation",
        "nickname",
        "CAS itself is never",
    ):
        assert claim in landing.PRIVACY_TEXT
    never = " ".join(landing.PRIVACY_NOT_STORED)
    for item in ("CAS PDF", "password", "PAN", "units held", "rupee values"):
        assert item in never


def test_cas_reading_logs_nothing():
    root = Path(__file__).parents[2]
    files = (
        "backend/conifer/ingest/cas.py",
        "backend/conifer/ingest/merge.py",
        "harness/conifer_harness/cas_flow.py",
    )
    for f in files:
        src = (root / f).read_text()
        assert not re.search(r"\bimport logging|\blogger\b|\bprint\(|\bopen\(|write_", src), f


def test_sample_portfolios_are_random_draws_that_add_up():
    a, b = landing.sample_portfolios()
    assert a != b and landing.sample_portfolios() == (a, b)  # random, but the same on every visit
    for p in (a, b):
        assert abs(sum(p.values()) - 1) < 1e-9 and min(p.values()) >= 0.05
        kinds = [k for isin in p for k, pool in landing.SAMPLE_POOL.items() if isin in pool]
        assert sorted(kinds) == ["etf", "fund", "fund", "fund", "stock"]
    assert landing.sample_portfolios(1) != (a, b)
    assert "randomly generated" in landing.SAMPLE_NOTE and "not recommendations" in landing.SAMPLE_NOTE


def test_the_hero_is_a_drawing_without_figures():
    art = hero_art()
    for name in ("One holds", "Nine fall together"):
        assert name in art
    assert not re.search(r">[^<]*\d[^<]*<", art)
    folder = Path(__file__).parents[1] / "static" / "landing"
    assert "app/static/landing/falling-together.svg" in art
    assert "<text" not in (folder / "falling-together.svg").read_text()
    assert landing_sample.PAGE_FILE.read_bytes().startswith(b"\x89PNG")
    assert landing_sample.PAGE_FILE.stat().st_size < 600_000


def test_cas_screenshots_exist_and_are_small():
    folder = Path(__file__).parents[1] / "static" / "cas"
    for section, images in landing.CAS_IMAGES.items():
        assert section in landing.CAS_STEPS
        for name, _, _ in images:
            assert (folder / name).stat().st_size < 400_000
