import pytest

from build_sql import (
    check_billing_project,
    check_table,
    co_missing_sql,
    daily_coverage_sql,
    field_coverage_sql,
    field_present,
    ga4_field_problem,
    ga4_schema_sql,
    ga4_table_dates_sql,
    item_present,
    value_type_sql,
)


def test_item_present_for_text_excludes_not_set():
    assert item_present("item_name", "string") == "item.item_name IS NOT NULL AND item.item_name != '(not set)'"


def test_item_present_for_numbers_only_checks_null():
    assert item_present("price", "number") == "item.price IS NOT NULL"


def test_field_present_for_event_params_checks_the_key():
    assert (
        field_present("event_params", "transaction_id")
        == "EXISTS(SELECT 1 FROM UNNEST(event_params) WHERE key = 'transaction_id')"
    )


def test_field_present_for_ecommerce_checks_null():
    assert field_present("ecommerce", "purchase_revenue") == "ecommerce.purchase_revenue IS NOT NULL"


def test_daily_coverage_sql_counts_each_field_per_day():
    sql = daily_coverage_sql(
        [
            ("purchase", "event_params", "transaction_id", "string"),
            ("purchase", "ecommerce", "purchase_revenue", "number"),
        ]
    )
    assert sql.count("UNION ALL") == 1
    assert "COUNTIF(ecommerce.purchase_revenue IS NOT NULL) AS present" in sql
    assert "AND event_name = 'purchase' GROUP BY event_date" in sql


def test_daily_coverage_sql_only_counts_events_with_products_for_items_fields():
    sql = daily_coverage_sql([("add_to_cart", "items", "quantity", "number")])
    assert "AND event_name = 'add_to_cart' AND ARRAY_LENGTH(items) > 0 GROUP BY" in sql


def test_field_present_for_items_checks_any_product():
    assert (
        field_present("items", "quantity", "number")
        == "EXISTS(SELECT 1 FROM UNNEST(items) AS item WHERE item.quantity IS NOT NULL)"
    )


def test_co_missing_sql_counts_each_pair_once():
    sql = co_missing_sql(
        "purchase",
        [
            ("event_params", "transaction_id", "string"),
            ("event_params", "tax", "number"),
            ("ecommerce", "purchase_revenue", "number"),
        ],
    )
    assert sql.count("UNION ALL") == 2
    assert "NOT (ecommerce.purchase_revenue IS NOT NULL) AS f2" in sql
    assert "'transaction_id' AS field_a, 'tax' AS field_b" in sql
    assert "COUNTIF(TRUE AND f0 AND f1) AS missing_both, COUNTIF(TRUE) AS total" in sql
    assert "items" not in sql


def test_value_type_sql_only_counts_planned_pairs():
    sql = value_type_sql([("purchase", "transaction_id"), ("add_to_cart", "ga_session_id")])
    assert (
        "(event_name = 'purchase' AND param.key = 'transaction_id') OR (event_name = 'add_to_cart' AND param.key = 'ga_session_id')"
        in sql
    )
    assert "COUNTIF(param.value.string_value IS NOT NULL) AS text_values" in sql
    assert sql.endswith("GROUP BY event_date, event_name, field_name")


def test_co_missing_sql_counts_items_pairs_only_on_records_with_products():
    sql = co_missing_sql("add_to_cart", [("items", "quantity", "number"), ("event_params", "page_location", "string")])

    assert "ARRAY_LENGTH(items) > 0 AS has_products" in sql
    assert "COUNTIF(has_products AND f0 AND f1) AS missing_both, COUNTIF(has_products) AS total" in sql


def test_field_present_reads_geo_device_and_top_level_columns():
    assert field_present("device", "device_category", "string") == (
        "device.category IS NOT NULL AND device.category != '(not set)'"
    )
    assert field_present("geo", "country", "string") == "geo.country IS NOT NULL AND geo.country != '(not set)'"
    assert field_present("top_level", "platform", "string") == "platform IS NOT NULL AND platform != '(not set)'"
    assert field_present("ecommerce", "purchase_revenue", "number") == "ecommerce.purchase_revenue IS NOT NULL"


def test_field_coverage_sql_measures_any_planned_ecommerce_field():
    sql = field_coverage_sql([("purchase", "ecommerce", "transaction_id", "string")])

    assert "COUNTIF(ecommerce.transaction_id IS NOT NULL AND ecommerce.transaction_id != '(not set)')" in sql
    assert "AND event_name = 'purchase' GROUP BY event_name" in sql


def test_co_missing_sql_negates_the_whole_condition_for_text_fields():
    sql = co_missing_sql("purchase", [("ecommerce", "transaction_id", "string"), ("event_params", "value", "number")])

    assert "NOT (ecommerce.transaction_id IS NOT NULL AND ecommerce.transaction_id != '(not set)') AS f0" in sql


