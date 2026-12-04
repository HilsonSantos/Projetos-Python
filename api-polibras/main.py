import json
import os
from datetime import datetime, timedelta, timezone
from itertools import chain

import requests
from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    String,
    Table,
    text,
)

from database import get_oracle_engine

BATCH_SIZE = 1000
LOCAL_TIMEZONE = timezone(timedelta(hours=-4))
DEFAULT_DATETIME = datetime(1900, 1, 1, tzinfo=LOCAL_TIMEZONE)

BLANKABLE_TEXT_COLUMNS = {
    "NROPEDIDOWEB",
    "NROPEDIDOAFV",
    "JUSTIFICATIVA",
    "OBSERVACAO",
}
TEXT_COLUMN_LIMITS = {
    "NKEY": 50,
    "NROPEDIDOWEB": 20,
    "NROPEDIDOAFV": 10,
    "JUSTIFICATIVA": 100,
    "OBSERVACAO": 100,
}


def create_oracle_table() -> Table:
    """Describe the Oracle target using the supplied CREATE TABLE DDL."""
    return Table(
        "CARGA_CHECKINCHECKUP",
        MetaData(),
        Column("NID", Numeric(10, 0), nullable=False),
        Column("NKEY", String(50), nullable=False),
        Column("SEQPESSOA", Numeric(10, 0), nullable=False),
        Column("NROREPRESENTANTE", Numeric(10, 0), nullable=False),
        Column("CHECKINDTAHOR", DateTime(timezone=True), nullable=False),
        Column("CHECKINLATITUDE", Numeric(10, 7), nullable=False),
        Column("CHECKINLONGITUDE", Numeric(10, 7), nullable=False),
        Column("CHECKUPDTAHOR", DateTime(timezone=True), nullable=False),
        Column("CHECKUPLATITUDE", Numeric(10, 7), nullable=False),
        Column("CHECKUPLONGITUDE", Numeric(10, 7), nullable=False),
        Column("PEDIDO", Numeric(1, 0), nullable=False),
        Column("NROPEDIDOWEB", String(20), nullable=False),
        Column("NROPEDIDOAFV", String(10), nullable=False),
        Column("JUSTIFICATIVA", String(100), nullable=False),
        Column("OBSERVACAO", String(100), nullable=False),
        Column("DHEXPORTACAO", DateTime(timezone=True), nullable=False),
        PrimaryKeyConstraint("NID", "NKEY"),
        schema=os.getenv("ORACLE_SCHEMA") or None,
    )


def parse_api_datetime(value, field_name: str) -> datetime:
    if not value:
        raise ValueError(f"A API não retornou o campo obrigatório {field_name}.")
    if isinstance(value, datetime):
        result = value
    else:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        result = result.replace(tzinfo=LOCAL_TIMEZONE)
    return result


def find_task(tasks: list[dict], sequence: int) -> dict | None:
    return next(
        (task for task in tasks if task.get("sequence") == sequence),
        None,
    )


def task_location(task: dict | None) -> tuple[datetime, object, object]:
    if not task:
        return DEFAULT_DATETIME, 0, 0

    answer = task.get("answer") or {}
    location = answer.get("location") or {}
    start = parse_api_datetime(task.get("start_date"), "task.start_date")
    return start, location.get("latitude", 0), location.get("longitude", 0)


def api_record_to_oracle_row(record: dict) -> dict:
    data = record.get("data") or {}
    tasks = data.get("task") or []
    customer = data.get("customer") or {}
    user = data.get("user") or {}

    checkin_datetime, checkin_lat, checkin_lon = task_location(
        find_task(tasks, 1)
    )
    checkup_datetime, checkup_lat, checkup_lon = task_location(
        find_task(tasks, 5)
    )

    order_task = find_task(tasks, 2)
    order_answer = (order_task or {}).get("answer") or {}

    justification = ""
    observation = ""
    for sequence in (3, 4):
        task = find_task(tasks, sequence)
        if task:
            answer = task.get("answer") or {}
            selected = answer.get("selected") or {}
            label = str(selected.get("label") or "")
            content = str(answer.get("content") or "")
            justification = str(task.get("name") or "")
            observation = f"{label}-{content}" if content else label

    return {
        "NID": record.get("id"),
        "NKEY": record.get("key"),
        "SEQPESSOA": customer.get("id"),
        "NROREPRESENTANTE": user.get("id"),
        "CHECKINDTAHOR": checkin_datetime,
        "CHECKINLATITUDE": checkin_lat,
        "CHECKINLONGITUDE": checkin_lon,
        "CHECKUPDTAHOR": checkup_datetime,
        "CHECKUPLATITUDE": checkup_lat,
        "CHECKUPLONGITUDE": checkup_lon,
        "PEDIDO": int(order_task is not None),
        "NROPEDIDOWEB": str(order_answer.get("codigo") or ""),
        "NROPEDIDOAFV": str(order_answer.get("numero_polibras") or ""),
        "JUSTIFICATIVA": justification,
        "OBSERVACAO": observation,
        "DHEXPORTACAO": parse_api_datetime(
            record.get("exported_at"), "exported_at"
        ),
    }


