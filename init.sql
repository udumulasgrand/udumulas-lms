-- Database initialization script for Udumula's LMS
-- This script runs automatically when the PostgreSQL container starts

-- Create database if it doesn't exist (also handled by POSTGRES_DB env var)
SELECT 'CREATE DATABASE udumulas_lms' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'udumulas_lms')\gexec

-- Grant permissions to the 'lms' user
GRANT ALL PRIVILEGES ON DATABASE udumulas_lms TO lms;

-- Connect to the database to grant schema permissions
\c udumulas_lms
GRANT ALL ON SCHEMA public TO lms;

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
