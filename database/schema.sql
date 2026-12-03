-- AeroPlan-Agent :: PostgreSQL schema (reference DDL)
-- Auto-created at runtime by SQLAlchemy (backend/core/database.py::init_db),
-- provided here for documentation / manual provisioning / ER diagram source.

CREATE TABLE IF NOT EXISTS emergencies (
    id                              VARCHAR PRIMARY KEY,
    emergency_type                  VARCHAR NOT NULL,
    status                          VARCHAR DEFAULT 'verified',
    confidence                      FLOAT DEFAULT 0,
    severity                        VARCHAR DEFAULT 'low',
    risk_score                      FLOAT DEFAULT 0,
    latitude                        FLOAT,
    longitude                       FLOAT,
    affected_area_m2                FLOAT,
    affected_population_estimate    INTEGER,
    source                          VARCHAR DEFAULT 'webcam',
    reasoning                       TEXT,
    created_at                      TIMESTAMP DEFAULT NOW(),
    resolved_at                     TIMESTAMP
);

CREATE TABLE IF NOT EXISTS detections (
    id              VARCHAR PRIMARY KEY,
    emergency_id    VARCHAR REFERENCES emergencies(id) ON DELETE CASCADE,
    label           VARCHAR NOT NULL,
    confidence      FLOAT NOT NULL,
    bbox            JSONB,
    frame_source    VARCHAR DEFAULT 'webcam',
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS weather_snapshots (
    id              VARCHAR PRIMARY KEY,
    latitude        FLOAT,
    longitude       FLOAT,
    temperature_c   FLOAT,
    humidity_pct    FLOAT,
    wind_speed_ms   FLOAT,
    rainfall_mm     FLOAT,
    visibility_m    FLOAT,
    condition       VARCHAR,
    raw_payload     JSONB,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS routes (
    id                      VARCHAR PRIMARY KEY,
    emergency_id            VARCHAR REFERENCES emergencies(id) ON DELETE CASCADE,
    route_type              VARCHAR DEFAULT 'primary',
    algorithm               VARCHAR DEFAULT 'dijkstra',
    origin_lat              FLOAT,
    origin_lon              FLOAT,
    destination_name        VARCHAR,
    destination_lat         FLOAT,
    destination_lon         FLOAT,
    distance_m              FLOAT,
    path_coordinates        JSONB,
    blocked_roads_avoided   JSONB,
    created_at              TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS alerts (
    id              VARCHAR PRIMARY KEY,
    emergency_id    VARCHAR REFERENCES emergencies(id) ON DELETE CASCADE,
    channel         VARCHAR NOT NULL,
    recipient_type  VARCHAR NOT NULL,
    message         TEXT NOT NULL,
    simulated       BOOLEAN DEFAULT TRUE,
    status          VARCHAR DEFAULT 'sent',
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_logs (
    id              VARCHAR PRIMARY KEY,
    emergency_id    VARCHAR REFERENCES emergencies(id) ON DELETE CASCADE,
    agent_name      VARCHAR NOT NULL,
    action          VARCHAR NOT NULL,
    input_summary   TEXT,
    output_summary  TEXT,
    duration_ms     FLOAT,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_emergencies_created_at ON emergencies(created_at);
CREATE INDEX IF NOT EXISTS idx_detections_emergency_id ON detections(emergency_id);
CREATE INDEX IF NOT EXISTS idx_routes_emergency_id ON routes(emergency_id);
CREATE INDEX IF NOT EXISTS idx_alerts_emergency_id ON alerts(emergency_id);
CREATE INDEX IF NOT EXISTS idx_agent_logs_emergency_id ON agent_logs(emergency_id);

CREATE TABLE IF NOT EXISTS cameras (
    id                      VARCHAR PRIMARY KEY,
    name                    VARCHAR NOT NULL,
    source_type             VARCHAR NOT NULL,
    source_uri              VARCHAR NOT NULL,
    location_name           VARCHAR,
    latitude                FLOAT,
    longitude               FLOAT,
    status                  VARCHAR DEFAULT 'active',
    fps                     FLOAT DEFAULT 10.0,
    resolution              VARCHAR DEFAULT '1280x720',
    assigned_hazard_types   JSONB,
    last_frame_at           TIMESTAMP,
    created_at              TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS assistance_requests (
    id                      VARCHAR PRIMARY KEY,
    emergency_id            VARCHAR REFERENCES emergencies(id) ON DELETE SET NULL,
    citizen_name            VARCHAR DEFAULT 'Anonymous',
    contact_info            VARCHAR,
    latitude                FLOAT NOT NULL,
    longitude               FLOAT NOT NULL,
    people_count            INTEGER DEFAULT 1,
    priority                VARCHAR DEFAULT 'medium',
    status                  VARCHAR DEFAULT 'pending',
    request_type            VARCHAR DEFAULT 'general_evacuation',
    notes                   TEXT,
    created_at              TIMESTAMP DEFAULT NOW(),
    updated_at              TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS emergency_resources (
    id                      VARCHAR PRIMARY KEY,
    name                    VARCHAR NOT NULL,
    resource_type           VARCHAR NOT NULL,
    latitude                FLOAT NOT NULL,
    longitude               FLOAT NOT NULL,
    capacity                INTEGER DEFAULT 50,
    current_occupancy       INTEGER DEFAULT 0,
    status                  VARCHAR DEFAULT 'available',
    contact_number          VARCHAR,
    created_at              TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS responder_assignments (
    id                      VARCHAR PRIMARY KEY,
    emergency_id            VARCHAR REFERENCES emergencies(id) ON DELETE CASCADE,
    responder_name          VARCHAR NOT NULL,
    responder_unit          VARCHAR NOT NULL,
    status                  VARCHAR DEFAULT 'assigned',
    assigned_at             TIMESTAMP DEFAULT NOW(),
    completed_at            TIMESTAMP,
    notes                   TEXT
);

CREATE TABLE IF NOT EXISTS incident_timelines (
    id                      VARCHAR PRIMARY KEY,
    emergency_id            VARCHAR REFERENCES emergencies(id) ON DELETE CASCADE,
    phase                   VARCHAR NOT NULL,
    status                  VARCHAR NOT NULL,
    summary                 TEXT NOT NULL,
    metadata_json           JSONB,
    created_at              TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS scenario_predictions (
    id                      VARCHAR PRIMARY KEY,
    emergency_id            VARCHAR REFERENCES emergencies(id) ON DELETE CASCADE,
    scenario_type           VARCHAR NOT NULL,
    spread_rate_m_min       FLOAT DEFAULT 0,
    predicted_area_m2       FLOAT DEFAULT 0,
    uncertainty_pct         FLOAT DEFAULT 15,
    polygon_coordinates     JSONB,
    risk_factors            JSONB,
    created_at              TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_cameras_status ON cameras(status);
CREATE INDEX IF NOT EXISTS idx_assistance_requests_emergency_id ON assistance_requests(emergency_id);
CREATE INDEX IF NOT EXISTS idx_assistance_requests_priority ON assistance_requests(priority);
CREATE INDEX IF NOT EXISTS idx_responder_assignments_emergency_id ON responder_assignments(emergency_id);
CREATE INDEX IF NOT EXISTS idx_incident_timelines_emergency_id ON incident_timelines(emergency_id);
CREATE INDEX IF NOT EXISTS idx_scenario_predictions_emergency_id ON scenario_predictions(emergency_id);

