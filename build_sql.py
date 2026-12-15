"""Write SQL from the tracking plan. Pure functions: no BigQuery here."""

import re
from itertools import combinations


def item_present(field: str, field_type: str) -> str:
    """Write the SQL condition for an items field being filled in."""
    condition = f"item.{field} IS NOT NULL"
    if field_type == "string":
        condition += f" AND item.{field} != '(not set)'"
    return condition


# The plan type each BigQuery column type holds. Other types (BOOL, DATE, STRUCT, ...) can't be planned as a field.
PLAN_TYPES = {"STRING": "string", "INT64": "number", "FLOAT64": "number", "NUMERIC": "number", "BIGNUMERIC": "number"}

# Field and event names go into the SQL as written, so they must be plain names: letters, digits and underscores.
PLAIN_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Columns of the event row may be nested, written with dots as in the export, e.g. traffic_source.medium.
COLUMN_PATH = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*")


# A Google Cloud project ID: 6 to 30 lowercase letters, digits and hyphens, starting with a letter and not ending with
# a hyphen. Older projects may have a domain in front, as in example.com:my-project.
PROJECT_ID = r"(?:[a-z0-9][a-z0-9.-]*[a-z0-9]:)?[a-z][a-z0-9-]{4,28}[a-z0-9]"
# A dataset's daily export tables: an optional project, the dataset (letters, digits and underscores), then the
# tables' shared start and *. The name goes into the SQL inside backticks and quotes, so it can hold neither.
WILDCARD_TABLE = re.compile(rf"(?:{PROJECT_ID}\.)?[A-Za-z0-9_]{{1,1024}}\.[\w -]*\*")


def check_table(table: str) -> None:
    """Stop with a clear message unless the table is a dataset's daily export tables, like project.dataset.events_*.

    Every scan picks the days with _TABLE_SUFFIX, which only a wildcard table has.
    """
    if not WILDCARD_TABLE.fullmatch(table):
        raise ValueError(
            f"The GA4 export table {table!r} must name the dataset and end in *, e.g. project.dataset.events_*, "
            "so the audit dates pick the daily tables. The project is a Google Cloud project ID (6 to 30 lowercase "
            "letters, digits and hyphens), the dataset letters, digits and underscores, and nothing is in quotes."
        )


def check_billing_project(project: str) -> None:
    """Stop with a clear message unless the billing project is a Google Cloud project ID, so a typo or stray quotes
    are caught before BigQuery is asked."""
    if not project.strip():
        raise ValueError("Enter the billing project: the Google Cloud project charged for the queries.")
    if not re.fullmatch(PROJECT_ID, project):
        raise ValueError(
            f"The billing project {project!r} isn't a Google Cloud project ID: 6 to 30 lowercase letters, digits and "
            "hyphens, starting with a letter and not ending with a hyphen, e.g. my-project-123."
        )


def ga4_schema_sql(table: str, start_date: str, end_date: str) -> str:
    """Write SQL listing every column and nested field the audit's scans can read, with its types.

    A wildcard query (events_*) reads its columns from the newest table matching the wildcard, whatever the
    dates, so only that table's columns are listed. Each column's types come from that table and from the
    tables in the date range, since a range table holding another type makes the scan fail.
    The table must be a wildcard table (see check_table).
    in_range says whether a row comes from a table in the date range, so an empty range can be reported.
    Reads only table metadata, so it costs BigQuery's minimum charge, not a scan of the data.
    """
    check_table(table)
    dataset, name = table.rsplit(".", 1)
    columns = f"`{dataset}.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS`"
    prefix = name.removesuffix("*")
    in_range = f"table_name BETWEEN '{prefix}{start_date}' AND '{prefix}{end_date}'"
    return (
        f"WITH scanned AS (SELECT table_name FROM `{dataset}.INFORMATION_SCHEMA.TABLES` "
        f"WHERE STARTS_WITH(table_name, '{prefix}') AND table_type = 'BASE TABLE' "
        "ORDER BY creation_time DESC LIMIT 1)\n"
        f"SELECT DISTINCT field_path, data_type, {in_range} AS in_range FROM {columns} "
        f"WHERE ({in_range} OR table_name IN (SELECT table_name FROM scanned)) "
        f"AND field_path IN (SELECT field_path FROM {columns} WHERE table_name IN (SELECT table_name FROM scanned))"
    )


def ga4_tables_version_sql(table: str, start_date: str, end_date: str) -> str:
    """Write SQL listing the export's daily tables in the date range, each with when it last changed and its row count,
    from table metadata only (__TABLES__), so no data is scanned.

    A re-export or backfill of a day changes its table's time, so comparing this list shows the data changed. Views
    and intraday tables are left out, as the audit reads neither. The table must be a wildcard table.
    """
    check_table(table)
    dataset, name = table.rsplit(".", 1)
    prefix = name.removesuffix("*")
    return (
        f"SELECT table_id, last_modified_time, row_count FROM `{dataset}.__TABLES__` "
        f"WHERE table_id BETWEEN '{prefix}{start_date}' AND '{prefix}{end_date}' AND type = 1 ORDER BY table_id"
    )


