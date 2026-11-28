import { useState } from 'react';
import { Share, Text } from 'react-native';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, formatINR, paise, post } from '../../../lib/api';
import { Action, Card, Input, Page, Status, styles, titleCase } from '../../../components/RecordUi';

export default function Account() {
  const {kind,id}=useLocalSearchParams<{kind:string;id:string}>();
  const router=useRouter();
  const qc=useQueryClient();
  const collection=kind==='suppliers'?'suppliers':'customers';
  const adding=id==='new';
  const entity=collection==='suppliers'?'supplier':'customer';
  const path=`/${collection}/${encodeURIComponent(id??'')}`;
  const query=useQuery({queryKey:[path],queryFn:()=>api(path),enabled:!adding});
  const [name,N]=useState(''),[phone,P]=useState(''),[address,A]=useState(''),[opening,O]=useState('0'),[notes,S]=useState('');
  const [review,R]=useState(false),[busy,B]=useState(false),[error,E]=useState('');
  async function save() {
    if (busy) return;
    B(true);E('');
    try {
      if (!name.trim())throw new Error('Enter an account name.');
      const amount=paise(opening||'0');
      if(!review && amount) { R(true);return; }
      const saved=await post(`/${collection}`,{name:name.trim(), phone:phone.trim()||null,address:address.trim()||null,notes:notes.trim()||null,opening_balance_paise:amount});
      void qc.invalidateQueries();router.replace(`/accounts/${collection}/${saved.id}`);
    } catch(e){E(e instanceof Error?e.message:'Could not add account.');}
    finally{B(false);}
  }
  const data=query.data;
  return <Page title={adding?`Add ${entity}`:data?.name || titleCase(entity)}>
    {!!error&&<Text accessibilityRole="alert" style={styles.error}>{error}</Text>}
    {adding?<Card>
      {review?<><Text style={styles.subtitle}>Review opening balance</Text>
        <Text style={styles.text}>{name} · {formatINR(Number(opening))}</Text>
        <Action label="Confirm opening balance and save" onPress={()=>void save()} disabled={busy}/>
        <Action label="Edit" secondary onPress={()=>R(false)} disabled={busy}/>
      </>:<>
        <Input label="Name" value={name} onChangeText={N}/>
        <Input label="Phone (optional)" value={phone} onChangeText={P}/>
        <Input label="Address (optional)" value={address} onChangeText={A}/>
        <Input label="Opening balance (₹)" value={opening} onChangeText={O} numeric/>
        <Input label="Notes (optional)" value={notes} onChangeText={S}/>
        <Action label="Save account" onPress={()=>void save()} disabled={busy}/>
      </>}
    </Card>:<>
      <Status loading={query.isLoading} error={query.error} retry={()=>void query.refetch()}/>
      {data&&<>
        <Card>
          <Text style={styles.subtitle}>{entity==='customer'?'Money to collect':'Money to pay'}</Text>
          <Text style={styles.amount}>{formatINR(data.balance_paise/100)}</Text>
          {!!data.phone&&<Text style={styles.text}>{data.phone}</Text>}
          {!!data.address&&<Text style={styles.text}>{data.address}</Text>}
          {data.balance_paise>0&&<Action label="Record payment" onPress={()=>router.push({pathname:'/',params:{action:entity==='customer'?'collect':'pay',party:data.name}})}/>}
          <Action label={entity==='customer'?'Add credit sale':'Add purchase'} secondary onPress={()=>router.push({pathname:'/',params:{action:entity==='customer'?'credit':'purchase',party:data.name}})}/>
          <Action label="Share statement" secondary onPress={()=>{
            const task=typeof navigator!=='undefined'&&navigator.clipboard && typeof window!=='undefined'
              ? navigator.clipboard.writeText(data.statement_text).then(()=>E('Statement copied.'))
              : Share.share({message:data.statement_text});
            void task.catch(()=>E('Sharing is unavailable. Select and copy the statement below.'));
          }}/>
        </Card>
        <Card>
          <Text style={styles.subtitle}>Account history</Text>
          {!data.ledger.length&&<Text style={styles.text}>No account activity yet.</Text>}
          {data.ledger.map((row:any)=><Text key={row.id} style={styles.text} onPress={row.transaction_id?()=>router.push(`/transactions/${row.transaction_id}`):undefined}>{row.created_at.slice(0,10)} · {titleCase(row.entry_type)} · {formatINR(row.balance_change_paise/100)} · Balance {formatINR(row.running_balance_paise/100)}</Text>)}
          <Text selectable style={styles.text}>{data.statement_text}</Text>
        </Card>
      </>}
    </>}
  </Page>;
}
