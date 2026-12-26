CREATE TABLE IF NOT EXISTS cities (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    station TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS trips (
    id INTEGER PRIMARY KEY,
    origin INTEGER NOT NULL REFERENCES cities(id),
    destination INTEGER NOT NULL REFERENCES cities(id),
    departure TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK (minutes > 0),
    price INTEGER NOT NULL CHECK (price > 0),
    via TEXT NOT NULL,
    CHECK (origin <> destination)
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    trip_id INTEGER NOT NULL REFERENCES trips(id),
    day TEXT NOT NULL,
    seat INTEGER NOT NULL CHECK (seat BETWEEN 1 AND 32),
    passenger TEXT NOT NULL,
    amount INTEGER NOT NULL,
    UNIQUE (trip_id, day, seat)
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY,
    sender TEXT NOT NULL,
    email TEXT NOT NULL,
    message TEXT NOT NULL
);
