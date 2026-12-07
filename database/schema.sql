CREATE TABLE IF NOT EXISTS schema_migrations (
  version VARCHAR(32) PRIMARY KEY,
  applied_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS companies (
  code VARCHAR(16) PRIMARY KEY,
  name VARCHAR(128) NOT NULL,
  exchange VARCHAR(16) NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS reports (
  document_id VARCHAR(64) PRIMARY KEY,
  company_code VARCHAR(16) NOT NULL,
  report_year SMALLINT NOT NULL,
  report_type VARCHAR(16) NOT NULL DEFAULT 'annual',
  title VARCHAR(255) NOT NULL,
  source_name VARCHAR(128) NOT NULL,
  source_url TEXT NOT NULL,
  disclosure_id VARCHAR(128) NOT NULL,
  retrieved_at DATETIME(6) NULL,
  file_name VARCHAR(255) NOT NULL,
  sha256 CHAR(64) NOT NULL,
  page_count INT NOT NULL,
  is_full_report BOOLEAN NOT NULL DEFAULT TRUE,
  source_note TEXT NULL,
  quality_status VARCHAR(20) NOT NULL DEFAULT 'unchecked',
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  UNIQUE KEY uq_reports_company_year_type (company_code, report_year, report_type),
  KEY idx_reports_year (report_year),
  CONSTRAINT fk_reports_company FOREIGN KEY (company_code)
    REFERENCES companies(code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS pages (
  document_id VARCHAR(64) NOT NULL,
  pdf_page INT NOT NULL,
  reported_page VARCHAR(32) NULL,
  page_mapping_confidence VARCHAR(16) NOT NULL DEFAULT 'unknown',
  section VARCHAR(128) NULL,
  text LONGTEXT NOT NULL,
  text_chars INT NOT NULL,
  is_blank BOOLEAN NOT NULL DEFAULT FALSE,
  likely_scanned BOOLEAN NOT NULL DEFAULT FALSE,
  width DECIMAL(10,2) NOT NULL,
  height DECIMAL(10,2) NOT NULL,
  source_hash CHAR(64) NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (document_id, pdf_page),
  KEY idx_pages_section (section),
  KEY idx_pages_scanned (likely_scanned),
  CONSTRAINT fk_pages_report FOREIGN KEY (document_id)
    REFERENCES reports(document_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS chunks (
  chunk_id VARCHAR(128) PRIMARY KEY,
  document_id VARCHAR(64) NOT NULL,
  company_code VARCHAR(16) NOT NULL,
  report_year SMALLINT NOT NULL,
  pdf_page INT NOT NULL,
  reported_page VARCHAR(32) NULL,
  section VARCHAR(128) NULL,
  chunk_type VARCHAR(16) NOT NULL,
  text MEDIUMTEXT NOT NULL,
  char_start INT NOT NULL,
  char_end INT NOT NULL,
  bbox JSON NULL,
  token_count INT NULL,
  chunk_hash CHAR(64) NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY idx_chunks_year_page (report_year, pdf_page),
  KEY idx_chunks_type (chunk_type),
  KEY idx_chunks_section (section),
  CONSTRAINT fk_chunks_page FOREIGN KEY (document_id, pdf_page)
    REFERENCES pages(document_id, pdf_page) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS metrics (
  metric_key VARCHAR(64) NOT NULL,
  report_year SMALLINT NOT NULL,
  value_decimal DECIMAL(34,8) NULL,
  unit VARCHAR(32) NOT NULL,
  display_value VARCHAR(128) NOT NULL,
  raw_value VARCHAR(128) NULL,
  raw_unit VARCHAR(32) NULL,
  document_id VARCHAR(64) NOT NULL,
  pdf_page INT NOT NULL,
  chunk_id VARCHAR(128) NOT NULL,
  row_label VARCHAR(255) NULL,
  column_label VARCHAR(128) NULL,
  extraction_method VARCHAR(32) NOT NULL,
  confidence VARCHAR(16) NOT NULL,
  updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (metric_key, report_year, document_id),
  KEY idx_metrics_year (report_year),
  CONSTRAINT fk_metrics_chunk FOREIGN KEY (chunk_id)
    REFERENCES chunks(chunk_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS index_runs (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  index_version VARCHAR(64) NOT NULL,
  engine VARCHAR(32) NOT NULL,
  dense BOOLEAN NOT NULL DEFAULT FALSE,
  years_json JSON NOT NULL,
  chunk_count INT NOT NULL,
  page_count INT NOT NULL,
  malformed_chunks INT NOT NULL DEFAULT 0,
  manifest_json JSON NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY idx_index_runs_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS chunk_embeddings (
  chunk_id VARCHAR(128) NOT NULL,
  model_name VARCHAR(255) NOT NULL,
  dimension SMALLINT NOT NULL,
  vector_blob LONGBLOB NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (chunk_id, model_name),
  KEY idx_chunk_embeddings_model (model_name),
  CONSTRAINT fk_chunk_embeddings_chunk FOREIGN KEY (chunk_id)
    REFERENCES chunks(chunk_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS conversations (
  id CHAR(36) PRIMARY KEY,
  session_id VARCHAR(128) NOT NULL,
  title VARCHAR(255) NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6),
  deleted_at TIMESTAMP(6) NULL,
  KEY idx_conversations_session (session_id, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS messages (
  id CHAR(36) PRIMARY KEY,
  conversation_id CHAR(36) NOT NULL,
  role VARCHAR(16) NOT NULL,
  content MEDIUMTEXT NOT NULL,
  status VARCHAR(16) NOT NULL,
  request_id VARCHAR(64) NULL,
  metadata_json JSON NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY idx_messages_conversation (conversation_id, created_at),
  CONSTRAINT fk_messages_conversation FOREIGN KEY (conversation_id)
    REFERENCES conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS claims (
  id VARCHAR(64) PRIMARY KEY,
  message_id CHAR(36) NOT NULL,
  claim_type VARCHAR(32) NOT NULL,
  text MEDIUMTEXT NOT NULL,
  verified BOOLEAN NOT NULL DEFAULT FALSE,
  verification_json JSON NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  KEY idx_claims_message (message_id),
  CONSTRAINT fk_claims_message FOREIGN KEY (message_id)
    REFERENCES messages(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS claim_citations (
  claim_id VARCHAR(64) NOT NULL,
  chunk_id VARCHAR(128) NOT NULL,
  evidence_id_in_request VARCHAR(16) NOT NULL,
  PRIMARY KEY (claim_id, chunk_id),
  KEY idx_claim_citations_chunk (chunk_id),
  CONSTRAINT fk_claim_citations_claim FOREIGN KEY (claim_id)
    REFERENCES claims(id) ON DELETE CASCADE,
  CONSTRAINT fk_claim_citations_chunk FOREIGN KEY (chunk_id)
    REFERENCES chunks(chunk_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS model_settings (
  owner_key VARCHAR(128) PRIMARY KEY,
  provider VARCHAR(32) NOT NULL DEFAULT 'qwen',
  base_url VARCHAR(512) NOT NULL,
  primary_model VARCHAR(128) NOT NULL,
  fallback_model VARCHAR(128) NOT NULL,
  encrypted_api_key MEDIUMBLOB NOT NULL,
  key_nonce BINARY(12) NOT NULL,
  key_fingerprint CHAR(16) NOT NULL,
  created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
    ON UPDATE CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT IGNORE INTO schema_migrations(version) VALUES ('001_initial');