def test_co_missing_sql_never_uses_a_field_name_as_a_column_name():
    # rows is an SQL keyword, Value and value differ only in case, and has_products is the products flag.
    fields = [
        ("event_params", "rows", "number"),
        ("event_params", "Value", "number"),
        ("event_params", "value", "number"),
        ("event_params", "has_products", "string"),
        ("items", "quantity", "number"),
    ]
    sql = co_missing_sql("purchase", fields)

    for field in ("rows", "Value", "value", "quantity"):
        assert f"AS {field}" not in sql
        assert f"AND {field}" not in sql
    assert sql.count("AS has_products") == 1
    assert "AS f0, NOT" in sql
    assert "AS f4, ARRAY_LENGTH(items) > 0 AS has_products" in sql
    assert "'Value' AS field_a, 'value' AS field_b, COUNTIF(TRUE AND f1)" in sql


def test_nested_device_fields_map_to_ga4_columns():
    assert field_present("device", "device_web_info_browser", "string").startswith(
        "device.web_info.browser IS NOT NULL"
    )


# Some columns of the GA4 sample export, as its INFORMATION_SCHEMA lists them, with each column's types.
SAMPLE_SCHEMA = {
    "device.category": {"STRING"},
    "device.time_zone_offset_seconds": {"INT64"},
    "device.web_info.browser": {"STRING"},
    "device.web_info": {"STRUCT<browser STRING, browser_version STRING>"},
    "ecommerce.purchase_revenue": {"FLOAT64"},
    "event_params": {"ARRAY<STRUCT<key STRING, value STRUCT<string_value STRING>>>"},
    "event_params.key": {"STRING"},
    "geo.country": {"STRING"},
    "items": {"ARRAY<STRUCT<quantity INT64>>"},
    "items.quantity": {"INT64"},
    "platform": {"STRING"},
    "stream_id": {"INT64"},
    "traffic_source": {"STRUCT<medium STRING>"},
    "traffic_source.medium": {"STRING"},
}


