SELECT *
FROM {{ ref('mart_cannibalization_summary') }}
WHERE ANALYSIS_START_DATE > ANALYSIS_END_DATE
