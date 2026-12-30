CREATE TABLE IF NOT EXISTS customers(id TEXT PRIMARY KEY,name TEXT NOT NULL,lang TEXT NOT NULL,do_not_call INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS technicians(id TEXT PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS visits(id TEXT PRIMARY KEY,customer_id TEXT NOT NULL REFERENCES customers(id),visit_date TEXT NOT NULL,technician_id TEXT NOT NULL REFERENCES technicians(id),slot TEXT NOT NULL,status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS waiting_list(customer_id TEXT PRIMARY KEY REFERENCES customers(id),priority INTEGER NOT NULL,preferred_slot TEXT NOT NULL,accepted INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'waiting');
CREATE TABLE IF NOT EXISTS call_responses(event_id TEXT PRIMARY KEY,visit_id TEXT NOT NULL REFERENCES visits(id),raw_choice TEXT NOT NULL,raw_details TEXT NOT NULL,outcome TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS final_schedule(visit_id TEXT PRIMARY KEY REFERENCES visits(id),technician_id TEXT NOT NULL REFERENCES technicians(id),visit_date TEXT NOT NULL,slot TEXT NOT NULL,status TEXT NOT NULL,UNIQUE(technician_id,visit_date,slot));
CREATE TABLE IF NOT EXISTS audit_outbox(event_id TEXT PRIMARY KEY REFERENCES call_responses(event_id),payload TEXT NOT NULL,delivered INTEGER NOT NULL DEFAULT 0);