def test_ga4_fields_must_name_a_real_column_of_the_planned_type():
    assert ga4_field_problem("device", "device_category", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("device", "device_web_info_browser", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("geo", "country", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("ecommerce", "purchase_revenue", "number", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("items", "quantity", "number", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("top_level", "platform", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("event_params", "anything_goes", "string", SAMPLE_SCHEMA) is None
    assert (
        ga4_field_problem("device", "screen_size", "string", SAMPLE_SCHEMA)
        == "the export has no column device.screen_size"
    )
    assert ga4_field_problem("items", "quantty", "number", SAMPLE_SCHEMA) == "the export has no column items.quantty"
    assert ga4_field_problem("top_level", "plaform", "string", SAMPLE_SCHEMA) == "the export has no column plaform"
    assert (
        ga4_field_problem("device", "time_zone_offset_seconds", "string", SAMPLE_SCHEMA)
        == "device.time_zone_offset_seconds holds a number, not a string"
    )
    assert ga4_field_problem("device", "web_info", "string", SAMPLE_SCHEMA).startswith("device.web_info holds STRUCT")


def test_ga4_fields_are_checked_against_the_export_being_audited():
    # A real export holds stream_id as text and has device.browser; the obfuscated sample does not.
    real_export = SAMPLE_SCHEMA | {"stream_id": {"STRING"}, "device.browser": {"STRING"}}

    assert ga4_field_problem("top_level", "stream_id", "string", real_export) is None
    assert ga4_field_problem("device", "device_browser", "string", real_export) is None
    assert (
        ga4_field_problem("top_level", "stream_id", "string", SAMPLE_SCHEMA) == "stream_id holds a number, not a string"
    )


def test_nested_top_level_columns_are_written_with_dots():
    assert ga4_field_problem("top_level", "traffic_source.medium", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("device", "web_info.browser", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("device", "device.web_info.browser", "string", SAMPLE_SCHEMA) is None
    assert field_present("top_level", "traffic_source.medium", "string") == (
        "traffic_source.medium IS NOT NULL AND traffic_source.medium != '(not set)'"
    )


def test_a_nested_column_named_with_underscores_suggests_the_dotted_name():
    assert ga4_field_problem("top_level", "traffic_source_medium", "string", SAMPLE_SCHEMA) == (
        "the export has no column traffic_source_medium; write it as traffic_source.medium"
    )


def test_the_hint_never_suggests_a_field_inside_a_repeated_column():
    assert ga4_field_problem("top_level", "event_params_key", "string", SAMPLE_SCHEMA) == (
        "the export has no column event_params_key"
    )


def test_column_names_are_matched_ignoring_case_like_bigquery():
    assert ga4_field_problem("geo", "Country", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("top_level", "Traffic_Source_Medium", "string", SAMPLE_SCHEMA) == (
        "the export has no column Traffic_Source_Medium; write it as traffic_source.medium"
    )


def test_a_field_inside_a_repeated_column_is_refused():
    assert ga4_field_problem("top_level", "event_params.key", "string", SAMPLE_SCHEMA) == (
        "event_params is a repeated column, so event_params.key has no single value to check"
    )


def test_a_column_whose_type_changed_within_the_dates_is_refused_every_run():
    # A wildcard scan fails on any type difference between tables, even between two number types.
    changed = SAMPLE_SCHEMA | {"stream_id": {"INT64", "STRING"}}
    widened = SAMPLE_SCHEMA | {"stream_id": {"INT64", "FLOAT64"}}

    for planned in ("string", "number"):
        assert ga4_field_problem("top_level", "stream_id", planned, changed) == (
            "stream_id holds INT64, STRING in different tables; audit dates where it has one type"
        )
    assert ga4_field_problem("top_level", "stream_id", "number", widened) == (
        "stream_id holds FLOAT64, INT64 in different tables; audit dates where it has one type"
    )


def test_location_prefixes_are_matched_ignoring_case():
    assert ga4_field_problem("device", "Device_Category", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("geo", "Geo.Country", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("device", "DEVICE_WEB_INFO_BROWSER", "string", SAMPLE_SCHEMA) is None


@pytest.mark.parametrize(
    "table",
    [
        "",
        "events_*",
        "project.dataset.events_20210131",
        '"project.dataset.events_*"',  # Stray quotes, as typed into Setup.
        "`project.dataset.events_*`",
        "project.data set.events_*",
        "project.dataset.events_'*",
        "My-Project.dataset.events_*",
        "project.dataset.events_*.extra*",
        "proj.dataset.events_*",  # A project ID has at least 6 characters.
    ],
)
def test_the_table_must_be_a_dataset_wildcard(table):
    with pytest.raises(ValueError, match="must name the dataset and end in"):
        ga4_schema_sql(table, "20201101", "20210131")


@pytest.mark.parametrize(
    "table",
    [
        "bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*",
        "dataset.events_*",  # Without a project, BigQuery reads it from the billing project.
        "example.com:my-project.analytics_123.events_*",
        "my-project.analytics_123.events_intraday_*",
    ],
)
def test_dataset_wildcards_are_accepted(table):
    check_table(table)


@pytest.mark.parametrize(
    "project",
    ["tracking-auditor-513612", "abcdef", "a" * 30, "example.com:my-project", "my-project-123"],
)
def test_google_cloud_project_ids_are_accepted(project):
    check_billing_project(project)


@pytest.mark.parametrize(
    ("project", "problem"),
    [
        ("", "^Enter the billing project"),
        ("   ", "^Enter the billing project"),
        ('""', r"^The billing project '\"\"' isn't a Google Cloud project ID: 6 to 30"),
        ("abcde", "isn't a Google Cloud project ID"),
        ("a" * 31, "isn't a Google Cloud project ID"),
        ("My-Project", "isn't a Google Cloud project ID"),
        ("1project", "isn't a Google Cloud project ID"),
        ("my-project-", "isn't a Google Cloud project ID"),
        ("my project", "isn't a Google Cloud project ID"),
        ("my_project", "isn't a Google Cloud project ID"),
    ],
)
def test_a_billing_project_that_isnt_a_project_id_stops_with_a_clear_message(project, problem):
    with pytest.raises(ValueError, match=problem):
        check_billing_project(project)


def test_ga4_schema_sql_reads_the_columns_of_the_table_a_wildcard_scan_uses():
    sql = ga4_schema_sql("project.dataset.events_*", "20201101", "20210131")
    in_range = "table_name BETWEEN 'events_20201101' AND 'events_20210131'"
    columns = "`project.dataset.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS`"

    # The newest table matching the wildcard, whose columns BigQuery uses for the scan, whatever the dates.
    assert sql.startswith(
        "WITH scanned AS (SELECT table_name FROM `project.dataset.INFORMATION_SCHEMA.TABLES` "
        "WHERE STARTS_WITH(table_name, 'events_') AND table_type = 'BASE TABLE' ORDER BY creation_time DESC LIMIT 1)"
    )
    # Its columns, with their types in it and in the tables in the date range.
    assert f"SELECT DISTINCT field_path, data_type, {in_range} AS in_range FROM {columns}" in sql
    assert f"WHERE ({in_range} OR table_name IN (SELECT table_name FROM scanned))" in sql
    assert sql.endswith(
        f"AND field_path IN (SELECT field_path FROM {columns} WHERE table_name IN (SELECT table_name FROM scanned))"
    )


def test_the_export_dates_query_reads_only_daily_tables_not_views():
    # Requirement: the export's first and last days come from its daily tables only (events_YYYYMMDD), never from
    # intraday tables or views, whose names or contents aren't one day of data.
    sql = ga4_table_dates_sql("project.dataset.events_*")

    assert "`project.dataset.INFORMATION_SCHEMA.TABLES`" in sql
    assert "SUBSTR(table_name, 8)" in sql
    assert "'^[0-9]{8}$'" in sql
    # And only real dates: a table named like events_99999999 can't give a first or last day that isn't one.
    assert "SAFE.PARSE_DATE('%Y%m%d', SUBSTR(table_name, 8)) IS NOT NULL" in sql
    assert "table_type = 'BASE TABLE'" in sql
