-- Database initialization script for Udumula's LMS
-- This script runs automatically when the PostgreSQL container starts

-- Create database if it doesn't exist (handled by POSTGRES_DB env var)
-- Create user if it doesn't exist (handled by POSTGRES_USER env var)

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE udumulas_lms TO lms_user;

-- Create extensions if needed
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- The actual tables will be created by the FastAPI application
-- using SQLAlchemy models in the backend/app/models.py file
