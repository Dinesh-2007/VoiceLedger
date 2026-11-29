import { useState } from 'react';
import { Text } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { randomUUID } from 'expo-crypto';
import { api, ApiError, formatINR, post } from '../../lib/api';
import { Action, Card, Input, Page, Status, styles, titleCase } from '../../components/RecordUi';

export default function TransactionDetail() {
  const {id}=useLocalSearchParams<{id:string}>();
  const route=useRouter();
  const qc=useQueryClient();
  const path=`/transactions/${encodeURIComponent(id ?? '')}`;
  const query=useQuery({queryKey:[path],queryFn:()=>api(path)});
  const [preview,setPreview]=useState<any>(null), [reason,setReason]=useState(''), [key,setKey]=useState(''), [busy,setBusy]=useState(false), [error,setError]=useState('');
  const transaction=query.data;
  async function reverse(confirm:boolean) {
    if(busy)return;
    setBusy(true);setError('');
    try {
      if(!confirm){setPreview(await post(`${path}/reversal-preview`,{}));setKey(randomUUID());return;}
      const result=await post(`${path}/reverse`,{confirmed:true,expected_preview_hash:preview.preview_hash,idempotency_key:key,reason:reason.trim()||null});
      setPreview(null);void qc.invalidateQueries();route.replace(`/transactions/${result.transaction.id}`);
    } catch(e) {
      if(e instanceof ApiError && e.detail.preview){setPreview(e.detail.preview);setKey(randomUUID());}
      setError(e instanceof Error?e.message:'Could not reverse this transaction.');
    } finally {setBusy(false);}
  }
  return <Page title="Transaction">
    <Status loading={query.isLoading} error={query.error} retry={()=>void query.refetch()}/>
    {transaction && <>
      <Card>
        <Text style={styles.subtitle}>{titleCase(transaction.transaction_type)} · {transaction.public_id}</Text>
        <Text style={styles.text}>{transaction.status} · {transaction.created_at.replace('T',' ').slice(0,16)} IST</Text>
        <Text style={styles.amount}>{formatINR(transaction.total_paise/100)}</Text>
        <Text style={styles.text}>{transaction.customer_name || transaction.supplier_name || 'No linked account'}</Text>
        <Text style={styles.text}>Paid {formatINR(transaction.paid_amount_paise/100)} · outstanding {formatINR(transaction.outstanding_amount_paise/100)}</Text>
        {!!transaction.notes && <Text style={styles.text}>{transaction.notes}</Text>}
      </Card>
      <Card>
        <Text style={styles.subtitle}>Ledger and stock effects</Text>
        {transaction.items.map((item:any)=><Text key={`i${item.id}`} style={styles.text}>{item.product_name} · {item.quantity} {item.unit} × {formatINR(item.unit_price_paise/100)}</Text>)}
        {transaction.payments.map((item:any)=><Text key={`p${item.id}`} style={styles.text}>{item.method.toUpperCase()} · {formatINR(item.amount_paise/100)} · {item.payment_status}</Text>)}
        {transaction.movements.map((item:any)=><Text key={`m${item.id}`} style={styles.text}>{item.product_name || `Product #${item.product_id}`}: {item.stock_before} → {item.stock_after}</Text>)}
        {transaction.ledger_entries.map((item:any)=><Text key={`l${item.id}`} style={styles.text}>{titleCase(item.entry_type)} · {formatINR(item.balance_change_paise/100)}</Text>)}
      </Card>
      {transaction.original_transaction && <Action label="View original transaction" onPress={()=>route.push(`/transactions/${transaction.original_transaction.id}`)}/>}
      {transaction.reversal_transaction && <Action label="View linked reversal" onPress={()=>route.push(`/transactions/${transaction.reversal_transaction.id}`)}/>}
      {!!error && <Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
      {preview ? <Card>
        <Text style={styles.subtitle}>Review reversal</Text>
        {preview.stock_changes.map((row:any)=><Text key={row.product_id} style={styles.text}>{row.product_name}: {row.before} → {row.after} {row.unit}</Text>)}
        {preview.account_changes.map((row:any,index:number)=><Text key={index} style={styles.text}>{row.party_type}: {formatINR(row.balance_change_paise/100)} balance change</Text>)}
        <Input label="Reason (optional)" value={reason} onChangeText={setReason}/>
        <Action label="Confirm reversal" disabled={busy} onPress={()=>void reverse(true)}/>
        <Action label="Cancel reversal" secondary disabled={busy} onPress={()=>setPreview(null)}/>
      </Card>:transaction.can_reverse&&<Action label="Review reversal" disabled={busy} secondary onPress={()=>void reverse(false)}/>}
    </>}
  </Page>;
}
