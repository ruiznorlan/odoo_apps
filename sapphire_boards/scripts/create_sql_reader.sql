-- Copyright 2026 Norlan Ruiz
-- License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
--
-- Create the read-only PostgreSQL user of the SQL sources. Run it once per server,
-- as a PostgreSQL administrator, with a long random password:
--
--     psql -d postgres -v reader_password='...' -f create_sql_reader.sql
--
-- Then add this to the configuration file of Odoo, that only Odoo should be able to
-- read, and restart it:
--
--     [sapphire_boards]
--     sql_user = sapphire_boards_reader
--     sql_password = ...
--
-- The user cannot read any table until they are allowed in Sapphire Boards.
\set ON_ERROR_STOP on
CREATE ROLE sapphire_boards_reader LOGIN PASSWORD :'reader_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT CONNECTION LIMIT 20;
ALTER ROLE sapphire_boards_reader SET default_transaction_read_only = on;
ALTER ROLE sapphire_boards_reader SET statement_timeout = '30s';
ALTER ROLE sapphire_boards_reader SET temp_file_limit = '1GB';
