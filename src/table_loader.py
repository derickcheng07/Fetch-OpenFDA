import pandas as pd
from sqlalchemy import Engine, MetaData, Table, URL, create_engine
from sqlalchemy.dialects.postgresql import insert
from src.config import get_pg_config
from pathlib import Path
from typing import List, Optional, Any, Dict


def get_engine() -> Engine:
    cfg = get_pg_config()
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["username"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["database"],
    )
    return create_engine(url)

def split_dataframe(df: pd.DataFrame):
    reports_df = df[["safety_report_id","receive_date","patient_age_yrs","patient_sex", "is_serious"]].copy().drop_duplicates(subset= "safety_report_id", keep= 'last')
    drugs_df = df[["safety_report_id","standard_generic", "reported_drug_names"]].copy().drop_duplicates(subset= ["safety_report_id","standard_generic"], keep= 'last').rename(columns={"reported_drug_names": "reported_drug_name"})
    reactions_df = df[["safety_report_id", "adverse_event_pt"]].copy().drop_duplicates(subset= ["safety_report_id",  "adverse_event_pt"], keep= 'last')
    return(reports_df,drugs_df,reactions_df)

def dvalide_check(df: pd.DataFrame):
    valid_values = (df.astype(object).where(df.notna(), None)).to_dict('records')
    return valid_values

def load_to_postgres(df: pd.DataFrame):
    reports_df,drugs_df,reactions_df= split_dataframe(df) #fetch required data
    rpts = dvalide_check(reports_df)
    drgs = dvalide_check(drugs_df)
    rxns = dvalide_check(reactions_df)  #remove duplicates and converts n/a to None
    engine = get_engine()
    metadata = MetaData()
    reports = Table("reports", metadata, autoload_with=engine)
    report_drugs = Table("report_drugs", metadata, autoload_with=engine)
    report_reactions = Table("report_reactions", metadata, autoload_with=engine)

    with engine.connect() as connection:
        with connection.begin():
            if rpts:
                connection.execute(insert(reports).on_conflict_do_nothing(index_elements=["safety_report_id"]),rpts)
            if drgs:
                connection.execute(insert(report_drugs).on_conflict_do_nothing(index_elements=["safety_report_id","standard_generic"]),drgs)
            if rxns:
                connection.execute(insert(report_reactions).on_conflict_do_nothing(index_elements=["safety_report_id","adverse_event_pt"]),rxns)