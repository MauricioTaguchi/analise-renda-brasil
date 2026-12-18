-- Run from the repository root in the same psql session as schema.sql.
-- An explicit temporary schema prevents a standalone load into a permanent table.
\set ON_ERROR_STOP on
\copy pg_temp.brazil_income FROM 'data/brazil_income_clean.csv' WITH (FORMAT csv, HEADER true)
