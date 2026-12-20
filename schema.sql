-- Neural Nexus AI Institute — SQLite Database Schema
-- Designed with clean foreign keys, snapshot columns, and BLOB persistence so
-- all data (including uploaded PDFs and cover images) is saved permanently in the database.

PRAGMA foreign_keys = ON;

-- 1. Admin Users
CREATE TABLE IF NOT EXISTS admin_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT 'Institute Administrator',
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    last_login_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Server-side Admin Sessions (enables instant logout & inactivity expiration)
CREATE TABLE IF NOT EXISTS admin_sessions (
    session_id TEXT PRIMARY KEY,
    admin_user_id INTEGER NOT NULL,
    csrf_token TEXT NOT NULL,
    ip_address TEXT,
    user_agent TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_active_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL,
    FOREIGN KEY (admin_user_id) REFERENCES admin_users(id) ON DELETE CASCADE
);

-- 2. Manual Categories
CREATE TABLE IF NOT EXISTS manual_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 3. Manuals (includes BLOB storage so PDFs & covers persist permanently inside the DB)
CREATE TABLE IF NOT EXISTS manuals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    manual_code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    short_description TEXT NOT NULL,
    detailed_description TEXT NOT NULL DEFAULT '',
    category_id INTEGER,
    category_name_snapshot TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 0,
    difficulty_level TEXT NOT NULL CHECK (difficulty_level IN ('Beginner', 'Intermediate', 'Advanced')),
    author TEXT NOT NULL DEFAULT 'Neural Nexus AI Institute',
    cover_image_filename TEXT,
    cover_image_data BLOB,
    pdf_filename TEXT NOT NULL,
    pdf_original_name TEXT NOT NULL,
    pdf_size_bytes INTEGER NOT NULL DEFAULT 0,
    pdf_data BLOB,
    publication_date TEXT,
    tags TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Published' CHECK (status IN ('Published', 'Draft')),
    download_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (category_id) REFERENCES manual_categories(id) ON DELETE SET NULL
);

-- 4. Student Enquiries (stored separately from Manual Downloads)
CREATE TABLE IF NOT EXISTS student_enquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    enquiry_id TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    mobile_number TEXT NOT NULL,
    email TEXT NOT NULL,
    course_interested TEXT NOT NULL,
    city_location TEXT NOT NULL,
    qualification TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'New' CHECK (status IN ('New', 'Contacted', 'Enrolled', 'Follow-Up', 'Closed')),
    submission_key TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 5. Manual Downloads (stored separately for manual-wise analytics)
CREATE TABLE IF NOT EXISTS manual_downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    download_record_id TEXT NOT NULL UNIQUE,
    manual_id INTEGER,
    manual_title_snapshot TEXT NOT NULL,
    category_name_snapshot TEXT NOT NULL,
    visitor_name TEXT NOT NULL,
    mobile_number TEXT NOT NULL,
    email TEXT NOT NULL,
    ip_address TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (manual_id) REFERENCES manuals(id) ON DELETE SET NULL
);

-- Short-lived, single-use download authorization tokens (prevents bypassing registration)
CREATE TABLE IF NOT EXISTS download_tokens (
    token TEXT PRIMARY KEY,
    manual_id INTEGER NOT NULL,
    download_record_id TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (manual_id) REFERENCES manuals(id) ON DELETE CASCADE
);

-- 6. Website Settings (CMS-editable public content)
CREATE TABLE IF NOT EXISTS website_settings (
    setting_key TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL,
    setting_label TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 7. Admin Activity Logs
CREATE TABLE IF NOT EXISTS admin_activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_user_id INTEGER,
    admin_username TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT '',
    entity_id TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '',
    ip_address TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (admin_user_id) REFERENCES admin_users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_manuals_category ON manuals(category_id);
CREATE INDEX IF NOT EXISTS idx_manuals_status ON manuals(status);
CREATE INDEX IF NOT EXISTS idx_enquiries_created ON student_enquiries(created_at);
CREATE INDEX IF NOT EXISTS idx_enquiries_mobile ON student_enquiries(mobile_number);
CREATE INDEX IF NOT EXISTS idx_enquiries_email ON student_enquiries(email);
CREATE INDEX IF NOT EXISTS idx_downloads_created ON manual_downloads(created_at);
CREATE INDEX IF NOT EXISTS idx_downloads_manual ON manual_downloads(manual_id);
CREATE INDEX IF NOT EXISTS idx_sessions_admin ON admin_sessions(admin_user_id);
