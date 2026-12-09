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


def ga4_schema_sql(table: str, start_date: str, end_date: str) -> str:
    """Write SQL listing every column and nested field of the export tables in the date range, with its type.

    Reads only table metadata, so it costs BigQuery's minimum charge, not a scan of the data.
    """
    dataset, name = table.rsplit(".", 1)
    if name.endswith("*"):
        prefix = name.removesuffix("*")
        tables = f"table_name BETWEEN '{prefix}{start_date}' AND '{prefix}{end_date}'"
    else:
        tables = f"table_name = '{name}'"
    return (
        f"SELECT DISTINCT field_path, data_type FROM `{dataset}.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS` WHERE {tables}"
    )


def ga4_column(location: str, field: str) -> str:
    """Return the GA4 export column for a plan field outside event_params and items.

    Fields may be named with their location in front, as in the GA4 interface: device_category is the
    column device.category, and device_web_info_browser is device.web_info.browser.
    top_level fields are columns of the event row itself.
    """
    name = field.removeprefix(location + "_")
    if location == "device" and name.startswith("web_info_"):
        name = "web_info." + name.removeprefix("web_info_")
    if location == "top_level":
        return name
    return f"{location}.{name}"


def ga4_field_problem(location: str, field: str, field_type: str, schema: dict[str, str]) -> str | None:
    """Return why the export can't hold a plan field as planned, or None if it can.

    schema maps each column path in the export (e.g. geo.country, items.quantity) to its BigQuery type.
    event_params keys are data, not columns, so any key is allowed: one never sent is reported as never seen.
    """
    if location == "event_params":
        return None
    path = f"items.{field}" if location == "items" else ga4_column(location, field)
    actual = schema.get(path)
    if actual is None:
        return f"the export has no column {path}"
    if actual not in PLAN_TYPES:
        return f"{path} holds {actual}, which the plan can't type as string or number"
    if PLAN_TYPES[actual] != field_type:
        return f"{path} holds a {PLAN_TYPES[actual]}, not a {field_type}"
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