def ga4_table_dates_sql(table: str) -> str:
    """Write SQL for the first and last day of the export's daily tables (e.g. events_20201101), from table metadata only.

    Other tables with the same start, like events_intraday_20210131, and views are left out, as the audit reads
    neither. The table must be a wildcard table.
    """
    check_table(table)
    dataset, name = table.rsplit(".", 1)
    prefix = name.removesuffix("*")
    day = f"SUBSTR(table_name, {len(prefix) + 1})"
    return (
        f"SELECT MIN({day}) AS first_day, MAX({day}) AS last_day FROM `{dataset}.INFORMATION_SCHEMA.TABLES` "
        f"WHERE STARTS_WITH(table_name, '{prefix}') AND table_type = 'BASE TABLE' "
        f"AND REGEXP_CONTAINS({day}, '^[0-9]{{8}}$') AND SAFE.PARSE_DATE('%Y%m%d', {day}) IS NOT NULL"
    )


def ga4_column(location: str, field: str) -> str:
    """Return the GA4 export column for a plan field outside event_params and items.

    Fields may be named with their location in front, as in the GA4 interface: device_category is the
    column device.category, and device_web_info_browser is device.web_info.browser.
    top_level fields are columns of the event row itself. Nested columns are written with dots,
    e.g. traffic_source.medium.
    """
    name = field
    for prefix in (location + "_", location + "."):
        if name.lower().startswith(prefix):
            name = name[len(prefix) :]
    if location == "device" and name.lower().startswith("web_info_"):
        name = "web_info." + name[len("web_info_") :]
    if location == "top_level":
        return name
    return f"{location}.{name}"


def repeated_parent(path: str, location: str, schema: dict[str, set[str]]) -> str | None:
    """Return the repeated column a path runs through, if any (items fields sit in items by design)."""
    parts = path.split(".")
    for depth in range(2 if location == "items" else 1, len(parts)):
        parent = ".".join(parts[:depth])
        if any(t.startswith("ARRAY") for t in schema.get(parent, ())):
            return parent
    return None


def ga4_field_problem(location: str, field: str, field_type: str, schema: dict[str, set[str]]) -> str | None:
    """Return why the export can't hold a plan field as planned, or None if it can.

    schema maps each column path the scans can read, in lower case (e.g. geo.country, items.quantity), to its
    BigQuery types. Column names in BigQuery ignore case, so the plan's spelling is matched in lower case.
    event_params keys are data, not columns, so any key is allowed: one never sent is reported as never seen.
    """
    if location == "event_params":
        return None
    path = f"items.{field}" if location == "items" else ga4_column(location, field)
    key = path.lower()
    types = schema.get(key)
    if types is None:
        spelled = key.replace(".", "_")
        nested = sorted(
            known
            for known in schema
            if known.replace(".", "_") == spelled and not repeated_parent(known, location, schema)
        )
        hint = f"; write it as {nested[0]}" if nested else ""
        return f"the export has no column {path}{hint}"
    # A repeated column holds a list per record, so a field inside it has no single value to check.
    parent = repeated_parent(key, location, schema)
    if parent:
        return f"{parent} is a repeated column, so {path} has no single value to check"
    # A wildcard scan fails when the tables hold a column in different types, even INT64 and FLOAT64.
    if len(types) > 1:
        return f"{path} holds {', '.join(sorted(types))} in different tables; audit dates where it has one type"
    (actual,) = types
    kind = PLAN_TYPES.get(actual)
    if kind is None:
        return f"{path} holds {actual}, which the plan can't type as string or number"
    if kind != field_type:
        return f"{path} holds a {kind}, not a {field_type}"
    return None


def field_present(location: str, field: str, field_type: str = "") -> str:
    """Write the SQL condition for a field being sent: event_params, items, ecommerce, geo, device or top_level.

    Text columns holding GA4's '(not set)' placeholder count as missing, like items fields.
    """
    if location == "event_params":
        return f"EXISTS(SELECT 1 FROM UNNEST(event_params) WHERE key = '{field}')"
    if location == "items":
        return f"EXISTS(SELECT 1 FROM UNNEST(items) AS item WHERE {item_present(field, field_type)})"
    column = ga4_column(location, field)
    condition = f"{column} IS NOT NULL"
    if field_type == "string":
        condition += f" AND {column} != '(not set)'"
    return condition


def field_coverage_sql(fields: list[tuple[str, str, str, str]]) -> str:
    """Write SQL for the share of each event's records that sent each field. Fields are (event_name, location, field_name, type)."""
    blocks = [
        f"SELECT event_name, '{field}' AS field_name, '{location}' AS location, "
        f"SAFE_DIVIDE(COUNTIF({field_present(location, field, field_type)}), COUNT(*)) AS coverage_rate "
        "FROM `{table}` WHERE _TABLE_SUFFIX BETWEEN '{start_date}' AND '{end_date}' "
        f"AND event_name = '{event}' GROUP BY event_name"
        for event, location, field, field_type in fields
    ]
    return "\nUNION ALL\n".join(blocks)


