-- ════════════════════════════════════════════════════════════════
-- Migration 0000: base schema (tables + enum types).
-- Auto-generated from SQLAlchemy models. Creates enum TYPES first,
-- then all base tables, so later migrations can ALTER them.
-- ════════════════════════════════════════════════════════════════

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'userrole') THEN
    CREATE TYPE userrole AS ENUM ('admin', 'staff');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'alerttype') THEN
    CREATE TYPE alerttype AS ENUM ('sms', 'email');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'alertevent') THEN
    CREATE TYPE alertevent AS ENUM ('checkin', 'checkout', 'reminder', 'overdue', 'custom', 'daily_summary', 'booking', 'booking_cancelled');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'alertstatus') THEN
    CREATE TYPE alertstatus AS ENUM ('pending', 'sent', 'failed', 'skipped');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'agencystatus') THEN
    CREATE TYPE agencystatus AS ENUM ('active', 'suspended', 'revoked');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'bookingsource') THEN
    CREATE TYPE bookingsource AS ENUM ('walk_in', 'direct', 'agency', 'corporate');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'roomtype') THEN
    CREATE TYPE roomtype AS ENUM ('deluxe_ac', 'ac', 'non_ac', 'house');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'bookingstatus') THEN
    CREATE TYPE bookingstatus AS ENUM ('pending', 'confirmed', 'checked_in', 'completed', 'cancelled', 'no_show');
  END IF;
END $$;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'webhookstatus') THEN
    CREATE TYPE webhookstatus AS ENUM ('pending', 'delivered', 'failed');
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS users (
	user_id SERIAL NOT NULL, 
	username VARCHAR(50) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	full_name VARCHAR(100) NOT NULL, 
	role userrole, 
	email VARCHAR(100), 
	phone VARCHAR(15), 
	is_active BOOLEAN, 
	last_login TIMESTAMP WITHOUT TIME ZONE, 
	failed_attempts INTEGER, 
	locked_until TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	permissions TEXT, 
	otp_mode VARCHAR(10), 
	static_pin_hash VARCHAR(255), 
	otp_code VARCHAR(10), 
	otp_expires_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (user_id), 
	UNIQUE (username)
);

CREATE TABLE IF NOT EXISTS customers (
	customer_id SERIAL NOT NULL, 
	first_name VARCHAR(50) NOT NULL, 
	last_name VARCHAR(50) NOT NULL, 
	phone VARCHAR(15) NOT NULL, 
	email VARCHAR(100), 
	address TEXT, 
	city VARCHAR(50), 
	state VARCHAR(50), 
	id_type VARCHAR(20) NOT NULL, 
	id_number VARCHAR(30) NOT NULL, 
	id_proof_path VARCHAR(255), 
	date_of_birth DATE, 
	nationality VARCHAR(50), 
	gender VARCHAR(10), 
	total_visits INTEGER, 
	is_vip BOOLEAN, 
	blacklisted BOOLEAN, 
	blacklist_reason TEXT, 
	imported_from_excel BOOLEAN, 
	is_active BOOLEAN, 
	sms_opt_in BOOLEAN, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (customer_id), 
	UNIQUE (phone)
);

CREATE INDEX IF NOT EXISTS ix_customers_id_number ON customers (id_number);

CREATE INDEX IF NOT EXISTS ix_customers_phone ON customers (phone);

CREATE INDEX IF NOT EXISTS ix_customers_name ON customers (first_name, last_name);

CREATE TABLE IF NOT EXISTS rooms (
	room_id SERIAL NOT NULL, 
	room_number VARCHAR(10) NOT NULL, 
	floor INTEGER NOT NULL, 
	room_type VARCHAR(20) NOT NULL, 
	has_ac BOOLEAN NOT NULL, 
	base_tariff NUMERIC(10, 2) NOT NULL, 
	max_occupancy INTEGER, 
	amenities TEXT, 
	status VARCHAR(20), 
	is_active BOOLEAN, 
	description TEXT, 
	housekeeping_clean BOOLEAN, 
	PRIMARY KEY (room_id), 
	UNIQUE (room_number)
);

