WITH all_day_visits AS (
    SELECT
        DEVICE_ID,
        STORE_ID,
        STORE_NAME
    FROM {{ ref('int_store_visitor_periods') }}
    WHERE TIME_PERIOD = 'ALL_DAY'
    GROUP BY DEVICE_ID, STORE_ID, STORE_NAME
),
store_totals AS (
    SELECT
        STORE_ID,
        STORE_NAME,
        COUNT(*) AS UNIQUE_VISITORS
    FROM (
        SELECT DEVICE_ID, STORE_ID, STORE_NAME
        FROM all_day_visits
        GROUP BY DEVICE_ID, STORE_ID, STORE_NAME
    )
    GROUP BY STORE_ID, STORE_NAME
),
pair_overlap AS (
    SELECT
        a.STORE_ID AS STORE_ID_A,
        a.STORE_NAME AS STORE_NAME_A,
        b.STORE_ID AS STORE_ID_B,
        b.STORE_NAME AS STORE_NAME_B,
        COUNT(*) AS OVERLAPPING_VISITORS
    FROM all_day_visits AS a
    INNER JOIN all_day_visits AS b
        ON a.DEVICE_ID = b.DEVICE_ID
        AND a.STORE_ID < b.STORE_ID
    GROUP BY a.STORE_ID, a.STORE_NAME, b.STORE_ID, b.STORE_NAME
)
SELECT
    overlap.STORE_ID_A,
    overlap.STORE_NAME_A,
    overlap.STORE_ID_B,
    overlap.STORE_NAME_B,
    totals_a.UNIQUE_VISITORS AS UNIQUE_VISITORS_A,
    totals_b.UNIQUE_VISITORS AS UNIQUE_VISITORS_B,
    overlap.OVERLAPPING_VISITORS,
    100.0 * overlap.OVERLAPPING_VISITORS
        / NULLIF(totals_a.UNIQUE_VISITORS, 0) AS OVERLAP_PERCENT_A,
    100.0 * overlap.OVERLAPPING_VISITORS
        / NULLIF(totals_b.UNIQUE_VISITORS, 0) AS OVERLAP_PERCENT_B,
    1.0 * overlap.OVERLAPPING_VISITORS
        / NULLIF(
            totals_a.UNIQUE_VISITORS
                + totals_b.UNIQUE_VISITORS
                - overlap.OVERLAPPING_VISITORS,
            0
        ) AS JACCARD_SIMILARITY
FROM pair_overlap AS overlap
INNER JOIN store_totals AS totals_a ON overlap.STORE_ID_A = totals_a.STORE_ID
INNER JOIN store_totals AS totals_b ON overlap.STORE_ID_B = totals_b.STORE_ID