def daily_coverage_sql(fields: list[tuple[str, str, str, str]]) -> str:
    """Write SQL counting, per day, the events that sent each field. Fields are (event_name, location, field_name, type)."""
    blocks = []
    for event, location, field, field_type in fields:
        has_products = " AND ARRAY_LENGTH(items) > 0" if location == "items" else ""
        blocks.append(
            f"SELECT event_date, event_name, '{field}' AS field_name, "
            f"COUNTIF({field_present(location, field, field_type)}) AS present, COUNT(*) AS total "
            "FROM `{table}` WHERE _TABLE_SUFFIX BETWEEN '{start_date}' AND '{end_date}' "
            f"AND event_name = '{event}'{has_products} GROUP BY event_date, event_name"
        )
    return "\nUNION ALL\n".join(blocks)


def co_missing_sql(event: str, fields: list[tuple[str, str, str]]) -> str:
    """Write SQL counting events missing each pair of fields, alone and together, with the records each pair was counted on.

    Fields are (location, field_name, type). A pair with an items field is counted only on records with products,
    matching the coverage checks, which measure items fields on those records.
    Each field's flag is named f0, f1, ... rather than after the field, so no field name can clash with an SQL
    keyword, with another field differing only in case, or with has_products.
    """
    flags = ", ".join(
        f"NOT ({field_present(location, field, field_type)}) AS f{index}"
        for index, (location, field, field_type) in enumerate(fields)
    )
    on_items = {index for index, (location, _, _) in enumerate(fields) if location == "items"}
    blocks = []
    for a, b in combinations(range(len(fields)), 2):
        rows = "has_products" if {a, b} & on_items else "TRUE"
        blocks.append(
            f"SELECT '{event}' AS event_name, '{fields[a][1]}' AS field_a, '{fields[b][1]}' AS field_b, "
            f"COUNTIF({rows} AND f{a}) AS missing_a, COUNTIF({rows} AND f{b}) AS missing_b, "
            f"COUNTIF({rows} AND f{a} AND f{b}) AS missing_both, COUNTIF({rows}) AS total FROM flags"
        )
    # Read the items column only when a pair needs it: it is the largest column, and BigQuery bills by bytes read.
    has_products = ", ARRAY_LENGTH(items) > 0 AS has_products" if on_items else ""
    return (
        f"WITH flags AS (SELECT {flags}{has_products} FROM `{{table}}` "
        f"WHERE _TABLE_SUFFIX BETWEEN '{{start_date}}' AND '{{end_date}}' AND event_name = '{event}')\n"
        + "\nUNION ALL\n".join(blocks)
    )


def items_coverage_per_product_sql(fields: list[tuple[str, str]]) -> str:
    """Write SQL for the share of products with each items field filled in, per event."""
    blocks = [
        f"SELECT event_name, '{field}' AS field_name, "
        f"SAFE_DIVIDE(COUNTIF({item_present(field, field_type)}), COUNT(*)) AS coverage_rate "
        "FROM item_rows GROUP BY event_name"
        for field, field_type in fields
    ]
    return (
        "WITH item_rows AS (SELECT event_name, item FROM `{table}`, UNNEST(items) AS item "
        "WHERE _TABLE_SUFFIX BETWEEN '{start_date}' AND '{end_date}')\n" + "\nUNION ALL\n".join(blocks)
    )


def items_coverage_per_event_sql(fields: list[tuple[str, str]]) -> str:
    """Write SQL for the share of events with at least one product that has each items field."""
    blocks = [
        f"SELECT event_name, '{field}' AS field_name, "
        f"SAFE_DIVIDE(COUNTIF(EXISTS(SELECT 1 FROM UNNEST(items) AS item WHERE {item_present(field, field_type)})), COUNT(*)) AS coverage_rate "
        "FROM `{table}` WHERE _TABLE_SUFFIX BETWEEN '{start_date}' AND '{end_date}' AND ARRAY_LENGTH(items) > 0 "
        "GROUP BY event_name"
        for field, field_type in fields
    ]
    return "\nUNION ALL\n".join(blocks)


def value_type_sql(fields: list[tuple[str, str]]) -> str:
    """Write SQL counting, per day, the event_params values sent as text and as numbers. Fields are (event_name, field_name)."""
    pairs = " OR ".join(f"(event_name = '{event}' AND param.key = '{field}')" for event, field in fields)
    return (
        "SELECT event_date, event_name, param.key AS field_name, "
        "COUNTIF(param.value.string_value IS NOT NULL) AS text_values, "
        "COUNTIF(param.value.int_value IS NOT NULL OR param.value.double_value IS NOT NULL OR param.value.float_value IS NOT NULL) AS number_values, "
        "COUNT(*) AS total "
        "FROM `{table}`, UNNEST(event_params) AS param "
        "WHERE _TABLE_SUFFIX BETWEEN '{start_date}' AND '{end_date}' "
        f"AND ({pairs}) GROUP BY event_date, event_name, field_name"
    )
