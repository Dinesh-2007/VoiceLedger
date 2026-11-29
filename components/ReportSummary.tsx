import { useState } from 'react';
import { Text, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { api, formatINR } from '../lib/api';
import { Action, Card, Input, Status, styles } from './RecordUi';

type Bar = {label:string; value:number; display?:string};
function Bars({title,rows}:{title:string;rows:Bar[]}) {
  const max=Math.max(1,...rows.map(row=>Math.abs(row.value)));
  return <Card><Text style={styles.subtitle}>{title}</Text>
    {!rows.length&&<Text style={styles.text}>No records in this period.</Text>}
    {rows.slice(-14).map((row,index)=><View key={`${row.label}-${index}`} style={{gap:4}}>
      <Text style={styles.text}>{row.label} · {row.display??formatINR(row.value/100)}</Text>
      <View accessible={false} style={{height:8,backgroundColor:'#F3F0FA',borderRadius:4}}>
        <View style={{height:8,borderRadius:4,width:`${Math.abs(row.value)*100/max}%`,backgroundColor:row.value<0?'#DC2626':'#6D28D9'}}/>
      </View>
    </View>)}
  </Card>;
}
const dateAt=(date:Date)=> new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(date);

export function ReportSummary() {
  const [from,F]=useState(''),[to,T]=useState(''),[custom,C]=useState(false),[range,R]=useState(''),[error,E]=useState('');
  const query=useQuery({queryKey:['report-summary',range],queryFn:async()=>{
    const [profit,sales,cash,inventory,expenses,receivables,payables,insights]=await Promise.all([
      api(`/reports/profit${range}`),api(`/reports/sales${range}`),api(`/reports/cash-flow${range}`),api('/reports/inventory'),
      api(`/reports/expenses${range}`),api('/reports/receivables'),api('/reports/payables'),api('/insights'),
    ]);
    return {profit,sales,cash,inventory,expenses,receivables,payables,insights};
  }});
  function apply(start:string,end:string) {
    if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||!/^\d{4}-\d{2}-\d{2}$/.test(end)||start>end){
      E('Enter an ordered date range in YYYY-MM-DD format.');return;
    }
    E('');R(`?start=${start}&end=${end}`);
  }
  const d=query.data;
  return <View style={{gap:12}}>
    <View style={{flexDirection:'row',flexWrap:'wrap',gap:8}}>
      <Action label="Today" secondary onPress={()=>{R('');C(false);E('')}}/>
      <Action label="Last 7 days" secondary onPress={()=>{C(false);apply(dateAt(new Date(Date.now()-6*86400000)),dateAt(new Date()))}}/>
      <Action label="This month" secondary onPress={()=>{C(false);const today=dateAt(new Date());apply(`${today.slice(0,7)}-01`,today)}}/>
      <Action label="Custom dates" secondary onPress={()=>C(!custom)}/>
    </View>
    {custom&&<Card><Input label="From (YYYY-MM-DD)" value={from} onChangeText={F}/><Input label="To (YYYY-MM-DD)" value={to} onChangeText={T}/><Action label="Show report" onPress={()=>apply(from,to)}/></Card>}
    {!!error&&<Text style={styles.error}>{error}</Text>}
    <Status loading={query.isLoading} error={query.error} retry={()=>void query.refetch()}/>
    {d&&<>
      <Text style={styles.text}>{d.profit.period.start} to {d.profit.period.end} · Asia/Kolkata</Text>
      <View style={{flexDirection:'row',flexWrap:'wrap',gap:8}}>
        {([
          ['Sales revenue',d.profit.revenue_paise],['Cost of goods sold',d.profit.cogs_paise],['Gross profit',d.profit.gross_profit_paise],
          ['Operating expenses',d.profit.operating_expenses_paise],['Estimated operating profit',d.profit.net_operating_profit_paise],
          ['Cash received',d.cash.cash_in_paise],['Cash paid',d.cash.cash_out_paise],['UPI received',d.cash.upi_in_paise],['UPI paid',d.cash.upi_out_paise],
          ['Customer dues · current',d.receivables.total_paise],['Supplier dues · current',d.payables.total_paise],['Inventory cost · current',d.inventory.inventory_value_paise],
        ] as [string,number][]).map(([label,value])=><View key={label} style={[styles.card,{flexBasis:'47%',flexGrow:1}]}><Text style={styles.text}>{label}</Text><Text style={[styles.amount,value<0&&styles.error]}>{formatINR(value/100)}</Text></View>)}
      </View>
      <Text style={styles.text}>Estimates use recorded business data, not statutory accounting. VoiceLedger records UPI as reported and does not verify bank transfers.</Text>
      <Bars title="Sales trend · last 14 active days" rows={d.sales.daily.map((x:any)=>({label:x.date,value:x.revenue_paise}))}/>
      <Bars title="Profit trend · last 14 active days" rows={d.profit.daily.map((x:any)=>({label:x.date,value:x.net_profit_paise}))}/>
      <Bars title="Expenses by category" rows={d.expenses.by_category.map((x:any)=>({label:x.category,value:x.amount_paise}))}/>
      <Bars title="Sales by product · top 10" rows={d.sales.by_product.slice(0,10).map((x:any)=>({label:x.product_name,value:x.revenue_paise}))}/>
      <Bars title="Payments received" rows={[{label:'Cash',value:d.cash.cash_in_paise},{label:'UPI',value:d.cash.upi_in_paise}]}/>
      <Bars title="Top-selling products by quantity" rows={d.sales.top_products.map((x:any)=>({label:x.product_name,value:x.quantity,display:`${x.quantity} in its stock unit`}))}/>
      <Card><Text style={styles.subtitle}>Business insights · current</Text>{d.insights.insights.map((x:any,index:number)=><Text key={index} style={styles.text}>{x.title}: {x.message}</Text>)}</Card>
    </>}
  </View>;
}
