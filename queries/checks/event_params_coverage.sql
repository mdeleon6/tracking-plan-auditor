-- Q What share of each event's records sent each param?
-- Each key is counted once per record, so a param sent twice on one record can't raise its coverage.
WITH totals AS (
    SELECT
        event_name,
        COUNT(*) AS total_events
    FROM `{table}`
    WHERE _TABLE_SUFFIX BETWEEN '{start_date}' AND '{end_date}'
    GROUP BY
        event_name
),
record_keys AS (
    SELECT
        event_name,
        ARRAY(SELECT DISTINCT param.key FROM UNNEST(event_params) AS param) AS param_keys
    FROM `{table}`
    WHERE _TABLE_SUFFIX BETWEEN '{start_date}' AND '{end_date}'
),
fields AS (
    SELECT
        event_name,
        param_key AS field_name,
        COUNT(*) AS records_with_key
    FROM record_keys,
        UNNEST(param_keys) AS param_key
    GROUP BY event_name, field_name
)
SELECT
    fields.event_name,
    fields.field_name,
    SAFE_DIVIDE(fields.records_with_key, totals.total_events) AS coverage_rate
FROM fields
JOIN totals
    ON fields.event_name = totals.event_name
ORDER BY fields.event_name, coverage_rate DESC
