-- Read-only access for the QuickSight dashboard user (run once, after the user is created by hand).
-- The password is never stored in Git.
GRANT USAGE ON SCHEMA gold TO smp_quicksight;
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO smp_quicksight;
-- Needed because the Gold views read the external Silver tables
GRANT USAGE ON SCHEMA silver_ext TO smp_quicksight;
