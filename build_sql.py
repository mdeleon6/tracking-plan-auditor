"""Write SQL from the tracking plan. Pure functions: no BigQuery here."""

from itertools import combinations


def item_present(field: str, field_type: str) -> str:
    """Write the SQL condition for an items field being filled in."""
    condition = f"item.{field} IS NOT NULL"
    if field_type == "string":
        condition += f" AND item.{field} != '(not set)'"
    return condition


# The geo and device columns in the GA4 BigQuery export. A plan field must name one of these.
GA4_COLUMNS = {
    "geo": {"city", "continent", "country", "metro", "region", "sub_continent"},
    "device": {
        "advertising_id",
        "browser",
        "browser_version",
        "category",
        "is_limited_ad_tracking",
        "language",
        "mobile_brand_name",
        "mobile_marketing_name",
        "mobile_model_name",
        "mobile_os_hardware_model",
        "operating_system",
        "operating_system_version",
        "time_zone_offset_seconds",
        "vendor_id",
        "web_info.browser",
        "web_info.browser_version",
        "web_info.hostname",
    },
}


def ga4_column(location: str, field: str) -> str:
    """Return the GA4 export column for a plan field outside event_params and items.

    geo and device fields may be named with their location in front, as in the GA4 interface:
    device_category is the column device.category, and device_web_info_browser is device.web_info.browser.
    top_level fields are columns of the event row itself.
    """
    if location == "top_level":
        return field
    if location in GA4_COLUMNS:
        name = field.removeprefix(location + "_")
        if name.startswith("web_info_"):
            name = "web_info." + name.removeprefix("web_info_")
        return f"{location}.{name}"
    return f"{location}.{field}"


def unknown_ga4_fields(rows: list[tuple[str, str]]) -> list[str]:
    """Return the geo and device fields, given as (location, field), that match no GA4 export column."""
    return [
        f"{location}.{field}"
        for location, field in rows
        if location in GA4_COLUMNS
        and ga4_column(location, field).removeprefix(location + ".") not in GA4_COLUMNS[location]
    ]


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
        f"SELECT event_name, '{field}' AS field_name, "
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
    """
    flags = ", ".join(
        f"NOT ({field_present(location, field, field_type)}) AS {field}" for location, field, field_type in fields
    )
    on_items = {field for location, field, _ in fields if location == "items"}
    blocks = []
    for a, b in combinations([field for _, field, _ in fields], 2):
        rows = "has_products" if {a, b} & on_items else "TRUE"
        blocks.append(
            f"SELECT '{event}' AS event_name, '{a}' AS field_a, '{b}' AS field_b, "
            f"COUNTIF({rows} AND {a}) AS missing_a, COUNTIF({rows} AND {b}) AS missing_b, "
            f"COUNTIF({rows} AND {a} AND {b}) AS missing_both, COUNTIF({rows}) AS total FROM flags"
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