CREATE INDEX IF NOT EXISTS ix_rooms_status ON rooms (status);

CREATE TABLE IF NOT EXISTS login_attempts (
	id SERIAL NOT NULL, 
	username VARCHAR(50), 
	ip_address VARCHAR(45), 
	success BOOLEAN, 
	attempted_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS settings (
	setting_id SERIAL NOT NULL, 
	setting_key VARCHAR(100) NOT NULL, 
	setting_value TEXT NOT NULL, 
	setting_group VARCHAR(50), 
	description VARCHAR(255), 
	is_sensitive BOOLEAN, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_by INTEGER, 
	PRIMARY KEY (setting_id), 
	UNIQUE (setting_key), 
	FOREIGN KEY(updated_by) REFERENCES users (user_id)
);

CREATE TABLE IF NOT EXISTS agencies (
	agency_id SERIAL NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	code VARCHAR(30) NOT NULL, 
	contact_email VARCHAR(100) NOT NULL, 
	contact_phone VARCHAR(15), 
	contact_person VARCHAR(100), 
	address TEXT, 
	website VARCHAR(200), 
	api_key VARCHAR(64) NOT NULL, 
	api_secret_hash VARCHAR(255) NOT NULL, 
	webhook_url VARCHAR(300), 
	webhook_secret VARCHAR(64), 
	commission_pct NUMERIC(5, 2), 
	rate_markup_pct NUMERIC(5, 2), 
	allowed_room_types VARCHAR(200), 
	daily_booking_limit INTEGER, 
	max_advance_days INTEGER, 
	total_bookings INTEGER, 
	total_revenue NUMERIC(12, 2), 
	status agencystatus, 
	last_used_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by INTEGER, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (agency_id), 
	UNIQUE (code), 
	FOREIGN KEY(created_by) REFERENCES users (user_id)
);

CREATE INDEX IF NOT EXISTS ix_agency_status ON agencies (status);

CREATE UNIQUE INDEX IF NOT EXISTS ix_agencies_api_key ON agencies (api_key);

CREATE TABLE IF NOT EXISTS audit_logs (
	id SERIAL NOT NULL, 
	actor_user_id INTEGER, 
	actor_username VARCHAR(50), 
	actor_type VARCHAR(20), 
	action VARCHAR(80) NOT NULL, 
	entity_type VARCHAR(50), 
	entity_id INTEGER, 
	details TEXT, 
	ip_address VARCHAR(45), 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_user_id) REFERENCES users (user_id)
);

CREATE INDEX IF NOT EXISTS ix_audit_action_time ON audit_logs (action, created_at);

CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs (created_at);

CREATE TABLE IF NOT EXISTS agent_conversations (
	conversation_id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	title VARCHAR(200), 
	provider VARCHAR(20), 
	model VARCHAR(80), 
	total_tool_calls INTEGER, 
	total_messages INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (conversation_id), 
	FOREIGN KEY(user_id) REFERENCES users (user_id)
);

CREATE INDEX IF NOT EXISTS ix_agent_conversations_created_at ON agent_conversations (created_at);

CREATE INDEX IF NOT EXISTS ix_agent_conversations_user_id ON agent_conversations (user_id);

CREATE TABLE IF NOT EXISTS agency_api_calls (
	id SERIAL NOT NULL, 
	agency_id INTEGER NOT NULL, 
	method VARCHAR(10) NOT NULL, 
	path VARCHAR(255) NOT NULL, 
	ip_address VARCHAR(45), 
	status_code INTEGER, 
	response_ms INTEGER, 
	error_message TEXT, 
	request_id VARCHAR(40), 
	called_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(agency_id) REFERENCES agencies (agency_id)
);

