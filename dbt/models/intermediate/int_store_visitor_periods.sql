WITH scoped_matches AS (
    SELECT
        DEVICE_ID,
        STORE_ID,
        STORE_NAME,
        EVENT_TIMESTAMP,
        TO_DATE(EVENT_TIMESTAMP) AS VISIT_DATE,
        CASE
            WHEN DATE_PART('HOUR', EVENT_TIMESTAMP) >= 7
                AND DATE_PART('HOUR', EVENT_TIMESTAMP) < 11 THEN 'MORNING'
            WHEN DATE_PART('HOUR', EVENT_TIMESTAMP) >= 17
                AND DATE_PART('HOUR', EVENT_TIMESTAMP) < 21 THEN 'EVENING'
            ELSE 'OTHER'
        END AS TIME_PERIOD
    FROM {{ ref('int_store_gps_matches') }}
    WHERE TO_DATE(EVENT_TIMESTAMP) BETWEEN
        TO_DATE('{{ var("analysis_start_date", "1900-01-01") }}')
        AND TO_DATE('{{ var("analysis_end_date", "2999-12-31") }}')
),
period_visits AS (
    SELECT
        DEVICE_ID,
        STORE_ID,
        STORE_NAME,
        VISIT_DATE,
        TIME_PERIOD
    FROM scoped_matches
    GROUP BY DEVICE_ID, STORE_ID, STORE_NAME, VISIT_DATE, TIME_PERIOD
),
all_day_visits AS (
    SELECT
        DEVICE_ID,
        STORE_ID,
        STORE_NAME,
        VISIT_DATE,
        'ALL_DAY' AS TIME_PERIOD
    FROM scoped_matches
    GROUP BY DEVICE_ID, STORE_ID, STORE_NAME, VISIT_DATE
)
SELECT * FROM period_visits
UNION ALL
SELECT * FROM all_day_visits
