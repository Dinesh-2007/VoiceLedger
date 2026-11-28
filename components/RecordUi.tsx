import { ReactNode } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useRouter } from 'expo-router';
import { ChevronLeft } from 'lucide-react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

export const styles = StyleSheet.create({
  frame:{flex:1,backgroundColor:'#F8F9FC'}, page:{width:'100%',maxWidth:720,alignSelf:'center',padding:16,gap:12},
  header:{flexDirection:'row',alignItems:'center',gap:8}, title:{fontSize:26,fontWeight:'800',color:'#111827',flexShrink:1},
  card:{backgroundColor:'#fff',borderWidth:1,borderColor:'#E5E7EB',borderRadius:16,padding:16,gap:8},
  subtitle:{color:'#111827',fontWeight:'700',fontSize:16}, text:{color:'#475467',lineHeight:22},
  amount:{fontSize:28,fontWeight:'800',color:'#4C1D95'}, error:{color:'#B42318'},
  button:{minHeight:48,padding:12,alignItems:'center',justifyContent:'center',borderRadius:12,backgroundColor:'#6D28D9'},
  secondary:{backgroundColor:'#EDE9FE'}, buttonText:{fontWeight:'700',color:'white'}, secondaryText:{color:'#4C1D95'},
  input:{backgroundColor:'white',borderWidth:1,borderColor:'#D0D5DD',borderRadius:12,minHeight:48,paddingHorizontal:12,color:'#111827'},
});
export function Page({title,children}:{title:string;children:ReactNode}) {
  const router=useRouter();
  return <SafeAreaView style={styles.frame}><ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
    <View style={styles.header}><Pressable accessibilityRole="button" accessibilityLabel="Go back" onPress={()=>router.canGoBack()?router.back():router.replace('/')} style={{minWidth:48,minHeight:48,justifyContent:'center',alignItems:'center'}}><ChevronLeft color="#6D28D9"/></Pressable><Text accessibilityRole="header" style={styles.title}>{title}</Text></View>
    {children}
  </ScrollView></SafeAreaView>;
}
export function Action({label,onPress,secondary=false,disabled=false}:{label:string;onPress:()=>void;secondary?:boolean;disabled?:boolean}) {
  return <Pressable accessibilityRole="button" onPress={onPress} disabled={disabled} style={[styles.button,secondary&&styles.secondary,disabled&&{opacity:.55}]}><Text style={[styles.buttonText,secondary&&styles.secondaryText]}>{label}</Text></Pressable>;
}
export function Input({label,value,onChangeText,numeric=false}:{label:string;value:string;onChangeText:(text:string)=>void;numeric?:boolean}) {
  return <View style={{gap:4}}><Text style={styles.subtitle}>{label}</Text><TextInput accessibilityLabel={label} value={value} onChangeText={onChangeText} keyboardType={numeric?'decimal-pad':'default'} style={styles.input}/></View>;
}
export function Card({children}:{children:ReactNode}) {return <View style={styles.card}>{children}</View>}
export function Status({loading,error,retry}:{loading:boolean;error:unknown;retry:()=>void}) {
  if(loading)return <ActivityIndicator accessibilityLabel="Loading" color="#6D28D9"/>;
  if(error)return <Card><Text accessibilityRole="alert" style={styles.error}>{error instanceof Error?error.message:'Could not load this record.'}</Text><Action label="Retry" onPress={retry}/></Card>;
  return null;
}
export const titleCase = (value:string) => value.toLowerCase().replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