CREATE INDEX IF NOT EXISTS ix_agency_api_calls_called_at ON agency_api_calls (called_at);

CREATE TABLE IF NOT EXISTS bookings (
	booking_id SERIAL NOT NULL, 
	booking_ref VARCHAR(20) NOT NULL, 
	source bookingsource NOT NULL, 
	agency_id INTEGER, 
	agency_booking_ref VARCHAR(60), 
	customer_id INTEGER, 
	guest_name VARCHAR(100) NOT NULL, 
	guest_phone VARCHAR(15) NOT NULL, 
	guest_email VARCHAR(100), 
	room_id INTEGER, 
	room_type_requested roomtype NOT NULL, 
	rooms_count INTEGER NOT NULL, 
	checkin_date DATE NOT NULL, 
	checkout_date DATE NOT NULL, 
	nights INTEGER NOT NULL, 
	adults INTEGER, 
	children INTEGER, 
	tariff_per_night NUMERIC(10, 2) NOT NULL, 
	total_amount NUMERIC(10, 2) NOT NULL, 
	advance_amount NUMERIC(10, 2) NOT NULL, 
	advance_payment_mode VARCHAR(20), 
	commission_amount NUMERIC(10, 2), 
	payment_status VARCHAR(20), 
	status bookingstatus NOT NULL, 
	cancelled_at TIMESTAMP WITHOUT TIME ZONE, 
	cancellation_reason TEXT, 
	special_requests TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	updated_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by_user_id INTEGER, 
	PRIMARY KEY (booking_id), 
	FOREIGN KEY(agency_id) REFERENCES agencies (agency_id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id), 
	FOREIGN KEY(room_id) REFERENCES rooms (room_id), 
	FOREIGN KEY(created_by_user_id) REFERENCES users (user_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_bookings_booking_ref ON bookings (booking_ref);

CREATE INDEX IF NOT EXISTS ix_bookings_status ON bookings (status);

CREATE INDEX IF NOT EXISTS ix_bookings_agency ON bookings (agency_id, status);

CREATE INDEX IF NOT EXISTS ix_bookings_dates ON bookings (checkin_date, checkout_date);

CREATE TABLE IF NOT EXISTS agent_messages (
	message_id SERIAL NOT NULL, 
	conversation_id INTEGER NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	content TEXT NOT NULL, 
	tool_calls_count INTEGER, 
	latency_ms INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (message_id), 
	FOREIGN KEY(conversation_id) REFERENCES agent_conversations (conversation_id)
);

CREATE INDEX IF NOT EXISTS ix_agent_messages_conversation_id ON agent_messages (conversation_id);

CREATE TABLE IF NOT EXISTS checkins (
	checkin_id SERIAL NOT NULL, 
	customer_id INTEGER NOT NULL, 
	room_id INTEGER NOT NULL, 
	booking_id INTEGER, 
	checkin_datetime TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	expected_checkout TIMESTAMP WITHOUT TIME ZONE, 
	actual_checkout TIMESTAMP WITHOUT TIME ZONE, 
	members_count INTEGER, 
	deposit_amount NUMERIC(10, 2) NOT NULL, 
	advance_paid NUMERIC(10, 2), 
	tariff_per_night NUMERIC(10, 2) NOT NULL, 
	total_nights INTEGER, 
	total_amount NUMERIC(10, 2), 
	discount_amount NUMERIC(10, 2), 
	additional_charges NUMERIC(10, 2), 
	gst_amount NUMERIC(10, 2), 
	payment_mode VARCHAR(20), 
	late_checkout_fee NUMERIC(10, 2), 
	late_checkout_notes TEXT, 
	customer_signature_path VARCHAR(255), 
	signature_captured_at TIMESTAMP WITHOUT TIME ZONE, 
	signature_captured_by INTEGER, 
	house_rules_accepted BOOLEAN, 
	verification_notes TEXT, 
	vehicle_number VARCHAR(20), 
	purpose_of_visit VARCHAR(100), 
	foreign_guest_flag BOOLEAN, 
	form_c_required BOOLEAN, 
	form_c_status VARCHAR(20), 
	status VARCHAR(20), 
	special_notes TEXT, 
	sms_alert_preference VARCHAR(3), 
	checked_in_by INTEGER, 
	checked_out_by INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (checkin_id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id), 
	FOREIGN KEY(room_id) REFERENCES rooms (room_id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (booking_id), 
	FOREIGN KEY(signature_captured_by) REFERENCES users (user_id), 
	FOREIGN KEY(checked_in_by) REFERENCES users (user_id), 
	FOREIGN KEY(checked_out_by) REFERENCES users (user_id)
);

CREATE INDEX IF NOT EXISTS ix_checkins_room_status ON checkins (room_id, status);

CREATE INDEX IF NOT EXISTS ix_checkins_customer ON checkins (customer_id);

CREATE INDEX IF NOT EXISTS ix_checkins_expected_checkout ON checkins (status, expected_checkout);

CREATE TABLE IF NOT EXISTS webhook_deliveries (
	id SERIAL NOT NULL, 
	agency_id INTEGER NOT NULL, 
	booking_id INTEGER, 
	event_type VARCHAR(50) NOT NULL, 
	payload TEXT NOT NULL, 
	status webhookstatus, 
	response_code INTEGER, 
	response_body TEXT, 
	attempt_count INTEGER, 
	last_attempt_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(agency_id) REFERENCES agencies (agency_id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (booking_id)
);

CREATE TABLE IF NOT EXISTS invoices (
	invoice_id SERIAL NOT NULL, 
	invoice_number VARCHAR(20) NOT NULL, 
	checkin_id INTEGER, 
	customer_id INTEGER, 
	room_id INTEGER, 
	checkin_datetime TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	checkout_datetime TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	nights INTEGER NOT NULL, 
	tariff_per_night NUMERIC(10, 2) NOT NULL, 
	room_charges NUMERIC(10, 2) NOT NULL, 
	deposit_paid NUMERIC(10, 2), 
	deposit_refunded NUMERIC(10, 2), 
	advance_adjusted NUMERIC(10, 2), 
	additional_charges NUMERIC(10, 2), 
	late_checkout_fee NUMERIC(10, 2), 
	discount NUMERIC(10, 2), 
	gst_amount NUMERIC(10, 2), 
	total_amount NUMERIC(10, 2) NOT NULL, 
	payment_mode VARCHAR(20), 
	is_printed BOOLEAN, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (invoice_id), 
	UNIQUE (invoice_number), 
	UNIQUE (checkin_id), 
	FOREIGN KEY(checkin_id) REFERENCES checkins (checkin_id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id), 
	FOREIGN KEY(room_id) REFERENCES rooms (room_id)
);

CREATE TABLE IF NOT EXISTS alerts (
	alert_id SERIAL NOT NULL, 
	checkin_id INTEGER, 
	customer_id INTEGER, 
	booking_id INTEGER, 
	alert_type alerttype NOT NULL, 
	event_type alertevent NOT NULL, 
	recipient VARCHAR(100) NOT NULL, 
	message_content TEXT NOT NULL, 
	status alertstatus, 
	sent_at TIMESTAMP WITHOUT TIME ZONE, 
	error_message TEXT, 
	retry_count INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (alert_id), 
	FOREIGN KEY(checkin_id) REFERENCES checkins (checkin_id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id), 
	FOREIGN KEY(booking_id) REFERENCES bookings (booking_id)
);

CREATE INDEX IF NOT EXISTS ix_alerts_status_retry ON alerts (status, retry_count);

CREATE INDEX IF NOT EXISTS ix_alerts_checkin_type ON alerts (checkin_id, alert_type);