def normalize_and_validate(row: dict, row_number: int, empty_counts: dict) -> dict:
    result = dict(row)
    for column in BLANKABLE_TEXT_COLUMNS:
        if result[column] is None or result[column] == "":
            result[column] = " "
            empty_counts[column] += 1

    for column, value in result.items():
        if value is None or value == "":
            raise ValueError(
                f"O registro {row_number} tem valor nulo/vazio na coluna "
                f"obrigatória {column}. A transação será cancelada."
            )

        max_length = TEXT_COLUMN_LIMITS.get(column)
        if max_length and isinstance(value, str) and len(value) > max_length:
            raise ValueError(
                f"O registro {row_number} excede o limite de {max_length} "
                f"caracteres da coluna {column}. A transação será cancelada."
            )

    return result


def create_insert_if_missing_statement(engine, table):
    """Build an Oracle MERGE that inserts only keys not already in the table."""
    preparer = engine.dialect.identifier_preparer
    table_name = preparer.format_table(table)
    columns = list(table.columns)
    column_names = [preparer.format_column(column) for column in columns]
    source_values = ", ".join(
        f":{column.name} AS {preparer.format_column(column)}" for column in columns
    )
    key_predicates = " AND ".join(
        f"TGT.{preparer.format_column(column)} = SRC.{preparer.format_column(column)}"
        for column in table.primary_key.columns
    )
    source_insert_values = ", ".join(
        f"SRC.{preparer.format_column(column)}" for column in columns
    )
    sql = f"""
        MERGE INTO {table_name} TGT
        USING (SELECT {source_values} FROM DUAL) SRC
        ON ({key_predicates})
        WHEN NOT MATCHED THEN
            INSERT ({", ".join(column_names)})
            VALUES ({source_insert_values})
    """
    return text(sql)


def insert_batches(batches) -> dict:
    empty_counts = {column: 0 for column in BLANKABLE_TEXT_COLUMNS}
    rows_read = 0
    rows_inserted = 0
    batch_iterator = iter(batches)
    first_batch = next(batch_iterator, None)

    if first_batch is not None:
        target_table = create_oracle_table()
        oracle_engine = get_oracle_engine()
        merge_statement = create_insert_if_missing_statement(oracle_engine, target_table)
        with oracle_engine.begin() as oracle_connection:
            for batch in chain((first_batch,), batch_iterator):
                oracle_rows = [
                    normalize_and_validate(row, rows_read + index, empty_counts)
                    for index, row in enumerate(batch, start=1)
                ]
                result = oracle_connection.execute(merge_statement, oracle_rows)
                rows_read += len(batch)
                rows_inserted += max(result.rowcount or 0, 0)

    return {
        "source": "api_polibras",
        "target": "CARGA_CHECKINCHECKUP",
        "rows_read": rows_read,
        "rows_inserted": rows_inserted,
        "empty_text_replacements": {
            column: count for column, count in empty_counts.items() if count
        },
    }


def fetch_api_records() -> list[dict]:
    url = os.getenv("POLIBRAS_API_URL")
    token = os.getenv("POLIBRAS_API_TOKEN")
    if not url or not token:
        raise RuntimeError(
            "Defina POLIBRAS_API_URL e POLIBRAS_API_TOKEN no arquivo .env."
        )

    count = int(os.getenv("POLIBRAS_API_COUNT", "100000"))
    response = requests.post(
        url,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"{token}",
        },
        json={"a_context": "atividades", "a_count": str(count)},
        timeout=(10, 120),
    )
    response.raise_for_status()
    records = response.json()
    if not isinstance(records, list):
        raise RuntimeError("A API retornou um JSON diferente de uma lista de registros.")
    return records


def api_batches():
    records = fetch_api_records()
    for offset in range(0, len(records), BATCH_SIZE):
        yield [
            api_record_to_oracle_row(record)
            for record in records[offset : offset + BATCH_SIZE]
        ]


def main() -> None:
    result = insert_batches(api_batches())
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
