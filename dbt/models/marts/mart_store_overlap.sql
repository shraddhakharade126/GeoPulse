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
)
SELECT
    overlap.STORE_ID_A,
    overlap.STORE_NAME_A,
    overlap.STORE_ID_B,
    overlap.STORE_NAME_B,
    overlap.VISIT_DATE,
    overlap.TIME_PERIOD,
    visitors_a.UNIQUE_VISITORS AS UNIQUE_VISITORS_A,
    visitors_b.UNIQUE_VISITORS AS UNIQUE_VISITORS_B,
    overlap.OVERLAPPING_VISITORS,
    100.0 * overlap.OVERLAPPING_VISITORS
        / NULLIF(visitors_a.UNIQUE_VISITORS, 0) AS OVERLAP_PERCENT_A,
    100.0 * overlap.OVERLAPPING_VISITORS
        / NULLIF(visitors_b.UNIQUE_VISITORS, 0) AS OVERLAP_PERCENT_B,
    1.0 * overlap.OVERLAPPING_VISITORS
        / NULLIF(
            visitors_a.UNIQUE_VISITORS
                + visitors_b.UNIQUE_VISITORS
                - overlap.OVERLAPPING_VISITORS,
            0
        ) AS JACCARD_SIMILARITY
FROM overlap_counts AS overlap
INNER JOIN {{ ref('mart_store_unique_visitors') }} AS visitors_a
    ON overlap.STORE_ID_A = visitors_a.STORE_ID
    AND overlap.VISIT_DATE = visitors_a.VISIT_DATE
    AND overlap.TIME_PERIOD = visitors_a.TIME_PERIOD
INNER JOIN {{ ref('mart_store_unique_visitors') }} AS visitors_b
    ON overlap.STORE_ID_B = visitors_b.STORE_ID
    AND overlap.VISIT_DATE = visitors_b.VISIT_DATE
    AND overlap.TIME_PERIOD = visitors_b.TIME_PERIOD
