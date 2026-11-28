import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

const entries = {
  en: ['Home','Inventory','Voice','Khata','Reports','Alerts','Settings','Quick actions','Add sale','Add purchase','Expenses','Today’s sales','Confirm transaction','Speak to your shop'],
  ta: ['முகப்பு','சரக்கு','குரல்','கணக்கு','அறிக்கைகள்','எச்சரிக்கைகள்','அமைப்புகள்','விரைவு செயல்கள்','விற்பனை சேர்','கொள்முதல் சேர்','செலவுகள்','இன்றைய விற்பனை','பரிவர்த்தனையை உறுதிசெய்','உங்கள் கடையுடன் பேசுங்கள்'],
  hi: ['होम','स्टॉक','आवाज़','खाता','रिपोर्ट','अलर्ट','सेटिंग्स','त्वरित कार्रवाइयाँ','बिक्री जोड़ें','खरीद जोड़ें','खर्च','आज की बिक्री','लेनदेन की पुष्टि करें','अपनी दुकान से बात करें'],
  te: ['హోమ్','సరుకు','వాయిస్','ఖాతా','నివేదికలు','హెచ్చరికలు','సెట్టింగ్‌లు','త్వరిత చర్యలు','అమ్మకం జోడించండి','కొనుగోలు జోడించండి','ఖర్చులు','ఈ రోజు అమ్మకాలు','లావాదేవీని నిర్ధారించండి','మీ దుకాణంతో మాట్లాడండి'],
};
const keys=entries.en;
export const resources=Object.fromEntries(Object.entries(entries).map(([code,values])=>[
  code,{translation:Object.fromEntries(keys.map((key,index)=>[key,values[index]]))},
]));
void i18n.use(initReactI18next).init({resources,fallbackLng:'en',lng:'en',interpolation:{escapeValue:false},initAsync:false});
export default i18n;
