import { useEffect } from 'react';
import { View } from 'react-native';
import Animated, { cancelAnimation, useAnimatedStyle, useReducedMotion, useSharedValue, withRepeat, withTiming } from 'react-native-reanimated';

function Bar({height,scale}:{height:number;scale:ReturnType<typeof useSharedValue<number>>}) {
  const style=useAnimatedStyle(()=>({transform:[{scaleY:scale.value}]}));
  return <Animated.View style={[{width:4,height,borderRadius:5,backgroundColor:'#8B5CF6'},style]}/>;
}

/** Visual recording indicator, not an estimate of microphone volume. */
export function RecordingWave({recording}:{recording:boolean}) {
  const scale=useSharedValue(1);
  const reduced=useReducedMotion();
  useEffect(()=>{
    if(recording&&!reduced) scale.value=withRepeat(withTiming(.4,{duration:420}),-1,true);
    else {cancelAnimation(scale);scale.value=1;}
    return ()=>cancelAnimation(scale);
  },[recording,reduced,scale]);
  if(!recording)return null;
  return <View accessible={false} style={{flexDirection:'row',gap:5,height:32,justifyContent:'center',alignItems:'center'}}>
    {[8,17,25,32,21,14,7].map((height,index)=><Bar key={index} height={height} scale={scale}/>)}
  </View>;
}
