CREATE TABLE IF NOT EXISTS hh_accounts (
    phone CHAR(11) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
    owner_hash BINARY(32) NOT NULL UNIQUE,
    api_key_hash BINARY(32) NOT NULL UNIQUE,
    session_ciphertext BLOB NOT NULL,
    expires_at BIGINT UNSIGNED NOT NULL,
    renew_at BIGINT UNSIGNED NULL,
    renewal ENUM('ready', 'retrying', 'reauth_required') NOT NULL DEFAULT 'ready',
    lease_token BINARY(16) NULL,
    lease_until BIGINT UNSIGNED NULL,
    INDEX due_accounts (renew_at, phone)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS hh_rate_limits (
    subject_hash BINARY(32) PRIMARY KEY,
    window_end BIGINT UNSIGNED NOT NULL,
    hits SMALLINT UNSIGNED NOT NULL,
    INDEX expired_limits (window_end)
) ENGINE=InnoDB;
