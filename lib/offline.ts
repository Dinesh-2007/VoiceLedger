import { useCallback, useEffect, useRef, useState } from 'react';
import NetInfo from '@react-native-community/netinfo';
import { randomUUID } from 'expo-crypto';
import { API_BASE, ApiError, post } from './api';
import { readRecord, writeRecord } from './deviceStorage';

const prefix = `voiceledger:v1:${API_BASE}:`;
export async function cached<T>(key: string, load: () => Promise<T>): Promise<T> {
  let value;
  try {
    value = await load();
  } catch (error) {
    if (error instanceof ApiError && error.status === 0) {
      const local = await readRecord<T>(`${prefix}cache:${key}`).catch(() => undefined);
      if (local !== undefined) return local;
    }
    throw error;
  }
  void writeRecord(`${prefix}cache:${key}`, value).catch(() => {});
  return value;
}

export type QueuedPayload = Record<string, unknown> & { transaction_type: 'SALE'|'PURCHASE'|'EXPENSE'|'CUSTOMER_PAYMENT'|'SUPPLIER_PAYMENT' };
type Entry = { id: string; payload: QueuedPayload; state: 'DRAFT'|'SYNCING'|'NEEDS_CONFIRMATION'|'PENDING'|'CONFLICT'|'FAILED'|'SYNCED'; preview?: any; message?: string };
const outboxKey = `${prefix}outbox`;

export function useOutbox(onSaved: () => void) {
  const [entries,setEntries] = useState<Entry[]>([]);
  const [ready,setReady] = useState(false);
  const current = useRef<Entry[]>([]);
  const writing = useRef<Promise<void>>(Promise.resolve());
  const running = useRef(new Set<string>());
  const saved = useRef(onSaved);
  saved.current = onSaved;

  useEffect(()=>{
    let mounted = true;
    void readRecord<Entry[]>(outboxKey).then(rows=>{
      if (!mounted) return;
      current.current = (rows || []).map(row => row.state === 'SYNCING' ? { ...row, state: row.preview ? 'PENDING' : 'DRAFT' } : row);
      setEntries(current.current);
      setReady(true);
    }).catch(()=>{});
    return ()=>{mounted = false;};
  },[]);

  const update = useCallback((change: (rows: Entry[])=>Entry[])=>{
    const next = writing.current.catch(()=>{}).then(async()=>{
      const rows = change(current.current);
      await writeRecord(outboxKey,rows);
      current.current = rows;
      setEntries(rows);
    });
    writing.current = next;
    return next;
  },[]);
  const enqueue = async (payload:QueuedPayload) => {
    if (!ready) throw new Error('Local draft storage is not available. Keep this form open and retry online.');
    await update(rows=>[...rows,{id:randomUUID(),payload,state:'DRAFT'}]);
  };
  const remove = useCallback((id: string) => update((rows) => rows.filter((row) => row.id !== id)), [update]);
  const sync = useCallback(async (entry:Entry, confirm=false)=>{
    if(running.current.has(entry.id)) return;
    running.current.add(entry.id);
    const replace = (patch:Partial<Entry>)=>update(rows=>rows.map(row=>row.id===entry.id?{...row,...patch}:row));
    try {
      await replace({state:confirm?'PENDING':'SYNCING',message:undefined});
      const response = await post('/sync/push',{operations:[{
        client_operation_id:entry.id, operation_type:entry.payload.transaction_type, payload:entry.payload,
        confirmed:confirm, preview_hash:confirm?entry.preview?.preview_hash:undefined,
      }]});
      const result = response.results[0];
      await replace({state:result.status,preview:result.preview,message:result.error?.message || result.message});
      if(result.status==='SYNCED') saved.current();
    } catch (error) {
      await replace({state:confirm?'PENDING':'FAILED',message:error instanceof Error ? error.message : 'Synchronization failed.'}).catch(()=>{});
    } finally {
      running.current.delete(entry.id);
    }
  },[update]);
  useEffect(()=>{
    if(!ready) return;
    return NetInfo.addEventListener(state=>{
      if(state.isConnected && state.isInternetReachable!==false) {
        for(const row of current.current) {
          if(row.state==='DRAFT' || row.state==='FAILED' || row.state==='PENDING') void sync(row,row.state==='PENDING');
        }
      }
    });
  },[ready,sync]);
  return {entries,enqueue,sync,remove};
}
