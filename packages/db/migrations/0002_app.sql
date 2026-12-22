-- Ajustes locales y usuarios del kiosko. kek = PBKDF2(email + contraseña): la contraseña no se guarda.
CREATE TABLE setting (key TEXT PRIMARY KEY, value BLOB NOT NULL);
CREATE TABLE kiosk_user (email TEXT PRIMARY KEY, kek BLOB NOT NULL, created_at TEXT NOT NULL);
