let db: Promise<IDBDatabase> | undefined;
function connection() {
  return db ??= new Promise((resolve, reject) => {
    const request = indexedDB.open('voiceledger-local', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('records');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export async function readRecord<T>(key: string): Promise<T | undefined> {
  const database = await connection();
  return new Promise((resolve, reject) => {
    const request = database.transaction('records').objectStore('records').get(key);
    request.onsuccess = () => resolve(request.result as T | undefined);
    request.onerror = () => reject(request.error);
  });
}

export async function writeRecord(key: string, value: unknown) {
  const database = await connection();
  await new Promise<void>((resolve, reject) => {
    const transaction = database.transaction('records', 'readwrite');
    transaction.oncomplete = () => resolve();
    transaction.onabort = () => reject(transaction.error);
    transaction.objectStore('records').put(value, key);
  });
}
