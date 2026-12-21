"""CAS parsing. Fake statements are built from casparser's own data types, so a change in the
library's output shape breaks these tests rather than production."""

import json
from decimal import Decimal

import pytest
from casparser.exceptions import CASParseError, HeaderParseError, IncorrectPasswordError
from casparser.types import (
    CASData,
    DematAccount,
    DematOwner,
    Equity,
    Folio,
    InvestorInfo,
    MutualFund,
    NSDLCASData,
    Scheme,
    SchemeValuation,
    StatementPeriod,
)

from conifer.ingest.cas import MAX_CAS_BYTES, CasError, CasParseError, parse_cas

PDF = b"%PDF-1.7 fake"
INVESTOR = InvestorInfo(
    name="Asha Rao", email="asha@example.com", address="12 MG Road, Bengaluru", mobile="+919800000000"
)
PERIOD = StatementPeriod(**{"from": "01-Jan-1990", "to": "30-Nov-2026"})


def scheme(name, isin, value, close=10):
    return Scheme(
        scheme=name,
        rta_code="X",
        rta="CAMS",
        isin=isin,
        open=Decimal(0),
        close=Decimal(close),
        close_calculated=Decimal(close),
        transactions=[],
        valuation=SchemeValuation(date="30-Nov-2026", nav=Decimal(10), value=Decimal(value)),
    )


def cams(*schemes, **extra):
    folios = [Folio(folio="1234567/89", amc="AMC", PAN="ABCDE1234F", schemes=list(schemes))]
    return CASData(
        statement_period=PERIOD,
        folios=folios,
        investor_info=INVESTOR,
        cas_type="DETAILED",
        file_type="CAMS",
        **extra,
    )


def run(statement, master, password="pw"):
    return parse_cas(PDF, password, master, reader=lambda _d, _p: statement)


def test_cams_holdings_are_matched_labelled_and_sorted_by_value(master):
    r = run(
        cams(
            scheme("SBI Small Cap Fund Regular Growth", "INF200K01T28", 50_000),
            scheme("Parag Parikh Flexi Cap Fund - Direct Plan Growth", "INF879O01027", 150_000),
        ),
        master,
    )
    assert r.source == "CAMS" and r.statementDate == "30-Nov-2026"
    assert [(h.isin, h.variant, h.group, h.value) for h in r.holdings] == [
        ("INF879O01027", "Direct · Growth", "Flexi cap", 150_000),
        ("INF200K01T28", "Regular · Growth", "Small cap", 50_000),
    ]
    assert r.unmatched == [] and r.skipped == [] and r.warnings == []


def test_same_fund_in_two_folios_is_added_up(master):
    r = run(cams(scheme("PPFAS", "INF879O01027", 100), scheme("PPFAS again", "INF879O01027", 250)), master)
    assert len(r.holdings) == 1 and r.holdings[0].value == 350


def test_redeemed_and_zero_value_schemes_are_left_out(master):
    r = run(cams(scheme("Sold", "INF200K01T28", 0, close=0), scheme("Kept", "INF879O01027", 10)), master)
    assert [h.isin for h in r.holdings] == ["INF879O01027"]


def test_line_without_isin_is_matched_by_exact_name(master):
    r = run(cams(scheme("Parag Parikh Flexi Cap Fund - Direct Plan Growth", None, 500)), master)
    assert r.holdings[0].isin == "INF879O01027"


def test_line_without_isin_or_option_asks_the_user(master):
    r = run(cams(scheme("SBI SMALL CAP FUND - REGULAR", None, 88_400)), master)
    assert r.holdings == []
    (u,) = r.unmatched
    assert u.reason == "plan_or_option_missing" and u.value == 88_400
    assert {c.variant for c in u.candidates} == {"Regular · Growth", "Regular · IDCW"}


def test_isin_missing_from_database_asks_the_user(master):
    r = run(cams(scheme("Brand new fund", "INF999Z01019", 1_000)), master)
    assert r.unmatched[0].reason == "no_match" and r.unmatched[0].candidates == []


def test_demat_statement_stocks_funds_and_bonds(master):
    owner = DematOwner(name="Asha Rao", PAN="ABCDE1234F")
    acct = DematAccount(
        name="Broker",
        type="CDSL",
        dp_id="12345678",
        client_id="00001111",
        folios=0,
        balance=Decimal(0),
        owners=[owner],
        equities=[
            Equity(
                name="HDFC BANK LTD",
                isin="INE040A01034",
                num_shares=Decimal(50),
                price=Decimal(1936),
                value=Decimal(96_800),
            ),
            Equity(
                name="INFOSYS", isin="INE009A01021", num_shares=Decimal(0), price=Decimal(1), value=Decimal(0)
            ),
        ],
        mutual_funds=[
            MutualFund(
                name="HDFC GOLD ETF",
                isin="INF179K01CN1",
                balance=Decimal(900),
                nav=Decimal(60),
                value=Decimal(54_000),
            )
        ],
        bonds=[{"name": "SOME BANK NCD", "isin": "INE001A07SC1", "num_bonds": 2, "value": 200_000}],
    )
    data = NSDLCASData(
        accounts=[acct],
        statement_period=PERIOD,
        investor_info=INVESTOR,
        file_type="CDSL",
        nps={"pran": "XXXX1234", "value": 75_000, "schemes": []},
    )
    r = run(data, master)
    assert r.source == "CDSL"
    assert [(h.kind, h.name, h.group) for h in r.holdings] == [
        ("stock", "HDFC BANK LIMITED", "Stocks"),
        ("etf", "HDFC GOLD ETF", "Gold"),
    ]
    assert {(s.kind, s.count, s.value) for s in r.skipped} == {("bond", 1, 200_000), ("nps", 1, 75_000)}


