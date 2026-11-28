import { openDatabaseAsync } from 'expo-sqlite';

let db: ReturnType<typeof prepare> | undefined;
async function prepare() {
  const connection = await openDatabaseAsync('voiceledger-local.db');
  await connection.execAsync('CREATE TABLE IF NOT EXISTS local_records (key TEXT PRIMARY KEY, value TEXT NOT NULL)');
  return connection;
}
const connection = () => db ??= prepare();

export async function readRecord<T>(key: string): Promise<T | undefined> {
  const row = await (await connection()).getFirstAsync<{value: string}>('SELECT value FROM local_records WHERE key = ?', key);
  return row ? JSON.parse(row.value) as T : undefined;
}

export async function writeRecord(key: string, value: unknown) {
  await (await connection()).runAsync('INSERT OR REPLACE INTO local_records (key, value) VALUES (?, ?)', key, JSON.stringify(value));
}
