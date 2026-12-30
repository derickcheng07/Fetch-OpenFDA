import pandas as pd
import streamlit as st
from sqlalchemy import text

from src.config import get_openfda_api_key
from src.implementation import get_drug_data
from src.openfda_client import OPENFDA_MAX_LIMIT, OPENFDA_MAX_SKIP
from src.table_loader import get_engine, load_to_postgres

MAX_RAW_REPORTS = OPENFDA_MAX_SKIP + OPENFDA_MAX_LIMIT

st.set_page_config(
    page_title="Fetch OpenFDA",
    layout="wide",
)

st.title("Fetch OpenFDA")
st.caption(
    "PostgreSQL-backed FAERS viewer. Reporting counts reflect spontaneous reports "
    "(subject to underreporting, stimulated reporting, and confounding by indication) "
    "and are not true clinical incidence rates."
)


def load_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    engine = get_engine()
    with engine.connect() as conn:
        reports_df = pd.read_sql(
            text(
                "SELECT safety_report_id, receive_date, patient_age_yrs, "
                "patient_sex, is_serious FROM reports ORDER BY receive_date DESC NULLS LAST"
            ),
            conn,
        )
        drugs_df = pd.read_sql(
            text(
                "SELECT safety_report_id, standard_generic, reported_drug_name "
                "FROM report_drugs ORDER BY safety_report_id"
            ),
            conn,
        )
        reactions_df = pd.read_sql(
            text(
                "SELECT safety_report_id, adverse_event_pt "
                "FROM report_reactions ORDER BY safety_report_id, adverse_event_pt"
            ),
            conn,
        )
    return reports_df, drugs_df, reactions_df


with st.sidebar:
    st.header("Fetch OpenFDA")
    api_key_active = get_openfda_api_key() is not None
    st.caption(
        "openFDA API key: loaded from .env"
        if api_key_active
        else "openFDA API key: not set (1,000 req/day limit)"
    )

    with st.form("fetch_form"):
        generic_input = st.text_input("Generic name", placeholder="tirzepatide")
        brand_input = st.text_input("Brand name", placeholder="mounjaro")
        max_records = st.number_input(
            "Max raw reports",
            min_value=1,
            max_value=MAX_RAW_REPORTS,
            value=100,
            step=50,
            help=f"Caps raw FAERS reports fetched (openFDA skip cap allows up to {MAX_RAW_REPORTS:,}).",
        )
        force_refresh = st.checkbox("Force refresh from openFDA API", value=True)
        submitted = st.form_submit_button("Fetch & Load into Postgres")

    if submitted:
        gen = generic_input.strip()
        brand = brand_input.strip()
        if not gen or not brand:
            st.error("Enter both a generic name and a brand name.")
        else:
            with st.spinner(f"Fetching {gen} ({brand}) from openFDA..."):
                try:
                    fetched_df = get_drug_data(
                        gen,
                        brand,
                        max_records=int(max_records),
                        force_refresh=force_refresh,
                    )
                    if fetched_df.empty:
                        st.warning(f"No primary-suspect reports found for {gen} ({brand}).")
                    else:
                        load_to_postgres(fetched_df)
                        st.success(
                            f"Loaded {fetched_df['safety_report_id'].nunique()} suspect reports "
                            f"({len(fetched_df)} raw reaction rows) for {gen}."
                        )
                        st.rerun()
                except Exception as exc:
                    st.error(f"Fetch/load failed: {exc}")

    if st.button("Refresh from Postgres"):
        st.rerun()


try:
    reports_df, drugs_df, reactions_df = load_tables()
except Exception as exc:
    st.error(f"Could not connect to PostgreSQL: {exc}")
    st.stop()

if reports_df.empty:
    st.info("No reports are loaded in fda_monitor yet. Use the sidebar to fetch a drug from openFDA.")
    st.stop()

available_drugs = sorted(drugs_df["standard_generic"].dropna().unique().tolist())
with st.sidebar:
    st.divider()
    st.header("Filters")
    selected_drugs = st.multiselect(
        "Filter by standard generic",
        options=available_drugs,
        default=available_drugs,
    )
    serious_only = st.checkbox("Serious reports only", value=False)
    search_reaction = st.text_input("Search reaction term", placeholder="NAUSEA")

filtered_drugs = drugs_df[drugs_df["standard_generic"].isin(selected_drugs)] if selected_drugs else drugs_df.iloc[0:0]
matching_ids = set(filtered_drugs["safety_report_id"])
filtered_reports = reports_df[reports_df["safety_report_id"].isin(matching_ids)]
if serious_only:
    filtered_reports = filtered_reports[filtered_reports["is_serious"] == True]

report_ids_after_filters = set(filtered_reports["safety_report_id"])
filtered_drugs = filtered_drugs[filtered_drugs["safety_report_id"].isin(report_ids_after_filters)]
filtered_reactions = reactions_df[reactions_df["safety_report_id"].isin(report_ids_after_filters)]
if search_reaction.strip():
    term = search_reaction.strip().upper()
    filtered_reactions = filtered_reactions[
        filtered_reactions["adverse_event_pt"].str.upper().str.contains(term, na=False)
    ]

serious_count = int(filtered_reports["is_serious"].sum()) if not filtered_reports.empty else 0
serious_pct = (serious_count / len(filtered_reports) * 100.0) if not filtered_reports.empty else 0.0

col1, col2, col3, col4 = st.columns(4)
col1.metric("Unique Reports", f"{len(filtered_reports):,}")
col2.metric("Drug Entries", f"{len(filtered_drugs):,}")
col3.metric("Reaction Entries", f"{len(filtered_reactions):,}")
col4.metric("Serious Reports", f"{serious_count:,} ({serious_pct:.1f}%)")

tab_reports, tab_drugs, tab_reactions = st.tabs(["Reports", "Report Drugs", "Report Reactions"])

with tab_reports:
    st.dataframe(filtered_reports, use_container_width=True, hide_index=True)
    st.download_button(
        "Download reports CSV",
        data=filtered_reports.to_csv(index=False).encode("utf-8"),
        file_name="reports.csv",
        mime="text/csv",
    )

with tab_drugs:
    st.dataframe(filtered_drugs, use_container_width=True, hide_index=True)
    st.download_button(
        "Download report_drugs CSV",
        data=filtered_drugs.to_csv(index=False).encode("utf-8"),
        file_name="report_drugs.csv",
        mime="text/csv",
    )

with tab_reactions:
    if not filtered_reactions.empty:
        top_reactions = (
            filtered_reactions["adverse_event_pt"]
            .value_counts()
            .head(15)
            .sort_values(ascending=True)
        )
        st.subheader("Top 15 Reported MedDRA Preferred Terms (raw report counts)")
        st.bar_chart(top_reactions, horizontal=True)
    st.dataframe(filtered_reactions, use_container_width=True, hide_index=True)
    st.download_button(
        "Download report_reactions CSV",
        data=filtered_reactions.to_csv(index=False).encode("utf-8"),
        file_name="report_reactions.csv",
        mime="text/csv",
    )
