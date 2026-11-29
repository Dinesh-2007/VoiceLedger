import { useState } from 'react';
import { Pressable, Text } from 'react-native';
import { useRouter } from 'expo-router';
import { useQuery } from '@tanstack/react-query';
import { api, formatINR, paise } from '../../lib/api';
import { Action, Card, Input, Page, Status, styles, titleCase } from '../../components/RecordUi';

export default function History() {
  const router=useRouter();
  const [search,S]=useState(''),[type,T]=useState(''),[status,U]=useState(''),[start,A]=useState(''),[end,B]=useState(''),[min,C]=useState(''),[max,D]=useState(''),[filter,F]=useState(''),[error,E]=useState(''),[page,P]=useState(0);
  const query=useQuery({queryKey:['history',filter,page],queryFn:()=>api(`/transactions?limit=30&offset=${page*30}&${filter}`)});
  function apply() {
    E('');
    try{
      const params = new URLSearchParams();
      if(search.trim())params.set('search',search.trim());
      if(type.trim())params.set('transaction_type',type.trim().toUpperCase().replaceAll(' ','_'));
      if(status.trim())params.set('status',status.trim().toUpperCase());
      if(start)params.set('start',`${start}T00:00:00`);
      if(end)params.set('end',`${end}T23:59:59.999999`);
      if(min)params.set('min_amount_paise',String(paise(min)));
      if(max)params.set('max_amount_paise',String(paise(max)));
      F(params.toString());P(0);
    } catch(e){E(e instanceof Error?e.message:'Invalid filters.');}
  }
  return <Page title="Transaction history">
    <Card>
      <Input label="Search by reference, party or note" value={search} onChangeText={S}/>
      <Input label="Type (e.g. Sale, Customer Payment)" value={type} onChangeText={T}/>
      <Input label="Status (e.g. Completed, Reversed)" value={status} onChangeText={U}/>
      <Input label="From (YYYY-MM-DD)" value={start} onChangeText={A}/>
      <Input label="To (YYYY-MM-DD)" value={end} onChangeText={B}/>
      <Input label="Minimum amount (₹)" value={min} onChangeText={C} numeric/>
      <Input label="Maximum amount (₹)" value={max} onChangeText={D} numeric/>
      {!!error&&<Text style={styles.error}>{error}</Text>}
      <Action label="Apply filters" onPress={apply}/>
      {!!filter && <Action label="Clear filters" secondary onPress={() => { S(''); T(''); U(''); A(''); B(''); C(''); D(''); F(''); E(''); P(0); }}/>}
    </Card>
    <Status loading={query.isLoading} error={query.error} retry={()=>void query.refetch()}/>
    {query.data?.items.length===0&&<Text style={styles.text}>No transactions match these filters.</Text>}
    {query.data?.items.map((txn:any)=><Pressable key={txn.id} accessibilityRole="button" style={styles.card} onPress={()=>router.push(`/transactions/${txn.id}`)}>
      <Text style={styles.subtitle}>{titleCase(txn.transaction_type)} · {formatINR(txn.total_paise/100)}</Text>
      <Text style={styles.text}>{txn.public_id} · {txn.status} · {txn.created_at.slice(0,10)}</Text>
    </Pressable>)}
    {page>0&&<Action label="Previous page" secondary onPress={()=>P(page-1)}/>}
    {query.data?.total>(page+1)*30&&<Action label="Next page" secondary onPress={()=>P(page+1)}/>}
  </Page>;
}