def test_no_personal_data_leaves_the_parser(master):
    r = run(cams(scheme("PPFAS", "INF879O01027", 100)), master)
    text = json.dumps(r.to_dict())
    for secret in ("Asha", "asha@example.com", "ABCDE1234F", "MG Road", "9800000000", "1234567/89"):
        assert secret not in text


def test_parse_warnings_and_summary_statements_are_flagged(master):
    r = run(cams(scheme("PPFAS", "INF879O01027", 100), parse_warnings=["row mismatch"]), master)
    assert "didn't add up" in r.warnings[0]
    summary = cams(scheme("PPFAS", "INF879O01027", 100)).model_copy(update={"cas_type": "SUMMARY"})
    assert any("summary" in w for w in run(summary, master).warnings)


@pytest.mark.parametrize(
    ("exc", "kind"),
    [
        (IncorrectPasswordError("Incorrect PDF password!"), CasError.WRONG_PASSWORD),
        (HeaderParseError("bad header"), CasError.UNSUPPORTED),
        (CASParseError("Could not identify the CAS issuer."), CasError.UNSUPPORTED),
        (ValueError("something odd"), CasError.UNREADABLE),
    ],
)
def test_library_errors_map_to_explainable_kinds(master, exc, kind):
    def reader(_d, _p):
        raise exc

    with pytest.raises(CasParseError) as e:
        parse_cas(PDF, "pw", master, reader=reader)
    assert e.value.kind == kind


def test_not_a_pdf_and_too_large_are_rejected_before_parsing(master):
    with pytest.raises(CasParseError) as e:
        parse_cas(b"hello", "pw", master, reader=lambda *_: pytest.fail("parser should not run"))
    assert e.value.kind == CasError.UNREADABLE
    with pytest.raises(CasParseError) as e:
        parse_cas(b"%PDF" + b"0" * MAX_CAS_BYTES, "pw", master, reader=lambda *_: pytest.fail("no"))
    assert e.value.kind == CasError.TOO_LARGE


def test_statement_with_nothing_held_is_empty(master):
    with pytest.raises(CasParseError) as e:
        run(cams(scheme("Sold", "INF879O01027", 0, close=0)), master)
    assert e.value.kind == CasError.EMPTY


def test_debenture_held_as_demat_equity_is_left_out_as_a_bond(master):
    acct = DematAccount(
        name="Broker",
        type="NSDL",
        dp_id="IN300000",
        client_id="00001111",
        folios=0,
        balance=Decimal(0),
        owners=[DematOwner(name="Asha Rao", PAN="ABCDE1234F")],
        equities=[
            Equity(
                name="HDFC BANK LTD",
                isin="INE040A01034",
                num_shares=Decimal(10),
                price=Decimal(1750),
                value=Decimal(17_500),
            ),
            Equity(
                name="SOME BANK NCD 2030",
                isin="INE001A07SC1",
                num_shares=Decimal(1),
                price=Decimal(1000),
                value=Decimal(1_000),
            ),
        ],
        mutual_funds=[],
        bonds=[],
    )
    data = NSDLCASData(accounts=[acct], statement_period=PERIOD, investor_info=INVESTOR, file_type="NSDL")
    r = run(data, master)
    assert [h.isin for h in r.holdings] == ["INE040A01034"]
    assert r.unmatched == []
    assert {s.kind: s.value for s in r.skipped} == {"bond": 1_000}


def test_depository_folio_section_and_demat_units_are_told_apart(master):
    owner = DematOwner(name="Asha Rao", PAN="ABCDE1234F")
    gold = MutualFund(
        name="HDFC GOLD ETF", isin="INF179K01CN1", balance=Decimal(10), nav=Decimal(60), value=Decimal(600)
    )
    ppfas = MutualFund(
        name="PARAG PARIKH FLEXI CAP",
        isin="INF879O01027",
        balance=Decimal(10),
        nav=Decimal(90),
        value=Decimal(900),
    )
    demat = DematAccount(
        name="Broker", type="NSDL Demat Account", dp_id="IN300000", client_id="10000001", folios=0,
        balance=Decimal(0), owners=[owner], equities=[], mutual_funds=[gold],
    )  # fmt: skip
    folios = DematAccount(
        name="Mutual Fund Folios", type="Mutual Fund Folios", folios=1, balance=Decimal(0), owners=[owner],
        equities=[], mutual_funds=[ppfas],
    )  # fmt: skip
    data = NSDLCASData(
        accounts=[demat, folios], statement_period=PERIOD, investor_info=INVESTOR, file_type="NSDL"
    )
    r = run(data, master)
    held = {h.isin: (h.held, bool(h.account)) for h in r.holdings}
    assert held == {"INF179K01CN1": ("demat", True), "INF879O01027": ("folio", False)}
    assert len(r.owners) == 1
    text = json.dumps(r.to_dict())
    for secret in ("ABCDE1234F", "IN300000", "10000001", "Asha"):
        assert secret not in text
