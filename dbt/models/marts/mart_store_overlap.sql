WITH overlap_counts AS (
    SELECT
        a.STORE_ID AS STORE_ID_A,
        a.STORE_NAME AS STORE_NAME_A,
        b.STORE_ID AS STORE_ID_B,
        b.STORE_NAME AS STORE_NAME_B,
        a.VISIT_DATE,
        a.TIME_PERIOD,
        COUNT(*) AS OVERLAPPING_VISITORS
    FROM {{ ref('int_store_visitor_periods') }} AS a
    INNER JOIN {{ ref('int_store_visitor_periods') }} AS b
        ON a.DEVICE_ID = b.DEVICE_ID
        AND a.VISIT_DATE = b.VISIT_DATE
        AND a.TIME_PERIOD = b.TIME_PERIOD
        AND a.STORE_ID < b.STORE_ID
    GROUP BY
        a.STORE_ID,
        a.STORE_NAME,
        b.STORE_ID,
        b.STORE_NAME,
        a.VISIT_DATE,
        a.TIME_PERIOD
),
store_pairs AS (
    SELECT
        store_a.STORE_ID AS STORE_ID_A,
        store_a.STORE_NAME AS STORE_NAME_A,
        store_b.STORE_ID AS STORE_ID_B,
        store_b.STORE_NAME AS STORE_NAME_B
    FROM {{ ref('stg_store_locations') }} AS store_a
    INNER JOIN {{ ref('stg_store_locations') }} AS store_b
        ON store_a.STORE_ID < store_b.STORE_ID
),
periods AS (
    SELECT DISTINCT VISIT_DATE, TIME_PERIOD
    FROM {{ ref('int_store_visitor_periods') }}
)
SELECT
    pairs.STORE_ID_A,
    pairs.STORE_NAME_A,
    pairs.STORE_ID_B,
    pairs.STORE_NAME_B,
    periods.VISIT_DATE,
    periods.TIME_PERIOD,
    COALESCE(visitors_a.UNIQUE_VISITORS, 0) AS UNIQUE_VISITORS_A,
    COALESCE(visitors_b.UNIQUE_VISITORS, 0) AS UNIQUE_VISITORS_B,
    COALESCE(overlap.OVERLAPPING_VISITORS, 0) AS OVERLAPPING_VISITORS,
    100.0 * COALESCE(overlap.OVERLAPPING_VISITORS, 0)
        / NULLIF(COALESCE(visitors_a.UNIQUE_VISITORS, 0), 0)
        AS OVERLAP_PERCENT_A,
    100.0 * COALESCE(overlap.OVERLAPPING_VISITORS, 0)
        / NULLIF(COALESCE(visitors_b.UNIQUE_VISITORS, 0), 0)
        AS OVERLAP_PERCENT_B,
    1.0 * COALESCE(overlap.OVERLAPPING_VISITORS, 0)
        / NULLIF(
            COALESCE(visitors_a.UNIQUE_VISITORS, 0)
                + COALESCE(visitors_b.UNIQUE_VISITORS, 0)
                - COALESCE(overlap.OVERLAPPING_VISITORS, 0),
            0
        ) AS JACCARD_SIMILARITY
FROM store_pairs AS pairs
CROSS JOIN periods
LEFT JOIN overlap_counts AS overlap
    ON pairs.STORE_ID_A = overlap.STORE_ID_A
    AND pairs.STORE_ID_B = overlap.STORE_ID_B
    AND periods.VISIT_DATE = overlap.VISIT_DATE
    AND periods.TIME_PERIOD = overlap.TIME_PERIOD
LEFT JOIN {{ ref('mart_store_unique_visitors') }} AS visitors_a
    ON pairs.STORE_ID_A = visitors_a.STORE_ID
    AND periods.VISIT_DATE = visitors_a.VISIT_DATE
    AND periods.TIME_PERIOD = visitors_a.TIME_PERIOD
LEFT JOIN {{ ref('mart_store_unique_visitors') }} AS visitors_b
    ON pairs.STORE_ID_B = visitors_b.STORE_ID
    AND periods.VISIT_DATE = visitors_b.VISIT_DATE
    AND periods.TIME_PERIOD = visitors_b.TIME_PERIOD
