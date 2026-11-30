import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  AppState,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  Linking,
} from "react-native";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  RecordingPresets,
  getRecordingPermissionsAsync,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
  useAudioRecorderState,
} from "expo-audio";
import * as Speech from "expo-speech";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import AsyncStorage from "@react-native-async-storage/async-storage";
import {
  Home,
  Package,
  Users,
  ReceiptIndianRupee,
  BarChart3,
  Mic,
  Bell,
  Plus,
  ArrowDownLeft,
  ArrowUpRight,
  Search,
  X,
  Check,
  ChevronRight,
  CircleAlert,
  Settings as SettingsIcon,
  History,
  WalletCards,
  Languages,
} from "lucide-react-native";
import {
  API_BASE,
  ApiError,
  api,
  post,
  patch,
  paise,
  formatINR,
  transcribeAudio,
} from "../lib/api";
import {
  commitTransaction,
  dashboardData,
  displayPreview,
  displayTransaction,
  expenseData,
  languageCodes,
  listParties,
  listProducts,
  previewTransaction,
} from "../lib/ledger";
import { useAppStore } from "../lib/store";
import { cached, useOutbox, type QueuedPayload } from "../lib/offline";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useTranslation } from "react-i18next";
import i18n from "../lib/i18n";
import { ReportSummary } from "../components/ReportSummary";
import { RecordingWave } from "../components/RecordingWave";
import {
  DISPLAY_WAKE_WORDS,
  isHelpRequest,
  isRepeatCommand,
  isSleepCommand,
  parseScreenCommand,
  parseVoiceConfirmation,
  customerClarificationAnswer,
  shouldAutoCommitVoiceDraft,
  shouldAutoAddNamedCustomer,
  parseWakeWord,
} from "../lib/wakeWord";
import { File } from "expo-file-system";
import { VoiceOrb, type OrbState } from "../components/VoiceOrb";
import { BrandMark } from "../components/BrandMark";
import * as nativeWake from "../lib/nativeWake";

type Tab =
  | "Home"
  | "Inventory"
  | "Khata"
  | "Expenses"
  | "Reports"
  | "Voice"
  | "Alerts"
  | "Settings";
const purple = "#6D28D9";
const tabs: { name: Tab; icon: any }[] = [
  { name: "Home", icon: Home },
  { name: "Inventory", icon: Package },
  { name: "Voice", icon: Mic },
  { name: "Khata", icon: Users },
  { name: "Reports", icon: BarChart3 },
];
const ASSISTANT_SCREENS = [
  "Home",
  "Inventory",
  "Khata",
  "Reports",
  "Expenses",
  "Alerts",
  "Settings",
  "Voice",
] as const;
const transactionLabels: Record<string, string> = {
  SALE: "Sale",
  PURCHASE: "Purchase",
  EXPENSE: "Expense",
  CUSTOMER_PAYMENT: "Payment received",
  SUPPLIER_PAYMENT: "Payment made",
  STOCK_ADJUSTMENT: "Stock adjustment",
  REVERSAL: "Reversal",
};
// Sales bring money in, everything else takes it out; adjustments and
// reversals are neither.
const transactionLabel = (t: any) =>
  transactionLabels[String(t.transaction_type || t.kind || "").toUpperCase()] ||
  (t.kind === "sale" ? "Sale" : "Purchase");
// Money in, money out, or neither, so the row icon and colour stay honest.
const transactionFlow = (t: any) => {
  const type = String(t.transaction_type || t.kind || "").toUpperCase();
  if (type === "SALE" || type === "CUSTOMER_PAYMENT")
    return { icon: ArrowDownLeft, tint: "#E5F8EB", color: "#16803B" };
  if (type === "PURCHASE" || type === "EXPENSE" || type === "SUPPLIER_PAYMENT")
    return { icon: ArrowUpRight, tint: "#FFF3E3", color: "#C26A10" };
  return { icon: History, tint: "#EEF2FF", color: "#4B5563" };
};
const card = (extra: any = {}) => [s.card, extra];
function Button({
  title,
  onPress,
  secondary = false,
  disabled = false,
  compact = false,
}: {
  title: string;
  onPress: () => void;
  secondary?: boolean;
  disabled?: boolean;
  compact?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      disabled={disabled}
      style={[
        compact ? s.actionButton : s.button,
        secondary && s.secondary,
        disabled && { opacity: 0.55 },
      ]}
    >
      <Text style={[s.buttonText, secondary && { color: "#4B5563" }]}>
        {title}
      </Text>
    </Pressable>
  );
}
function Metric({
  label,
  value,
  tint = "#F3EEFF",
  color = purple,
  icon: Icon = WalletCards,
}: {
  label: string;
  value: string;
  tint?: string;
  color?: string;
  icon?: any;
}) {
  return (
    <View style={[s.metric, { backgroundColor: tint }]}>
      <View style={s.metricTop}>
        <Text style={s.metricLabel}>{label}</Text>
        <Icon size={16} color={color} />
      </View>
      <Text style={[s.metricValue, { color }]}>{value}</Text>
    </View>
  );
}
function Field({
  label,
  value,
  onChange,
  placeholder,
  keyboardType = "default",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  keyboardType?: any;
}) {
  return (
    <View style={{ marginBottom: 13 }}>
      <Text style={s.fieldLabel}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        value={value}
        onChangeText={onChange}
        placeholder={placeholder}
        keyboardType={keyboardType}
        style={s.input}
      />
    </View>
  );
}
export default function App() {
  const router=useRouter();
  const params=useLocalSearchParams<{action?:string;party?:string;section?:string}>();
  const audioRecorder = useAudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    isMeteringEnabled: true,
  });
  const recorderState = useAudioRecorderState(audioRecorder, 350);
  const [wakeMode, setWakeMode] = useState(false);
  const [wakeArmed, setWakeArmed] = useState(false);
  const [wakeStatus, setWakeStatus] = useState("");
  const [showManualVoice, setShowManualVoice] = useState(false);
  const wakeActiveRef = useRef(false);
  const wakeArmedRef = useRef(false);
  const wakeLoopRunningRef = useRef(false);
  const latestMeteringRef = useRef<number | undefined>(undefined);
  const latestDraftRef = useRef<any>(null);
  const commitInFlightRef = useRef<string | null>(null);
  const busyRef = useRef(false);
  const modalRef = useRef("");
  const insets = useSafeAreaInsets();
  const tab = useAppStore((state) => state.tab);
  const setTab = useAppStore((state) => state.setTab);
  const language = useAppStore((state) => state.language);
  const setLanguage = useAppStore((state) => state.setLanguage);
  const [flow, setFlow] = useState<
      | "checking"
      | "splash"
      | "onboarding"
      | "setup"
      | "language"
      | "permissions"
      | "app"
    >("checking"),
    [introPage, setIntroPage] = useState(0),
    [shopName, setShopName] = useState("Anand Kirana Store"),
    [ownerName, setOwnerName] = useState(""),
    [shopType, setShopType] = useState("Grocery / Kirana"),
    [modal, setModal] = useState<
      | ""
      | "sale"
      | "purchase"
      | "product"
      | "productDetail"
      | "expense"
      | "payment"
      | "voice"
      | "success"
      | "review"
      | "adjust"
    >(""),
    [query, setQuery] = useState(""),
    [selected, setSelected] = useState<any>(null),
    [selectedProduct, setSelectedProduct] = useState<any>(null),
    [editingProductId, setEditingProductId] = useState<number | null>(null),
    [quantity, setQuantity] = useState("1"),
    [cart, setCart] = useState<any[]>([]),
    [person, setPerson] = useState(""),
    [payment, setPayment] = useState("cash"),
    [paymentKind, setPaymentKind] = useState<
      "customer_collection" | "supplier_payment"
    >("customer_collection"),
    [paymentPreview, setPaymentPreview] = useState<any>(null),
    [paymentAmount, setPaymentAmount] = useState(""),
    [preview, setPreview] = useState<any>(null),
    [successTxn, setSuccessTxn] = useState<any>(null),
    [draft, setDraft] = useState<any>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [productName, setProductName] = useState(""),
    [unit, setUnit] = useState("kg"),
    [price, setPrice] = useState(""),
    [stock, setStock] = useState(""),
    [expenseTitle, setExpenseTitle] = useState(""),
    [expenseAmount, setExpenseAmount] = useState(""),
    [command, setCommand] = useState(""),
    [transcribing, setTranscribing] = useState(false);
  const [assistantState, setAssistantState] = useState<OrbState>("idle");
  const [voiceLog, setVoiceLog] = useState<
    { role: "user" | "assistant"; text: string }[]
  >([]);
  const [lastReply, setLastReply] = useState("");
  const lastReplyRef = useRef("");
  const [liveTranscript, setLiveTranscript] = useState("");
  const [heardAnything, setHeardAnything] = useState(false);
  const [alwaysListen, setAlwaysListen] = useState(false);
  const [overlayOk, setOverlayOk] = useState(true);
  const [voiceNote, setVoiceNote] = useState("");
  const alwaysListenRef = useRef(false);
  const conversationUntilRef = useRef(0);
  const manualRecordingRef = useRef(false);
  const manualHeardRef = useRef(false);
  const manualLastSpeechRef = useRef(0);
  const manualStartedRef = useRef(0);
  const assistantOpenRef = useRef(false);
  const nativeWakeHandlerRef = useRef<(event: nativeWake.WakeEvent) => void>(
    () => {},
  );
  const autoStop = useRef<ReturnType<typeof setTimeout> | null>(null);
  const transcribeGuard = useRef(false);
  const qc = useQueryClient();
  const [clarification, setClarification] = useState(""),
    [priceOverride, setPriceOverride] = useState(""),
    [amountPaid, setAmountPaid] = useState(""),
    [discount, setDiscount] = useState(""),
    [cashPart, setCashPart] = useState(""),
    [upiPart, setUpiPart] = useState("");
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api("/health"),
    retry: 0,
    refetchInterval: 30000,
  });
  const shopConfigured = health.data?.shop_configured;
  const shop = useQuery({
    queryKey: ["shop"],
    queryFn: () => api("/shops/current"),
    enabled: !health.isLoading && shopConfigured !== false,
    retry: false,
  });
  const dataEnabled = !!shop.data || (flow === "app" && health.isError);
  const dashboard = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => cached("dashboard",dashboardData),
    enabled: dataEnabled,
    networkMode:"always",
  });
  const products = useQuery({ queryKey: ["products"], queryFn: () => cached("products",listProducts), enabled: dataEnabled, networkMode:"always" });
  const customers = useQuery({
    queryKey: ["customers"],
    queryFn: () => cached("customers",()=>listParties("customers")),
    enabled: dataEnabled,
    networkMode:"always",
  });
  const suppliers = useQuery({
    queryKey: ["suppliers"],
    queryFn: () => cached("suppliers",()=>listParties("suppliers")),
    enabled: dataEnabled,
    networkMode:"always",
  });
  const txns = useQuery({
    queryKey: ["transactions"],
    queryFn: () => cached("transactions",async () =>
      (await api("/transactions")).items.map(displayTransaction)),
    enabled: dataEnabled,
    networkMode:"always",
  });
  const expenses = useQuery({ queryKey: ["expenses"], queryFn: () => cached("expenses", expenseData), enabled: dataEnabled, networkMode:"always" });
  useEffect(() => {
    let mounted = true;
    AsyncStorage.getItem("voiceledger.setup.complete")
      .then((value) => {
        if (mounted) setFlow(value === "yes" ? "app" : "splash");
      })
      .catch(() => {
        if (mounted) setFlow("splash");
      });
    return () => {
      mounted = false;
    };
  }, []);
  useEffect(() => {
    if (flow === "app" && (shopConfigured === false || (shop.error instanceof ApiError && shop.error.status === 404))) {
      void AsyncStorage.removeItem("voiceledger.setup.complete").catch(() => {});
      setFlow("setup");
    }
  }, [flow, shopConfigured, shop.error]);
  useEffect(() => {
    if (flow !== "splash") return;
    const timer = setTimeout(() => setFlow("onboarding"), 1000);
    return () => clearTimeout(timer);
  }, [flow]);
  const hydratedShopId = useRef<number | null>(null);
  useEffect(() => {
    if (shop.data && hydratedShopId.current !== shop.data.id) {
      hydratedShopId.current = shop.data.id;
      setShopName(shop.data.name);
      setOwnerName(shop.data.owner_name || "");
      setShopType(shop.data.shop_type || "Grocery / Kirana");
      setLanguage(
        (Object.keys(languageCodes) as (keyof typeof languageCodes)[]).find(
          (key) => languageCodes[key] === shop.data.preferred_language,
        ) || "English",
      );
    }
  }, [shop.data, setLanguage]);
  const refresh = () => qc.invalidateQueries();
  const {t}=useTranslation();
  useEffect(()=>{void i18n.changeLanguage(language==="Mixed"?"en":languageCodes[language])},[language]);
  const outbox = useOutbox(()=>{void refresh()});
  const [unsent,setUnsent]=useState<QueuedPayload|null>(null);
  const closeModal=()=>{
    if(busy)return;
    setModal("");setPreview(null);setPaymentPreview(null);setUnsent(null);setError("");
    // A deep link that opened this sheet must not reopen it on the next visit.
    if(params.action||params.party) router.setParams({action:undefined,party:undefined});
  };
  const previewOrKeep = async (payload:QueuedPayload)=>{
    setUnsent(null);
    try { return await previewTransaction(payload); }
    catch (error) { if(error instanceof ApiError && error.status===0) setUnsent(payload); throw error; }
  };
  const queueOffline = async ()=>{
    if(!unsent||busy)return;
    setBusy(true);
    try {await outbox.enqueue(unsent);setUnsent(null);setModal("");setError("");setTab("Alerts")}
    catch(error){fail(error)} finally {setBusy(false)}
  };
  const fail = (e: any) =>
    setError(e?.message || "Something went wrong. Please try again.");
  const openTxn = (kind: "sale" | "purchase") => {
    setSelected(null);
    setQuantity("1");
    setCart([]);
    setPerson("");
    setAmountPaid("");
    setDiscount("");
    setCashPart("");
    setUpiPart("");
    setPriceOverride("");
    setUnsent(null);
    setPayment(kind === "sale" ? "cash" : "unpaid");
    setPreview(null);
    setError("");
    setModal(kind);
  };
  const openPayment = (
    kind: "customer_collection" | "supplier_payment",
    name: string,
  ) => {
    setPaymentKind(kind);
    setPerson(name);
    setPaymentAmount("");
    setPayment("cash");
    setPaymentPreview(null);
    setUnsent(null);
    setError("");
    setModal("payment");
  };
  useEffect(()=>{
    if(flow!=="app")return;
    const action=params.action;
    if(action==="collect" || action==="pay"){
      setTab("Khata");openPayment(action==="collect"?"customer_collection":"supplier_payment",params.party||"");
    }else if(action==="credit"||action==="purchase"){
      setTab("Khata");openTxn(action==="credit"?"sale":"purchase");setPerson(params.party||"");if(action==="credit")setPayment("credit");
    }else if(params.section && [...tabs.map(x=>x.name),"Alerts","Settings","Expenses"].includes(params.section)){
      setTab(params.section as Tab);
    }
    // Route params restore the destination, not subsequent local form edits.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[flow,params.action,params.party,params.section,setTab]);
  const [partyKind,setPartyKind]=useState<"Customers"|"Suppliers">("Customers");
  const [partySearch,setPartySearch]=useState("");
  const [stockFilter,setStockFilter]=useState("All"),[categoryFilter,setCategoryFilter]=useState("All categories");
  const preparePayment = async () => {
    setBusy(true);
    setError("");
    try {
      const customer = paymentKind === "customer_collection";
      setPaymentPreview(
        await previewOrKeep({
          transaction_type: customer ? "CUSTOMER_PAYMENT" : "SUPPLIER_PAYMENT",
          [customer ? "customer_name" : "supplier_name"]: person,
          amount_paise: paise(paymentAmount),
          payment_method: payment,
        }),
      );
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const [spoken, setSpoken] = useState(true);
  useEffect(() => {
    void AsyncStorage.getItem("voiceledger.spoken")
      .then((v) => {
        if (v === "off") setSpoken(false);
      })
      .catch(() => {});
  }, []);
  useEffect(() => {
    void AsyncStorage.getItem("voiceledger.alwaysListen")
      .then((v) => {
        if (v === "on") {
          setAlwaysListen(true);
          alwaysListenRef.current = true;
        }
      })
      .catch(() => {});
  }, []);
  // Resume hands-free listening on launch, but only when the shopkeeper has
  // already granted the microphone. This never raises a surprise permission
  // dialog; the first run still asks from the mic button.
  useEffect(() => {
    if (flow !== "app") return;
    let timer: ReturnType<typeof setTimeout> | null = null;
    void (async () => {
      try {
        const [pref, permission] = await Promise.all([
          AsyncStorage.getItem("voiceledger.wake"),
          getRecordingPermissionsAsync(),
        ]);
        if (pref === "on" && permission.granted && !wakeActiveRef.current) {
          timer = setTimeout(() => {
            void startWakeMode(false);
          }, 1400);
        }
      } catch {
        // Persisted preference is best-effort only.
      }
    })();
    return () => {
      if (timer) clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flow]);
  const ttsLocale = (lang?: string) => {
    if (lang === "ta") return "ta-IN";
    if (lang === "hi") return "hi-IN";
    if (lang === "te") return "te-IN";
    return "en-IN";
  };
  // Android only speaks a language when its voice data is installed. Asking
  // for a missing voice makes the engine read the text with the wrong voice,
  // which sounds like gibberish, so the real voice list is checked first.
  const voiceLocalesRef = useRef<{ language: string; identifier: string }[]>([]);
  const [voiceLocales, setVoiceLocales] = useState<string[]>([]);
  useEffect(() => {
    void Speech.getAvailableVoicesAsync()
      .then((voices) => {
        const list = (voices || [])
          .filter((v) => !!v.language)
          .map((v) => ({
            language: v.language.replace("_", "-").toLowerCase(),
            identifier: v.identifier,
          }));
        voiceLocalesRef.current = list;
        setVoiceLocales([...new Set(list.map((v) => v.language))]);
      })
      .catch(() => {});
  }, []);
  const hasVoiceFor = (code: string) =>
    voiceLocalesRef.current.some((v) => v.language === code || v.language.startsWith(code.slice(0, 2) + "-"));
  const pickVoice = (lang?: string) => {
    const wanted = ttsLocale(lang);
    const list = voiceLocalesRef.current;
    if (!list.length) return { language: wanted, voice: undefined };
    const exact = list.find((v) => v.language === wanted.toLowerCase());
    if (exact) return { language: exact.language, voice: exact.identifier };
    const family = list.find((v) => v.language.startsWith(wanted.slice(0, 2) + "-"));
    if (family) return { language: family.language, voice: family.identifier };
    const indian = list.find((v) => v.language === "en-in");
    if (indian) return { language: "en-IN", voice: indian.identifier };
    return { language: undefined, voice: undefined };
  };
  const speak = (message: string, remember = true) => {
    if (!message) return;
    if (remember) {
      lastReplyRef.current = message;
      setLastReply(message);
    }
    setVoiceNote("");
    if (!spoken) {
      setAssistantState("idle");
      return;
    }
    setAssistantState("speaking");
    const wantLang = /[\u0B80-\u0BFF]/u.test(message) ? "ta"
      : /[\u0900-\u097F]/u.test(message) ? "hi"
      : /[\u0C00-\u0C7F]/u.test(message) ? "te"
      : "en";
    const picked = pickVoice(wantLang);
    // No voice for this language means the words would be read with a foreign
    // voice. Keep the text on screen and stay quiet instead of speaking noise.
    if (wantLang !== "en" && !picked.language?.toLowerCase().startsWith(wantLang)) {
      setAssistantState("idle");
      setVoiceNote(
        `${ttsLocale(wantLang)} voice is not installed on this phone. The reply is shown in the text bubble.`,
      );
      return;
    }
    try {
      Speech.speak(message, {
        language: picked.language,
        voice: picked.voice,
        onDone: () => setAssistantState((prev) => (prev === "speaking" ? "idle" : prev)),
        onStopped: () => setAssistantState((prev) => (prev === "speaking" ? "idle" : prev)),
        onError: () => setAssistantState("error"),
      });
    } catch {
      setAssistantState("idle");
    }
  };
  const repeatReply = () => {
    if (!lastReplyRef.current) {
      speak("I haven’t replied yet. Ask me a shop question first.", false);
      return;
    }
    speak(lastReplyRef.current);
  };
  const handleVoiceControl = (text: string, allowRepeat = true) => {
    const wake = parseWakeWord(text);
    const phrase = wake.matched ? wake.remainder : text;
    const pending = latestDraftRef.current?.status;
    if (allowRepeat && isRepeatCommand(phrase)) {
      repeatReply();
    } else if (
      ["draft", "reversal_draft", "clarification"].includes(pending) &&
      parseVoiceConfirmation(phrase) === "cancel"
    ) {
      latestDraftRef.current = null;
      setDraft(null);
      setPreview(null);
      setClarification("");
      setError("");
      speak("Cancelled. Nothing was saved.");
    } else {
      return false;
    }
    setLiveTranscript(text);
    wakeArmedRef.current = false;
    setWakeArmed(false);
    conversationUntilRef.current = Date.now() + 12_000;
    return true;
  };
  // The Android permission dialog is a separate window. If it opens while the
  // voice sheet is on top it is hidden and the button looks dead, so the
  // permission is always requested before the sheet opens and never hangs
  // silently.
  const ensureMicPermission = async () => {
    const existing = await requestRecordingPermissionsAsync();
    if (existing.granted || !existing.canAskAgain) return existing;
    return requestRecordingPermissionsAsync();
  };
  const openVoiceRecorder = async () => {
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      if (!health.data?.transcription_configured)
        throw new Error(
          health.isError
            ? "Can't reach the shop server. Check your connection and try again."
            : "Voice transcription is not set up on the server yet. Type your command instead.",
        );
      const permission = await ensureMicPermission();
      if (!permission.granted)
        throw new Error(
          "Microphone permission was denied. Allow it in Settings, or type your command instead.",
        );
      setModal("voice");
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const openExpense = () => {
    setExpenseTitle("");
    setExpenseAmount("");
    setExpenseCategory("Miscellaneous");
    setExpenseMethod("cash");
    setPreview(null);
    setUnsent(null);
    setError("");
    setModal("expense");
  };
  const openAdjustment = () => {
    setPreview(null);
    setAdjustment("");
    setAdjustReason("");
    setUnsent(null);
    setError("");
    setModal("adjust");
  };
  const saveConfirmed = async (p: any, replace: (value: any) => void, auto = false): Promise<boolean> => {
    if (!p || (!auto && busy) || commitInFlightRef.current) return false;
    commitInFlightRef.current = p.draft_id;
    setBusy(true);
    setError("");
    try {
      const saved = await commitTransaction(p);
      setSuccessTxn({...displayTransaction(saved.transaction), stockChanges:p.stock_changes, accountChanges:p.account_changes});
      setModal(auto || wakeActiveRef.current ? "" : "success");
      latestDraftRef.current = null;
      setDraft(null);
      replace(null);
      void refresh();
      const updates=[
        ...p.stock_changes.map((row:any)=>`${row.product_name} stock is now ${row.after} ${row.unit}.`),
        ...p.account_changes.map((row:any)=>`${row.name} has ${row.after_paise/100} rupees outstanding.`),
      ];
      const reply = `Transaction recorded. ${p.total} rupees. ${updates.slice(0,3).join(" ")}`;
      if (auto) setVoiceLog((prev) => [...prev.slice(-11), { role: "assistant", text: reply }]);
      speak(reply);
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.detail.preview) {
        replace(displayPreview(e.detail.preview));
      }
      fail(e);
      return false;
    } finally {
      commitInFlightRef.current = null;
      setBusy(false);
    }
  };
  const confirmPayment = () => saveConfirmed(paymentPreview, setPaymentPreview);
  const confirmReversal = async (rev: any) => {
    if (!rev?.transaction_id || busy) return;
    setBusy(true);
    setError("");
    try {
      await post(`/transactions/${rev.transaction_id}/reverse`, {
        idempotency_key: `rev-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        reason: "Voice reversal",
        confirmed: true,
        expected_preview_hash: rev.preview_hash,
      });
      setDraft(null);
      void refresh();
      speak("Transaction reversed.");
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const stopWakeMode = async (announce?: string, persist = true) => {
    wakeActiveRef.current = false;
    wakeArmedRef.current = false;
    conversationUntilRef.current = 0;
    setWakeMode(false);
    setWakeArmed(false);
    setWakeStatus("");
    setAssistantState((prev) => (prev === "listening" ? "idle" : prev));
    if (persist) {
      void AsyncStorage.setItem("voiceledger.wake", "off").catch(() => {});
      if (alwaysListenRef.current) {
        alwaysListenRef.current = false;
        setAlwaysListen(false);
        void AsyncStorage.setItem("voiceledger.alwaysListen", "off").catch(() => {});
        void nativeWake.stopNativeWake();
      }
    }
    if (recorderState.isRecording && !manualRecordingRef.current) {
      try {
        await audioRecorder.stop();
        await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      } catch {}
    }
    if (announce) speak(announce, false);
  };
  const startWakeMode = async (announce = true) => {
    if (wakeActiveRef.current) return;
    setError("");
    if (!health.data?.transcription_configured) {
      fail(
        new Error(
          health.isError
            ? "Can't reach the shop server. Check your connection and try again."
            : "Voice transcription is not set up on the server yet.",
        ),
      );
      return;
    }
    const permission = await ensureMicPermission();
    if (!permission.granted) {
      fail(new Error("Microphone permission was denied. Allow it in Settings."));
      return;
    }
    wakeActiveRef.current = true;
    wakeArmedRef.current = false;
    conversationUntilRef.current = 0;
    setWakeMode(true);
    setWakeArmed(false);
    setWakeStatus('Listening for "Hey VoiceLedger"…');
    setAssistantState("listening");
    void AsyncStorage.setItem("voiceledger.wake", "on").catch(() => {});
    if (announce)
      speak(
        "Hands free mode on. Say Hey VoiceLedger anytime. Say go sleep to stop.",
        false,
      );
    void runWakeLoop();
  };
  const toggleWakeMode = async () => {
    setError("");
    if (wakeActiveRef.current) {
      await stopWakeMode("Going to sleep. Tap the microphone to wake me up.");
      return;
    }
    await startWakeMode();
  };
  // After a one-off command, quietly return to hands-free listening when the
  // shopkeeper asked for it. The short delay lets TTS finish first.
  const resumeForegroundListening = () => {
    if (!alwaysListenRef.current) return;
    setTimeout(() => {
      if (!wakeActiveRef.current && !busyRef.current) {
        void startWakeMode(false);
      }
    }, 1400);
  };
  const startBackgroundListening = async (): Promise<boolean> => {
    if (!nativeWake.nativeWakeSupported) return false;
    const permission = await ensureMicPermission();
    if (!permission.granted) return false;
    await nativeWake.ensureNotificationPermission();
    return nativeWake.startNativeWake();
  };
  const toggleAlwaysListen = async () => {
    const next = !alwaysListen;
    setError("");
    setAlwaysListen(next);
    alwaysListenRef.current = next;
    void AsyncStorage.setItem(
      "voiceledger.alwaysListen",
      next ? "on" : "off",
    ).catch(() => {});
    if (!next) {
      await nativeWake.stopNativeWake();
      if (wakeActiveRef.current) await stopWakeMode(undefined, false);
      return;
    }
    if (!nativeWake.nativeWakeSupported) {
      setAlwaysListen(false);
      alwaysListenRef.current = false;
      setError(
        "Screen-off listening needs the VoiceLedger Android build. In Expo Go, keep the app open to use the wake word.",
      );
      return;
    }
    const started = await startBackgroundListening();
    if (!started) {
      setAlwaysListen(false);
      alwaysListenRef.current = false;
      setError(
        "Could not start the background listener. Check microphone and notification permissions.",
      );
      return;
    }
    // The native service waits paused while the app is open so the two
    // listeners never fight over the microphone.
    if (!wakeActiveRef.current) void startWakeMode(false);
  };
  useEffect(() => {
    if (!alwaysListen || !nativeWake.nativeWakeSupported) return;
    void startBackgroundListening();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [alwaysListen]);
  useEffect(() => {
    if (!nativeWake.nativeWakeSupported) return;
    void nativeWake
      .canDrawOverlays()
      .then((ok) => setOverlayOk(ok))
      .catch(() => {});
  }, [alwaysListen]);
  const startRecording = async () => {
    setError("");
    setBusy(true);
    try {
      if (!health.data?.transcription_configured)
        throw new Error(
          health.isError
            ? "Can't reach the shop server. Check your connection and try again."
            : "Voice transcription is not set up on the server yet. Type your command instead.",
        );
      await Speech.stop();
      const permission = await ensureMicPermission();
      if (!permission.granted)
        throw new Error(
          "Microphone permission was denied. Allow it in Settings, or type your command instead.",
        );
      await setAudioModeAsync({
        allowsRecording: true,
        playsInSilentMode: true,
      });
      await audioRecorder.prepareToRecordAsync();
      audioRecorder.record({ forDuration: 60 });
      manualRecordingRef.current = true;
      manualHeardRef.current = false;
      manualStartedRef.current = Date.now();
      manualLastSpeechRef.current = 0;
      setHeardAnything(false);
      setLiveTranscript("");
      setAssistantState("listening");
      // The recorder stops itself at 60s. The polled state can flip to false
      // before a poll lands in the last half second, so a timer is the
      // backstop that guarantees the recording is always transcribed.
      if (autoStop.current) clearTimeout(autoStop.current);
      autoStop.current = setTimeout(() => { void stopAndTranscribe(); }, 60_000);
    } catch (e) {
      manualRecordingRef.current = false;
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const handlePendingVoice = async (text: string): Promise<boolean> => {
    const pending = latestDraftRef.current;
    if (pending?.status === "draft" || pending?.status === "reversal_draft") {
      const wake = parseWakeWord(text);
      if (parseVoiceConfirmation(wake.matched ? wake.remainder : text) !== "confirm") return false;
      if (pending.status === "draft") {
        await saveConfirmed(displayPreview(pending.preview), setPreview);
      } else {
        await confirmReversal(pending.reversal_preview);
      }
      conversationUntilRef.current = Date.now() + 12_000;
      return true;
    }
    if (pending?.status !== "clarification") return false;
    const answer = customerClarificationAnswer(text, pending);
    if (parseVoiceConfirmation(answer) === "confirm") {
      speak("Please say the missing detail, or say cancel.");
      return true;
    }
    await receiveIntent(
      await post("/voice/clarify", {
        intent: pending.intent,
        answer,
        field: pending.missing_fields[0],
      }),
    );
    return true;
  };
  const stopAndTranscribe = async () => {
    if (transcribeGuard.current) return;
    transcribeGuard.current = true;
    manualRecordingRef.current = false;
    if (autoStop.current) {
      clearTimeout(autoStop.current);
      autoStop.current = null;
    }
    setBusy(true);
    setTranscribing(true);
    setAssistantState("thinking");
    setError("");
    try {
      if (recorderState.isRecording) await audioRecorder.stop();
      await setAudioModeAsync({
        allowsRecording: false,
        playsInSilentMode: true,
      });
      if (!audioRecorder.uri)
        throw new Error(
          "No audio was recorded. Try again or type the command.",
        );
      const uri=audioRecorder.uri;
      let text:string;
      try {text=await transcribeAudio(uri);}
      finally {releaseAudio(uri);}
      setModal("");
      setTab("Voice");
      setLiveTranscript(text);
      if (!text.trim()) throw new Error("I did not catch that. Please say it again.");
      if (handleVoiceControl(text)) return;
      if (await handlePendingVoice(text)) {
        setWakeStatus(wakeActiveRef.current ? 'Listening for "Hey VoiceLedger"…' : "");
        return;
      }

      const wake = parseWakeWord(text);
      const effectiveText = wake.matched && wake.remainder ? wake.remainder : text;
      setCommand(effectiveText);
      // Voice-first: the spoken command is understood straight away, and the
      // transcript stays in the box so the shopkeeper can correct it.
      await understand(effectiveText);
    } catch (e) {
      setAssistantState("error");
      fail(e);
    } finally {
      setBusy(false);
      setTranscribing(false);
      transcribeGuard.current = false;
      resumeForegroundListening();
    }
  };
  const cancelRecording = async () => {
    if (busy) return;
    manualRecordingRef.current = false;
    setAssistantState((prev) => (prev === "listening" ? "idle" : prev));
    if (autoStop.current) {
      clearTimeout(autoStop.current);
      autoStop.current = null;
    }
    try {
      if (recorderState.isRecording) await audioRecorder.stop();
      if(audioRecorder.uri)releaseAudio(audioRecorder.uri);
      await setAudioModeAsync({allowsRecording:false,playsInSilentMode:true});
    } catch (error) {
      fail(error);
    } finally {
      setModal("");
    }
  };
  useEffect(()=>{
    if(modal==="voice" && !busy && recorderState.isRecording && recorderState.durationMillis>=59_500)
      void stopAndTranscribe();
  },[modal,busy,recorderState.isRecording,recorderState.durationMillis]);
  // Siri-style end-of-speech detection for the big orb. When the phone reports
  // metering, stop shortly after the shopkeeper finishes talking instead of
  // making them tap again.
  useEffect(() => {
    if (!manualRecordingRef.current || !recorderState.isRecording) return;
    const level = recorderState.metering;
    if (typeof level === "number" && level > -159) {
      if (level > -52) {
        manualHeardRef.current = true;
        manualLastSpeechRef.current = Date.now();
        if (!heardAnything) setHeardAnything(true);
      } else if (
        manualHeardRef.current &&
        Date.now() - manualLastSpeechRef.current >= 1400
      ) {
        void stopAndTranscribe();
      }
    }
    if (Date.now() - manualStartedRef.current >= 20000) {
      void stopAndTranscribe();
    }
  }, [recorderState.metering, recorderState.isRecording, heardAnything]);
  useEffect(() => {
    latestMeteringRef.current = recorderState.metering;
  }, [recorderState.metering]);
  useEffect(() => {
    latestDraftRef.current = draft;
  }, [draft]);
  useEffect(() => {
    busyRef.current = busy;
  }, [busy]);
  useEffect(() => {
    modalRef.current = modal;
  }, [modal]);

  const sleepMs = (ms: number) => new Promise((res) => setTimeout(res, ms));

  const runWakeLoop = async () => {
    if (wakeLoopRunningRef.current) return;
    wakeLoopRunningRef.current = true;
    try {
      while (wakeActiveRef.current) {
        // Wait while TTS is speaking so the mic never hears its own voice.
        while (wakeActiveRef.current && (await Speech.isSpeakingAsync())) {
          await sleepMs(180);
        }
        // Wait while a manual recording, modal, or request is using the mic.
        while (
          wakeActiveRef.current &&
          (manualRecordingRef.current || modalRef.current === "voice" || busyRef.current)
        ) {
          await sleepMs(220);
        }
        if (!wakeActiveRef.current) break;
        setAssistantState("listening");

        let hadSpeech = false;
        let sawMetering = false;
        try {
          await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
          await audioRecorder.prepareToRecordAsync();
          audioRecorder.record();
          const startedAt = Date.now();
          let lastSpeechAt = 0;

          while (
            wakeActiveRef.current &&
            !manualRecordingRef.current &&
            modalRef.current !== "voice"
          ) {
            await sleepMs(180);
            const level = latestMeteringRef.current;
            if (typeof level === "number" && level > -159) {
              sawMetering = true;
              if (level > -52) {
                hadSpeech = true;
                lastSpeechAt = Date.now();
              } else if (hadSpeech && Date.now() - lastSpeechAt >= 900) {
                break;
              }
            }
            const elapsed = Date.now() - startedAt;
            if (elapsed >= (hadSpeech ? 10_000 : 4500)) {
              break;
            }
          }

          await audioRecorder.stop();
          await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
          const uri = audioRecorder.uri;
          if (!uri) continue;

          const inConversation = Date.now() < conversationUntilRef.current;
          // If the device does not report metering, always transcribe the chunk.
          const shouldTranscribe =
            !sawMetering || hadSpeech || wakeArmedRef.current || inConversation;
          if (!shouldTranscribe) {
            releaseAudio(uri);
            continue;
          }

          setAssistantState("thinking");
          setWakeStatus(
            wakeArmedRef.current || inConversation ? "Understanding…" : "Listening…",
          );
          let text = "";
          try {
            text = await transcribeAudio(uri);
          } finally {
            releaseAudio(uri);
          }
          if (!wakeActiveRef.current) break;
          const trimmed = text.trim();
          if (!trimmed) {
            setAssistantState("listening");
            setWakeStatus(
              wakeArmedRef.current || inConversation
                ? "Speak your command…"
                : 'Listening for "Hey VoiceLedger"…',
            );
            continue;
          }
          setLiveTranscript(trimmed);

          if (isSleepCommand(trimmed)) {
            await stopWakeMode(
              "Going to sleep. Tap the mic or say Hey VoiceLedger to wake me.",
            );
            break;
          }

          if (handleVoiceControl(trimmed, inConversation || wakeArmedRef.current || parseWakeWord(trimmed).matched)) {
            setWakeStatus('Listening for "Hey VoiceLedger"…');
            continue;
          }
          if (await handlePendingVoice(trimmed)) {
            wakeArmedRef.current = false;
            setWakeArmed(false);
            setWakeStatus('Listening for "Hey VoiceLedger"…');
            continue;
          }

          const wake = parseWakeWord(trimmed);
          const screen = parseScreenCommand(trimmed);
          if (wake.matched) {
            if (wake.remainder) {
              wakeArmedRef.current = false;
              setWakeArmed(false);
              setWakeStatus(`Heard: "${wake.remainder}"`);
              setCommand(wake.remainder);
              await understand(wake.remainder);
            } else {
              wakeArmedRef.current = true;
              setWakeArmed(true);
              conversationUntilRef.current = Date.now() + 12_000;
              setWakeStatus("Wake word heard! Speak your command…");
              speak("Yes, listening.", false);
            }
          } else if (wakeArmedRef.current || inConversation) {
            wakeArmedRef.current = false;
            setWakeArmed(false);
            setWakeStatus(`Heard: "${trimmed}"`);
            setCommand(trimmed);
            await understand(trimmed);
          } else if (screen) {
            // A short "open reports" still works when the model is unavailable.
            setTab(screen as Tab);
            speak(`Opening ${screen}.`);
          } else {
            setWakeStatus('Listening for "Hey VoiceLedger"…');
          }
          if (wakeActiveRef.current) {
            setWakeStatus('Listening for "Hey VoiceLedger"…');
          }
        } catch {
          // Never stop hands-free mode on a transient error; keep listening.
          try {
            await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
          } catch {}
          setAssistantState("listening");
          setWakeStatus('Listening for "Hey VoiceLedger"…');
          await sleepMs(400);
        }
      }
    } finally {
      wakeLoopRunningRef.current = false;
    }
  };
  // Hand the microphone to the native service when the app leaves the screen,
  // and take it back when the shopkeeper returns. The service stays alive in
  // between, so Android never has to start a foreground service from the
  // background.
  useEffect(() => {
    if (!nativeWake.nativeWakeSupported) return;
    const subscription = AppState.addEventListener("change", (next) => {
      if (next === "background") {
        if (!alwaysListenRef.current) return;
        void stopWakeMode(undefined, false);
        setTimeout(() => {
          if (AppState.currentState === "background" && alwaysListenRef.current) {
            void nativeWake.resumeNativeWake();
          }
        }, 300);
      } else if (next === "active") {
        void nativeWake.pauseNativeWake();
        resumeForegroundListening();
      }
    });
    return () => subscription.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const addCartItem = () => {
    try {
      if (!selected) throw new Error("Choose a product first.");
      if (!/^\d+(\.\d{1,3})?$/.test(quantity) || !(Number(quantity) > 0))
        throw new Error(
          "Enter a positive quantity with up to three decimal places.",
        );
      if (cart.some((i) => i.product_id === selected.id))
        throw new Error(
          "Remove the existing line before changing its quantity.",
        );
      const override = priceOverride.trim() ? paise(priceOverride) : undefined;
      setCart((prev) => [
        ...prev,
        {
          product_id: selected.id,
          product_name: selected.name,
          quantity,
          unit_price_paise: override,
        },
      ]);
      setSelected(null);
      setQuantity("1");
      setPriceOverride("");
      setError("");
    } catch (e) {
      fail(e);
    }
  };
  const createPreview = async () => {
    if (!cart.length) {
      setError("Add at least one product.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      setPreview(
        await previewOrKeep({
          transaction_type: modal === "sale" ? "SALE" : "PURCHASE",
          items: cart,
          [modal === "sale" ? "customer_name" : "supplier_name"]:
            person.trim() || null,
          payment_method: payment,
          discount_paise: paise(discount || "0"),
          amount_paid_paise:
            ["cash", "upi"].includes(payment) && amountPaid.trim()
              ? paise(amountPaid)
              : null,
          payments:
            payment === "mixed"
              ? [
                  { method: "cash", amount_paise: paise(cashPart || "0") },
                  { method: "upi", amount_paise: paise(upiPart || "0") },
                ]
              : [],
        }),
      );
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const confirm = () => saveConfirmed(preview, setPreview);
  const [cost, setCost] = useState(""),
    [category, setCategory] = useState(""),
    [sku, setSku] = useState(""),
    [aliases, setAliases] = useState(""),
    [reorder, setReorder] = useState("5");
  const [active,setActive]=useState(true),[openingReview,setOpeningReview]=useState(false);
  const [adjustment,setAdjustment]=useState(""),[adjustReason,setAdjustReason]=useState("");
  const productDetail=useQuery({queryKey:["product",selectedProduct?.id],queryFn:()=>api(`/products/${selectedProduct.id}`),enabled:modal==="productDetail"&&!!selectedProduct});
  const stockPreview=async()=>{
    setBusy(true);setError("");
    try {setPreview(await previewTransaction({transaction_type:"STOCK_ADJUSTMENT",product_id:selectedProduct.id,adjustment_quantity:adjustment,reason:adjustReason.trim()}))}
    catch(error){fail(error)}finally{setBusy(false)}
  };
  const saveProduct = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const payload = {
        name: productName.trim(),
        unit,
        category: category || "General",
        sku: sku || null,
        aliases: aliases
          .split(",")
          .map((a) => a.trim())
          .filter(Boolean),
        selling_price_paise: paise(price),
        cost_price_paise: paise(cost || "0"),
        reorder_level: reorder || "0",
        is_active:active,
      };
      if(!editingProductId && Number(stock)>0 && !openingReview){setOpeningReview(true);return;}
      if (editingProductId)
        await patch(`/products/${editingProductId}`, payload);
      else await post("/products", { ...payload, opening_stock: stock || "0" });
      setModal("");
      void refresh();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const editSelectedProduct = () => {
    if (!selectedProduct) return;
    setEditingProductId(selectedProduct.id);
    setProductName(selectedProduct.name);
    setUnit(selectedProduct.unit);
    setPrice(String(selectedProduct.price));
    setCost(String(selectedProduct.cost));
    setCategory(selectedProduct.category);
    setSku(selectedProduct.sku || "");
    setAliases(selectedProduct.aliases.join(", "));
    setReorder(String(selectedProduct.reorder_level));
    setActive(selectedProduct.is_active);
    setOpeningReview(false);
    setModal("product");
  };
  const [expenseCategory, setExpenseCategory] = useState("Miscellaneous"),
    [expenseMethod, setExpenseMethod] = useState("cash");
  const saveExpense = async () => {
    setBusy(true);
    setError("");
    try {
      setPreview(
        await previewOrKeep({
          transaction_type: "EXPENSE",
          category: expenseCategory,
          description: expenseTitle,
          amount_paise: paise(expenseAmount),
          payment_method: expenseMethod,
        }),
      );
      setModal("expense");
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const receiveIntent = async (r: any, allowAutoAdd = true) => {
    latestDraftRef.current = r;
    if (allowAutoAdd && shouldAutoAddNamedCustomer(r)) {
      try {
        const clarified = await post("/voice/clarify", {
          intent: r.intent,
          answer: `Add customer ${r.new_customer_name.trim()}`,
          field: r.missing_fields[0],
        });
        await receiveIntent(clarified, false);
      } catch (e) {
        setDraft(r);
        fail(e);
      }
      return;
    }
    if (shouldAutoCommitVoiceDraft(r)) {
      if (r.transcript) {
        setLiveTranscript(r.transcript);
        setVoiceLog((prev) => [...prev.slice(-11), { role: "user", text: r.transcript }]);
      }
      // Keep the draft only if the commit failed so it can be retried.
      if (!await saveConfirmed(displayPreview(r.preview), setPreview, true)) setDraft(r);
      return;
    }
    setDraft(r);
    if (r.customer_added || r.answer?.kind === "CREATE_CUSTOMER") void refresh();
    let reply = "";
    if (r.spoken_reply) {
      reply = r.spoken_reply;
    } else {
      reply =
        r.answer?.text ||
        r.clarification_question ||
        r.message ||
        "Try another command.";
    }
    const transcript: string = r.transcript || "";
    if (transcript) setLiveTranscript(transcript);
    setVoiceLog((prev) => [
      ...prev.slice(-11),
      ...(transcript ? [{ role: "user" as const, text: transcript }] : []),
      { role: "assistant" as const, text: reply },
    ]);
    setLastReply(reply);

    // Voice navigation: "open reports", "show my khata", "go to inventory".
    const target = r.navigate || r.answer?.navigate || r.answer?.data?.screen;
    if (target && ASSISTANT_SCREENS.includes(target)) {
      setError("");
      setTab(target as Tab);
    }

    if (r.action === "start_listening" && !wakeActiveRef.current) {
      void startWakeMode(false);
    }
    speak(reply);
    if (r.action === "stop_listening") {
      void stopWakeMode();
    }
    if (wakeActiveRef.current) {
      wakeArmedRef.current = false;
      setWakeArmed(false);
      conversationUntilRef.current = Date.now() + 12_000;
    }
  };
  const understand = async (text: string) => {
    if (handleVoiceControl(text)) return;
    setAssistantState("thinking");
    setLiveTranscript(text);
    try {
      if (await handlePendingVoice(text)) return;
      const result = await post("/voice/interpret", {
        text: text.trim(),
      });
      await receiveIntent(result);
      return result;
    } catch (e) {
      setAssistantState("error");
      throw e;
    }
  };
  // A wake event from the Android foreground service. The service already
  // paused itself, so the app can safely take the microphone.
  nativeWakeHandlerRef.current = (event) => {
    setTab("Voice");
    void nativeWake.pauseNativeWake();
    const transcript = (event.transcript || "").trim();
    if (transcript) {
      setCommand(transcript);
      setLiveTranscript(transcript);
      setBusy(true);
      void understand(transcript)
        .catch(fail)
        .finally(() => {
          setBusy(false);
          resumeForegroundListening();
        });
    } else {
      void startRecording();
    }
  };
  useEffect(() => {
    if (!nativeWake.nativeWakeSupported) return;
    const timer = setInterval(async () => {
      const event = await nativeWake.consumeNativeWakeEvent();
      if (event) nativeWakeHandlerRef.current(event);
    }, 900);
    return () => clearInterval(timer);
  }, []);
  const runCommand = async () => {
    setBusy(true);
    setError("");
    try {
      await understand(command);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const submitClarification = async (answer = clarification) => {
    if (handleVoiceControl(answer)) return;
    setBusy(true);
    setError("");
    try {
      await handlePendingVoice(answer);
      setClarification("");
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const saveProfile = async (next: "language" | "permissions" | "app") => {
    setBusy(true);
    setError("");
    try {
      const payload = {
        name: shopName,
        owner_name: ownerName,
        shop_type: shopType,
        preferred_language: languageCodes[language],
      };
      if (!shop.data) {
        try {
          await post("/shops", payload);
        } catch (err) {
          if (err instanceof ApiError && err.status === 409) {
            await patch("/shops/current", payload);
          } else {
            throw err;
          }
        }
      } else {
        await patch("/shops/current", payload);
      }
      hydratedShopId.current = null;
      void refresh();
      setFlow(next);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };
  const finishSetup = async () => {
    await saveProfile("language");
  };
  const selectSetupLanguage = async (value: keyof typeof languageCodes) => {
    setLanguage(value);
    try {
      await patch("/shops/current", {
        preferred_language: languageCodes[value],
      });
      void refresh();
      setError("");
      setFlow("permissions");
    } catch (e) {
      fail(e);
    }
  };
  const saveSettings = () => saveProfile("app");
  const finishPermissions = async () => {
    await AsyncStorage.setItem("voiceledger.setup.complete", "yes");
    setFlow("app");
  };
  const enableMicAndFinish = async () => {
    try {
      const permission = await requestRecordingPermissionsAsync();
      if (!permission.granted)
        throw new Error(
          "Microphone permission was not granted. You can continue with manual entry.",
        );
      await finishPermissions();
    } catch (e) {
      fail(e);
    }
  };
  const heading = (title: string, sub?: string, right?: React.ReactNode) => (
    <View style={s.heading}>
      <View>
        <Text style={s.h1}>{title}</Text>
        {sub ? <Text style={s.sub}>{sub}</Text> : null}
      </View>
      {right}
    </View>
  );
  const topbar = (
    <View style={s.topbar}>
      <View style={s.brand}>
        <View style={s.logo}>
          <BrandMark size={20} />
        </View>
        <Text numberOfLines={1} style={s.brandName}>VoiceLedger</Text>
      </View>
      <View style={s.topActions}>
        <View style={s.online}>
          <View
            style={[
              s.dot,
              { backgroundColor: health.isError ? "#D97706" : "#16A34A" },
            ]}
          />
          <Text style={s.onlineText}>
            {health.isError
              ? "Offline"
              : health.isLoading
                ? "Checking"
                : "Online"}
          </Text>
        </View>
        <Pressable accessibilityRole="button" accessibilityLabel="Alerts and synchronization" onPress={() => {setError("");setTab("Alerts");if(params.action||params.party)router.setParams({action:undefined,party:undefined});}} style={s.bell}>
          <Bell size={18} color="#374151" />
          {(dashboard.data?.low_stock_count || 0) > 0 ? (
            <View style={s.badge} />
          ) : null}
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={t("Settings")} onPress={() => {setError("");setTab("Settings");if(params.action||params.party)router.setParams({action:undefined,party:undefined});}} style={s.bell}>
          <SettingsIcon size={19} color="#374151"/>
        </Pressable>
      </View>
    </View>
  );
  const content = () => {
    if (tab === "Home")
      return (
        <>
          <View style={s.greeting}>
            <View style={{ flex: 1, minWidth: 150 }}>
              <Text style={s.goodMorning}>Shop overview {dashboard.data?.shop?.is_demo ? "· Demo shop" : ""}</Text>
              <Text style={s.shopName}>
                {dashboard.data?.shop_name || shopName}
              </Text>
            </View>
            <Text style={s.date}>
              {new Date().toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric",
              })}
            </Text>
          </View>
          {dashboard.data && <View style={[s.notice,{marginTop:12}]}>
            <Text style={s.previewLine}>Cash collected {formatINR(dashboard.data.cash_collected_paise/100)} · UPI collected {formatINR(dashboard.data.upi_collected_paise/100)}</Text>
            <Text style={s.previewLine}>Expenses {formatINR(dashboard.data.today_expenses)} · {dashboard.data.low_stock_count} stock alert{dashboard.data.low_stock_count === 1 ? "" : "s"}</Text>
          </View>}
          <View style={s.grid}>
            <Metric
              label={t("Today’s sales")}
              value={formatINR(dashboard.data?.today_sales)}
              tint="#E7F9EE"
              color="#12833E"
              icon={ArrowDownLeft}
            />
            <Metric
              label="Est. profit"
              value={formatINR(dashboard.data?.estimated_profit)}
              tint="#F1EAFE"
              icon={BarChart3}
            />
            <Metric
              label="Customer dues"
              value={formatINR(dashboard.data?.customer_dues)}
              tint="#EAF2FF"
              color="#2563EB"
              icon={Users}
            />
            <Metric
              label="Supplier dues"
              value={formatINR(dashboard.data?.supplier_dues)}
              tint="#FFF0EC"
              color="#DC4C2E"
              icon={ArrowUpRight}
            />
          </View>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Speak to your shop"
            onPress={() => { setError(""); void openVoiceRecorder(); }}
            style={s.voiceCard}
          >
            <View style={s.micCircle}>
              <Mic color="white" size={24} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={s.voiceTitle}>{t("Speak to your shop")}</Text>
              <Text style={s.voiceSub}>
                Record a sale, check stock or ask a question
              </Text>
            </View>
            <ChevronRight color={purple} />
          </Pressable>
          <View style={s.sectionHeader}>
            <Text style={s.sectionTitle}>{t("Quick actions")}</Text>
          </View>
          <View style={s.quickGrid}>
            {[
              ["Add sale", () => openTxn("sale"), ArrowDownLeft],
              ["Add purchase", () => openTxn("purchase"), ArrowUpRight],
              ["Inventory", () => setTab("Inventory"), Package],
              ["Khata", () => setTab("Khata"), Users],
              ["Expenses", () => setTab("Expenses"), ReceiptIndianRupee],
              ["Reports", () => setTab("Reports"), BarChart3],
            ].map(([label, fn, Icon]: any) => (
              <Pressable key={label} onPress={fn} style={s.quick}>
                <View style={s.quickIcon}>
                  <Icon size={19} color={purple} />
                </View>
                <Text style={s.quickLabel}>{t(label)}</Text>
              </Pressable>
            ))}
          </View>
          <View style={s.sectionHeader}>
            <Text style={s.sectionTitle}>Recent activity</Text>
            <Pressable accessibilityRole="button" style={s.linkBtn} onPress={() => router.push("/transactions")}>
              <Text style={s.link}>See all</Text>
            </Pressable>
          </View>
          <View style={card()}>
            {(dashboard.data?.recent_transactions || []).length === 0 ? (
              <Empty
                title="No transactions yet"
                text="Your confirmed sales and purchases will show here."
              />
            ) : (
              (dashboard.data?.recent_transactions || []).map((t: any) => {
                const flow = transactionFlow(t);
                const Icon = flow.icon;
                return (
                  <Pressable key={t.id} accessibilityRole="button" onPress={() => router.push(`/transactions/${t.record_id}`)} style={s.row}>
                    <View style={[s.rowIcon, { backgroundColor: flow.tint }]}>
                      <Icon size={17} color={flow.color} />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={s.rowTitle}>
                        {transactionLabel(t)}
                        {t.person_name ? ` · ${t.person_name}` : ""}
                      </Text>
                      <Text style={s.rowSub}>
                        {new Date(t.created_at).toLocaleTimeString("en-IN", {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}{" "}
                        · {t.payment}
                      </Text>
                    </View>
                    <Text style={s.amount}>{formatINR(t.total)}</Text>
                  </Pressable>
                );
              })
            )}
          </View>
        </>
      );
    if (tab === "Inventory")
      return (
        <>
          {heading(
            "Inventory",
            "Your products and stock levels",
            <Pressable
              style={s.roundAdd}
              accessibilityRole="button"
              accessibilityLabel="Add product"
              onPress={() => {
                setSelectedProduct(null);
                setEditingProductId(null);
                setCost("");setCategory("");setSku("");setAliases("");setReorder("5");setActive(true);setOpeningReview(false);setError("");
                setProductName("");
                setUnit("kg");
                setPrice("");
                setStock("");
                setModal("product");
              }}
            >
              <Plus color="white" size={20} />
            </Pressable>,
          )}
          <View style={s.search}>
            <Search size={17} color="#667085" />
            <TextInput
              value={query}
              accessibilityLabel="Search products"
              onChangeText={setQuery}
              placeholder="Search products..."
              style={s.searchInput}
            />
          </View>
          <Choices values={["All","Low stock","Out of stock","Inactive"]} value={stockFilter} onChange={setStockFilter}/>
          <Choices values={["All categories",...new Set<string>((products.data||[]).map((p:any)=>p.category))]} value={categoryFilter} onChange={setCategoryFilter}/>
          <Button title="Search inventory by voice" secondary onPress={()=>setTab("Voice")}/>
          <View style={card()}>
            {(products.data || [])
              .filter((p: any) => (stockFilter==="Inactive"? !p.is_active : p.is_active)
                && (categoryFilter==="All categories"||p.category===categoryFilter)
                && (stockFilter!=="Low stock"||p.is_low_stock)
                && (stockFilter!=="Out of stock"||p.is_out_of_stock)
                && [p.name,p.sku,...p.aliases].some(value=>value?.toLowerCase().includes(query.toLowerCase())))
              .map((p: any) => (
                <Pressable
                  onPress={() => {
                    setSelectedProduct(p);
                    setModal("productDetail");
                  }}
                  style={s.row}
                  key={p.id}
                >
                  <View style={[s.rowIcon, { backgroundColor: "#F0EAFE" }]}>
                    <Package size={18} color={purple} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowTitle}>{p.name}</Text>
                    <Text style={s.rowSub}>
                      {formatINR(p.price)} / {p.unit}
                    </Text>
                  </View>
                  <View style={{ alignItems: "flex-end" }}>
                    <Text
                      style={[
                        s.stock,
                        {
                          color:
                            p.stock <= p.low_stock_at ? "#D97706" : "#16803B",
                        },
                      ]}
                    >
                      {p.stock} {p.unit}
                    </Text>
                    <Text style={s.rowSub}>
                      {p.stock <= p.low_stock_at ? "Low stock" : "In stock"}
                    </Text>
                  </View>
                </Pressable>
              ))}
          </View>
          <View style={s.actionRow}>
            <Button
              title="Add purchase"
              secondary
              compact
              onPress={() => openTxn("purchase")}
            />
            <Button
              title="Record sale"
              compact
              onPress={() => openTxn("sale")}
            />
          </View>
        </>
      );
    if (tab === "Khata")
      return (
        <>
          {heading("Digital Khata", "Customer and supplier accounts")}
          <Choices values={["Customers","Suppliers"]} value={partyKind} onChange={value=>setPartyKind(value as typeof partyKind)}/>
          <Field label="Search accounts" value={partySearch} onChange={setPartySearch}/>
          <Button title={partyKind==="Customers"?"Add customer":"Add supplier"} secondary onPress={()=>router.push(`/accounts/${partyKind.toLowerCase()}/new`)}/>
          {partyKind==="Customers"?<>
          <Text style={s.sectionTitle}>Customers owing you</Text>
          <View style={card()}>
            {(customers.data || []).filter((p:any)=>p.name.toLowerCase().includes(partySearch.toLowerCase())).map((p: any) => (
              <View key={p.id} style={s.row}>
                <View style={[s.rowIcon, { backgroundColor: "#F1EAFE" }]}>
                  <Users color={purple} size={17} />
                </View>
                <Pressable accessibilityRole="button" style={{ flex: 1 }} onPress={()=>router.push(`/accounts/customers/${p.id}`)}>
                  <Text style={s.rowTitle}>{p.name}</Text>
                  <Text style={s.rowSub}>Customer account</Text>
                </Pressable>
                <View style={{ alignItems: "flex-end", gap: 3 }}>
                  <Text
                    style={[
                      s.amount,
                      { color: p.balance > 0 ? "#D92D20" : "#16803B" },
                    ]}
                  >
                    {formatINR(p.balance)}
                  </Text>
                  {p.balance > 0 ? (
                    <Pressable
                      style={s.miniButton}
                      onPress={() => openPayment("customer_collection", p.name)}
                    >
                      <Text style={s.miniButtonText}>Receive</Text>
                    </Pressable>
                  ) : null}
                </View>
              </View>
            ))}
          </View>
          <View style={[s.notice, { marginTop: 12 }]}>
            <Text style={s.noticeTitle}>Collections</Text>
            <Text style={s.rowSub}>
              Payments and credit entries update balances when confirmed.
            </Text>
            <Button
              title="Record a credit sale"
              onPress={() => {openTxn("sale");setPayment("credit")}}
            />
          </View>
          </>:<>
          <Text style={[s.sectionTitle, { marginTop: 24 }]}>
            Supplier balances
          </Text>
          <View style={card()}>
            {(suppliers.data || []).filter((p:any)=>p.name.toLowerCase().includes(partySearch.toLowerCase())).map((p: any) => (
              <View key={p.id} style={s.row}>
                <View style={[s.rowIcon, { backgroundColor: "#FFF0EC" }]}>
                  <Package color="#D75B3B" size={17} />
                </View>
                <Pressable accessibilityRole="button" style={{flex:1}} onPress={()=>router.push(`/accounts/suppliers/${p.id}`)}><Text style={s.rowTitle}>{p.name}</Text></Pressable>
                <View style={{ alignItems: "flex-end", gap: 3 }}>
                  <Text style={s.amount}>{formatINR(p.balance)}</Text>
                  {p.balance > 0 ? (
                    <Pressable
                      style={s.miniButton}
                      onPress={() => openPayment("supplier_payment", p.name)}
                    >
                      <Text style={s.miniButtonText}>Pay</Text>
                    </Pressable>
                  ) : null}
                </View>
              </View>
            ))}
          </View>
          </>}
        </>
      );
    if (tab === "Expenses")
      return (
        <>
          {heading(
            "Expenses",
            "Keep your daily costs in one place",
            <Pressable style={s.roundAdd} accessibilityLabel="Add expense" onPress={openExpense}>
              <Plus color="white" size={20} />
            </Pressable>,
          )}
          <Metric
            label="Today's expenses"
            value={formatINR(dashboard.data?.today_expenses)}
            tint="#FFF4E5"
            color="#B45309"
            icon={ReceiptIndianRupee}
          />
          <View style={s.sectionHeader}>
            <Text style={s.sectionTitle}>Recent expenses</Text>
          </View>
          <View style={card()}>
            {(expenses.data || []).length === 0 ? (
              <Empty
                title="No expenses recorded"
                text="Add rent, transport, electricity and other costs."
              />
            ) : (
              (expenses.data || []).map((e: any) => (
                <View style={s.row} key={e.id}>
                  <View style={[s.rowIcon, { backgroundColor: "#FFF3E9" }]}>
                    <ReceiptIndianRupee color="#B45309" size={17} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowTitle}>{e.title}</Text>
                    <Text style={s.rowSub}>
                      {new Date(e.created_at).toLocaleDateString("en-IN")}
                    </Text>
                  </View>
                  <Text style={s.amount}>{formatINR(e.amount)}</Text>
                </View>
              ))
            )}
          </View>
          <Button title="Add expense" onPress={openExpense} />
        </>
      );
    if (tab === "Alerts")
      return (
        <>
          {heading(
            "Alerts & reminders",
            "Items and balances that need attention",
          )}
          <View style={s.notice}>
            <Text style={s.noticeTitle}>Synchronization</Text>
            {!outbox.entries.length && <Text style={s.rowSub}>No local drafts or pending transactions.</Text>}
            {outbox.entries.map(entry=><View key={entry.id} style={{gap:8,marginTop:8}}>
              <Text style={s.rowTitle}>{entry.payload.transaction_type.replaceAll("_"," ")} · {entry.state.replaceAll("_"," ")}</Text>
              {!!entry.message && <Text style={s.rowSub}>{entry.message}</Text>}
              {entry.state==="NEEDS_CONFIRMATION" && entry.preview && <>
                <PreviewDetails preview={displayPreview(entry.preview)}/>
                <Button title="Confirm queued transaction" onPress={()=>void outbox.sync(entry,true)}/>
              </>}
              {["DRAFT","FAILED","CONFLICT","PENDING"].includes(entry.state) && <View style={s.actionRow}>
                <Button title="Retry sync" secondary compact onPress={()=>void outbox.sync(entry,entry.state==="PENDING")}/>
                {["DRAFT","FAILED","CONFLICT"].includes(entry.state) && <Button title="Discard" secondary compact onPress={()=>void outbox.remove(entry.id)}/>}
              </View>}
            </View>)}
          </View>
          <View
            style={[
              s.notice,
              {
                borderColor: "#FED7AA",
                borderWidth: 1,
                backgroundColor: "#FFF7ED",
              },
            ]}
          >
            <Text style={s.noticeTitle}>
              Low stock ·{" "}
              {products.data?.filter((p: any) => p.is_active && p.stock <= p.low_stock_at)
                .length || 0}{" "}
              items
            </Text>
            {(products.data || [])
              .filter((p: any) => p.is_active && p.stock <= p.low_stock_at)
              .map((p: any) => (
                <View key={p.id} style={s.alertRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowTitle}>{p.name}</Text>
                    <Text style={s.rowSub}>
                      {p.stock} {p.unit} remaining · threshold {p.low_stock_at}
                    </Text>
                  </View>
                  <Pressable
                    style={s.miniButton}
                    onPress={() => openTxn("purchase")}
                  >
                    <Text style={s.miniButtonText}>Restock</Text>
                  </Pressable>
                </View>
              ))}
          </View>
          <View style={s.sectionHeader}>
            <Text style={s.sectionTitle}>Customer payments due</Text>
          </View>
          <View style={card()}>
            {(customers.data || [])
              .filter((p: any) => p.balance > 0)
              .map((p: any) => (
                <View key={p.id} style={s.row}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowTitle}>{p.name}</Text>
                    <Text style={s.rowSub}>Outstanding balance</Text>
                  </View>
                  <Text style={s.amount}>{formatINR(p.balance)}</Text>
                  <Pressable
                    style={s.miniButton}
                    onPress={() => openPayment("customer_collection", p.name)}
                  >
                    <Text style={s.miniButtonText}>Receive</Text>
                  </Pressable>
                </View>
              ))}
          </View>
          <View style={s.sectionHeader}>
            <Text style={s.sectionTitle}>Supplier payments due</Text>
          </View>
          <View style={card()}>
            {(suppliers.data || [])
              .filter((p: any) => p.balance > 0)
              .map((p: any) => (
                <View key={p.id} style={s.row}>
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowTitle}>{p.name}</Text>
                    <Text style={s.rowSub}>Outstanding balance</Text>
                  </View>
                  <Text style={s.amount}>{formatINR(p.balance)}</Text>
                  <Pressable
                    style={s.miniButton}
                    onPress={() => openPayment("supplier_payment", p.name)}
                  >
                    <Text style={s.miniButtonText}>Pay</Text>
                  </Pressable>
                </View>
              ))}
          </View>
        </>
      );
    if (tab === "Settings")
      return (
        <>
          {heading("Settings & more", "Shop profile and preferences")}
          {!!error && <Text style={s.errorText}>{error}</Text>}
          <Button title={spoken ? "Turn spoken responses off" : "Turn spoken responses on"} secondary onPress={()=>{
            setSpoken(!spoken);void AsyncStorage.setItem("voiceledger.spoken",spoken?"off":"on").catch(fail);
            if(spoken) void Speech.stop();
          }}/>
          {Platform.OS !== "web" ? (
            <View style={card({ marginTop: 12 })}>
              <Text style={s.rowTitle}>Spoken reply languages on this phone</Text>
              <Text style={s.rowSub}>
                {voiceLocales.length === 0
                  ? "Checking the phone's text-to-speech voices…"
                  : (["en-in", "ta-in", "hi-in", "te-in"] as const)
                      .map((code) => {
                        const label =
                          code === "en-in" ? "English"
                          : code === "ta-in" ? "Tamil"
                          : code === "hi-in" ? "Hindi"
                          : "Telugu";
                        return `${hasVoiceFor(code) ? "✓" : "✗"} ${label}`;
                      })
                      .join("   ")}
              </Text>
              <Text style={[s.rowSub, { marginTop: 4 }]}>
                {voiceLocales.length === 0
                  ? " "
                  : (["ta-in", "hi-in", "te-in"] as const).every((c) => hasVoiceFor(c))
                    ? "Voice replies work in every supported language."
                    : "A ✗ language still works by voice — the reply is written on screen instead of spoken. Install that voice in Android Settings → Text-to-speech to hear it."}
              </Text>
            </View>
          ) : null}
          <View style={card({ marginTop: 12 })}>
            <Pressable
              accessibilityRole="switch"
              accessibilityState={{ checked: alwaysListen }}
              onPress={() => {
                void toggleAlwaysListen();
              }}
              style={{ flexDirection: "row", alignItems: "center", gap: 12 }}
            >
              <View style={{ flex: 1 }}>
                <Text style={s.rowTitle}>Always listen (screen off)</Text>
                <Text style={s.rowSub}>
                  {nativeWake.nativeWakeSupported
                    ? alwaysListen
                      ? "On · say Hey VoiceLedger even when the phone is locked"
                      : "Off · turn on the Android background listener"
                    : "Needs the VoiceLedger Android build. Expo Go can only listen while the app is open."}
                </Text>
                {nativeWake.nativeWakeSupported ? (
                  <Text style={[s.rowSub, { marginTop: 4 }]}>
                    On Xiaomi / POCO, allow Autostart and set Battery saver to
                    No restrictions.
                  </Text>
                ) : null}
                {nativeWake.nativeWakeSupported && !overlayOk ? (
                  <Pressable
                    onPress={() => {
                      void nativeWake.openOverlaySettings().then(() => {
                        setTimeout(() => {
                          void nativeWake
                            .canDrawOverlays()
                            .then((ok) => setOverlayOk(ok))
                            .catch(() => {});
                        }, 1200);
                      });
                    }}
                    style={{ marginTop: 6 }}
                  >
                    <Text
                      style={{
                        fontSize: 12,
                        fontWeight: "700",
                        color: purple,
                      }}
                    >
                      Allow display over other apps so the app opens on the lock
                      screen →
                    </Text>
                  </Pressable>
                ) : null}
              </View>
              <View style={[s.pill, alwaysListen && s.pillActive]}>
                <Text style={[s.pillText, alwaysListen && { color: purple }]}>
                  {alwaysListen ? "On" : "Off"}
                </Text>
              </View>
            </Pressable>
          </View>
          <Button title="Export transactions (CSV)" secondary onPress={()=>{
            const url=`${API_BASE}/export/transactions`;
            if(Platform.OS==="web") window.location.assign(url);
            else void Linking.openURL(url).catch(fail);
          }}/>
          <Button title="Export inventory (CSV)" secondary onPress={()=>{
            const url=`${API_BASE}/export/inventory`;
            if(Platform.OS==="web") window.location.assign(url);
            else void Linking.openURL(url).catch(fail);
          }}/>
          {health.data?.demo_mode && (
            <Button
              title={busy ? "Resetting…" : "Reset demo data"}
              secondary
              disabled={busy}
              onPress={()=>{
                void (async()=>{
                  setBusy(true);
                  setError("");
                  try {
                    await post("/demo/reset",{});
                    setDraft(null);
                    setPreview(null);
                    void refresh();
                  } catch (e) { fail(e); }
                  finally { setBusy(false); }
                })();
              }}
            />
          )}
          <View style={card()}>
            <View style={s.settingTitle}>
              <SettingsIcon size={18} color={purple} />
              <Text style={s.rowTitle}>Shop details</Text>
            </View>
            <Field label="Shop name" value={shopName} onChange={setShopName} />
            <Field
              label="Owner name"
              value={ownerName}
              onChange={setOwnerName}
            />
            <Text style={s.fieldLabel}>Shop type</Text>
            <View style={s.pills}>
              {["Grocery / Kirana", "Provision Store", "Wholesale"].map(
                (kind) => (
                  <Pressable
                    key={kind}
                    onPress={() => setShopType(kind)}
                    style={[s.pill, shopType === kind && s.pillActive]}
                  >
                    <Text
                      style={[
                        s.pillText,
                        shopType === kind && { color: purple },
                      ]}
                    >
                      {kind}
                    </Text>
                  </Pressable>
                ),
              )}
            </View>
          </View>
          <Text style={[s.sectionTitle, { marginTop: 20 }]}>Display language</Text>
          <Text style={s.rowSub}>Voice commands detect the spoken language automatically.</Text>
          <View style={s.languageChoices}>
            {(["English", "Hindi", "Tamil", "Telugu", "Mixed"] as const).map(
              (item) => (
                <Pressable
                  key={item}
                  onPress={() => setLanguage(item)}
                  style={[s.pill, language === item && s.pillActive]}
                >
                  <Text
                    style={[s.pillText, language === item && { color: purple }]}
                  >
                    {item}
                  </Text>
                </Pressable>
              ),
            )}
          </View>
          <Button
            title={busy ? "Saving…" : "Save settings"}
            onPress={saveSettings}
            disabled={busy}
          />
          <View style={[s.notice, { marginTop: 16 }]}>
            <Text style={s.noticeTitle}>Voice & AI</Text>
            <Text style={s.rowSub}>
              {health.data?.ai_configured
                ? "Groq services configured"
                : "AI key not configured · Manual entry and local typed commands remain available"}
            </Text>
            <Text style={s.rowSub}>
              VoiceLedger requests microphone permission only when you record.
            </Text>
          </View>
          <View style={[s.notice, { marginTop: 12 }]}>
            <Text style={s.noticeTitle}>Data & backup</Text>
            <Text style={s.rowSub}>
              VoiceLedger stores shop data in the local SQLite database. Docker
              keeps it in a persistent volume.
            </Text>
            <Text style={s.rowSub}>
              VoiceLedger · Version 1.0.0 · Currency INR
            </Text>
          </View>
        </>
      );
    if (tab === "Reports")
      return (
        <>
          {heading(
            "Business insights",
            "Numbers from your recorded transactions",
          )}
          <ReportSummary/>
          <View style={s.sectionHeader}>
            <Text style={s.sectionTitle}>Transactions</Text>
            <Pressable accessibilityRole="button" style={s.linkBtn} onPress={()=>router.push("/transactions")}><Text style={s.link}>Open history</Text></Pressable>
          </View>
          <View style={card()}>
            {(txns.data || []).length === 0 ? (
              <Empty
                title="No transactions yet"
                text="Confirmed activity will appear here."
              />
            ) : (
              (txns.data || []).map((t: any) => (
                <Pressable key={t.id} accessibilityRole="button" onPress={()=>router.push(`/transactions/${t.record_id}`)} style={s.row}>
                  <View style={[s.rowIcon, { backgroundColor: "#F0EAFE" }]}>
                    <History size={17} color={purple} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={s.rowTitle}>
                      {transactionLabel(t)}
                      {t.person_name ? ` · ${t.person_name}` : ""}
                    </Text>
                    <Text style={s.rowSub}>
                      {new Date(t.created_at).toLocaleDateString("en-IN")} ·{" "}
                      {t.payment}
                    </Text>
                  </View>
                  <Text style={s.amount}>{formatINR(t.total)}</Text>
                </Pressable>
              ))
            )}
          </View>
        </>
      );
    const orbState: OrbState = recorderState.isRecording
      ? "listening"
      : busy || transcribing
        ? "thinking"
        : assistantState === "speaking"
          ? "speaking"
          : assistantState === "error"
            ? "error"
            : wakeMode
              ? "listening"
              : "idle";
    const orbLevel =
      typeof recorderState.metering === "number" ? recorderState.metering : -60;
    const statusText = recorderState.isRecording
      ? heardAnything
        ? "Listening… speak now"
        : "Listening…"
      : busy || transcribing
        ? "Understanding…"
        : assistantState === "speaking"
          ? "Speaking…"
          : wakeMode
            ? wakeArmed
              ? "Listening to your command"
              : wakeStatus || 'Say "Hey VoiceLedger"…'
            : lastReply
              ? "Tap the orb to talk again"
              : "Tap the orb and speak";
    const hintText =
      draft?.status === "draft" || draft?.status === "reversal_draft"
        ? 'Say "Confirm" to save or "Cancel" to discard'
        : draft?.status === "clarification"
          ? draft.new_customer_name
            ? `Say "Yes" to add ${draft.new_customer_name}, or "Cancel". Confirm the sale separately.`
            : 'Say the missing detail, "Repeat that", or "Cancel"'
        : wakeMode
          ? 'Say "Hey VoiceLedger" then your command · Say "Go sleep" to stop'
          : 'Try "Sold 2 kg sugar to Ramesh on credit" or "Open reports"';
    const runSuggestion = (text: string) => {
      setError("");
      setCommand(text);
      setTab("Voice");
      void understand(text);
    };
    return (
      <>
        <View style={s.assistantHero}>
          <View style={s.assistantTopRow}>
            <View style={s.assistantLabelRow}>
              <View
                style={[
                  s.assistantDot,
                  {
                    backgroundColor: wakeMode
                      ? "#4ADE80"
                      : recorderState.isRecording
                        ? "#22D3EE"
                        : "#A78BFA",
                  },
                ]}
              />
              <Text style={s.assistantLabel}>VOICE ASSISTANT</Text>
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={wakeMode ? "Turn hands-free off" : "Turn hands-free on"}
              onPress={() => {
                setError("");
                void toggleWakeMode();
              }}
              style={[
                s.assistantModePill,
                wakeMode ? s.assistantModePillOn : s.assistantModePillOff,
              ]}
            >
              <Text
                style={[
                  s.assistantModePillText,
                  { color: wakeMode ? "#052E16" : "#E0E7FF" },
                ]}
              >
                {wakeMode ? "Hands-free ON" : "Hands-free OFF"}
              </Text>
            </Pressable>
          </View>

          <View style={s.orbStage}>
            <VoiceOrb
              state={orbState}
              level={orbLevel}
              size={188}
              disabled={busy && !recorderState.isRecording}
              onPress={() => {
                setError("");
                if (recorderState.isRecording) {
                  void stopAndTranscribe();
                } else if (busy || transcribing) {
                  return;
                } else if (wakeMode) {
                  void stopWakeMode("Hands free off.");
                } else {
                  void startRecording();
                }
              }}
            />
          </View>

          <Text style={s.assistantStatus}>{statusText}</Text>
          <Text style={s.assistantHint}>{hintText}</Text>

          {recorderState.isRecording ? (
            <View style={{ marginTop: 8 }}>
              <RecordingWave recording={recorderState.isRecording} />
            </View>
          ) : null}

          <View style={s.wakePills}>
            {DISPLAY_WAKE_WORDS.slice(0, 4).map((w) => (
              <View key={w} style={s.wakePill}>
                <Text style={s.wakePillText}>{w}</Text>
              </View>
            ))}
          </View>
          <Text
            style={[
              s.screenOffNote,
              { color: alwaysListen ? "#86EFAC" : "#818CF8" },
            ]}
          >
            {nativeWake.nativeWakeSupported
              ? alwaysListen
                ? "● Screen-off listening is on"
                : "○ Screen-off listening is off (Settings)"
              : "○ Screen-off listening needs the Android build"}
          </Text>
          {voiceNote ? <Text style={s.voiceNote}>{voiceNote}</Text> : null}

          <View style={s.assistantActions}>
            <Pressable
              accessibilityRole="button"
              onPress={() => {
                setError("");
                if (recorderState.isRecording) void stopAndTranscribe();
                else void startRecording();
              }}
              disabled={busy || transcribing}
              style={[s.assistantAction, s.assistantActionPrimary]}
            >
              <Mic color="#FFFFFF" size={16} />
              <Text style={s.assistantActionPrimaryText}>
                {recorderState.isRecording ? "Stop & send" : "Tap to talk"}
              </Text>
            </Pressable>
            <Pressable
              accessibilityRole="button"
              onPress={() => setShowManualVoice((v) => !v)}
              style={[s.assistantAction, s.assistantActionSecondary]}
            >
              <Text style={s.assistantActionSecondaryText}>
                {showManualVoice ? "Hide keyboard" : "Type instead"}
              </Text>
            </Pressable>
            {lastReply ? (
              <Pressable
                accessibilityRole="button"
                disabled={busy || recorderState.isRecording || assistantState === "speaking"}
                onPress={repeatReply}
                style={[s.assistantAction, s.assistantActionSecondary]}
              >
                <Text style={s.assistantActionSecondaryText}>Repeat reply</Text>
              </Pressable>
            ) : null}
            {wakeMode ? (
              <Pressable
                accessibilityRole="button"
                onPress={() => {
                  setError("");
                  void stopWakeMode("Going to sleep.");
                }}
                style={[s.assistantAction, s.assistantActionSecondary]}
              >
                <Text style={s.assistantActionSecondaryText}>Go sleep</Text>
              </Pressable>
            ) : null}
          </View>

          {voiceLog.length > 0 ? (
            <View style={s.conversation}>
              {voiceLog.slice(-6).map((entry, index) => (
                <View
                  key={`${entry.role}-${index}`}
                  style={[
                    s.bubble,
                    entry.role === "user" ? s.bubbleUser : s.bubbleAssistant,
                  ]}
                >
                  <Text
                    style={[
                      s.bubbleText,
                      entry.role === "user" ? s.bubbleUserText : s.bubbleAssistantText,
                    ]}
                  >
                    {entry.text}
                  </Text>
                </View>
              ))}
            </View>
          ) : null}
        </View>

        {!health.data?.transcription_configured && (
          <Text style={[s.rowSub, { marginTop: 10 }]}>
            {health.isError
              ? "Can't reach the shop server. Check your connection."
              : "Voice transcription is not set up on the server yet."}
          </Text>
        )}
        {!!error && <Text accessibilityRole="alert" style={[s.errorText, { marginTop: 10 }]}>{error}</Text>}

        {draft ? (
          <View style={[s.notice, { marginTop: 14 }]}>
            <Text style={s.noticeTitle}>
              {draft.status === "draft"
                ? 'Say "Confirm" or "Cancel"'
                : draft.status === "reversal_draft"
                  ? 'Confirm reversal ("Confirm" / "Cancel")'
                  : draft.status === "answer"
                    ? "Shop answer"
                    : draft.new_customer_name
                      ? `Say "Yes" to add ${draft.new_customer_name}, or "Cancel"`
                      : "Speak your answer"}
            </Text>
            {!!draft.transcript && (
              <Text style={[s.rowSub, { fontStyle: "italic" }]}>“{draft.transcript}”</Text>
            )}
            <Text style={{ fontSize: 16, fontWeight: "600", color: "#111827", marginVertical: 8 }}>
              {draft.answer?.text || draft.clarification_question || draft.message}
            </Text>
            {draft.status === "draft" && (
              <Button
                title="Review & confirm"
                onPress={() => {
                  setError("");
                  setPreview(displayPreview(draft.preview));
                  setModal("review");
                }}
              />
            )}
            {draft.status === "reversal_draft" && (
              <Button
                title="Confirm reversal"
                onPress={() => {
                  void confirmReversal(draft.reversal_preview);
                }}
                disabled={busy}
              />
            )}
            {draft.status === "clarification" && showManualVoice && (
              <>
                {draft.intent?.items?.map((item: any, index: number) => (
                  <Text key={index} style={s.previewLine}>
                    {item.quantity ?? "?"} {item.unit} {item.product_name}
                  </Text>
                ))}
                <Field label="Your answer" value={clarification} onChange={setClarification} />
                <Button
                  title="Submit answer"
                  onPress={() => void submitClarification()}
                  disabled={busy || !clarification.trim()}
                />
              </>
            )}
            {draft.status === "clarification" && (
              <>
                {draft.new_customer_name && (
                  <Button
                    title={`Add ${draft.new_customer_name} to Khata`}
                    disabled={busy}
                    onPress={() => void submitClarification(`Add customer ${draft.new_customer_name}`)}
                  />
                )}
                <Button title="Cancel command" secondary disabled={busy} onPress={() => handleVoiceControl("cancel")} />
              </>
            )}
          </View>
        ) : null}

        {showManualVoice && (
          <View style={[card({ marginTop: 14 })]}>
            <Field
              label="Type a shop command"
              value={command}
              onChange={setCommand}
              placeholder="Sold 2 kg sugar to Ramesh on credit..."
            />
            <Button
              title={busy ? "Understanding…" : "Understand command"}
              onPress={runCommand}
              disabled={busy || !command.trim()}
            />
            <Text style={[s.sectionTitle, { marginTop: 14 }]}>Quick examples</Text>
            {[
              "How much sugar is in stock?",
              "Sold 2 kg sugar to Ramesh on credit",
              "Bought 20 kg rice",
              "Add product Maggi at 14 rupees 20 packets",
              "Daily closing summary",
              "Undo last transaction",
            ].map((x) => (
              <Pressable key={x} style={s.suggestion} onPress={() => setCommand(x)}>
                <Text style={s.rowSub}>{x}</Text>
                <ChevronRight color="#9CA3AF" size={17} />
              </Pressable>
            ))}
          </View>
        )}
      </>
    );
  };
  if (flow === "checking" || flow === "splash")
    return (
      <View
        style={[
          s.splash,
          { paddingTop: insets.top, paddingBottom: insets.bottom },
        ]}
      >
        <View style={s.logoLarge}>
          <BrandMark size={55} />
        </View>
        <Text style={s.splashTitle}>VoiceLedger</Text>
        <Text style={s.splashTag}>Speak. Track. Grow.</Text>
        <View style={s.wave}>
          <Text style={s.waveText}>▂ ▅ ▃ ▇ ▄ ▆ ▂ ▅ ▃ ▇</Text>
        </View>
      </View>
    );
  if (flow === "onboarding") {
    const pages = [
      [
        "Manage your shop with your voice",
        "Record sales, check stock and update Khata with simple commands.",
      ],
      [
        "Keep your shop records together",
        "Track inventory, purchases, expenses and customer credit in one place.",
      ],
      [
        "Understand your business",
        "See clear summaries based on the transactions you confirm.",
      ],
    ];
    return (
      <View
        style={[
          s.wizard,
          { paddingTop: insets.top + 16, paddingBottom: insets.bottom + 16 },
        ]}
      >
        <Pressable style={s.skip} onPress={() => setFlow("setup")}>
          <Text style={s.link}>Skip</Text>
        </Pressable>
        <View style={s.onboardArt}>
          <View style={s.logoLarge}>
            <Mic color="white" size={40} />
          </View>
        </View>
        <Text style={s.onboardTitle}>{pages[introPage][0]}</Text>
        <Text style={s.onboardText}>{pages[introPage][1]}</Text>
        <View style={s.pager}>
          {pages.map((_, i) => (
            <View
              key={i}
              style={[s.pageDot, i === introPage && s.pageDotActive]}
            />
          ))}
        </View>
        <Button
          title={introPage === 2 ? "Get Started" : "Next"}
          onPress={() =>
            introPage === 2 ? setFlow("setup") : setIntroPage(introPage + 1)
          }
        />
        {health.data?.demo_mode !== false && (
          <Button
            title="Try Demo Shop"
            secondary
            onPress={() => {
              setShopName(shop.data?.name || "Anand Kirana Store");
              setFlow("language");
            }}
          />
        )}
      </View>
    );
  }
  if (flow === "setup")
    return (
      <View
        style={[
          s.wizard,
          { paddingTop: insets.top + 18, paddingBottom: insets.bottom + 15 },
        ]}
      >
        <Text style={s.kicker}>STEP 1 OF 3</Text>
        <Text style={s.h1}>Set up your shop</Text>
        <Text style={s.sub}>
          Your business details stay in this local database.
        </Text>
        {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
        <View style={{ height: 20 }} />
        <Field
          label="Shop name"
          value={shopName}
          onChange={setShopName}
          placeholder="e.g. Anand Kirana Store"
        />
        <Field
          label="Owner name"
          value={ownerName}
          onChange={setOwnerName}
          placeholder="Your name"
        />
        <Text style={s.fieldLabel}>Shop type</Text>
        <View style={s.pills}>
          {["Grocery / Kirana", "Provision Store", "Wholesale"].map((kind) => (
            <Pressable
              key={kind}
              onPress={() => setShopType(kind)}
              style={[s.pill, shopType === kind && s.pillActive]}
            >
              <Text
                style={[s.pillText, shopType === kind && { color: purple }]}
              >
                {kind}
              </Text>
            </Pressable>
          ))}
        </View>
        <View style={{ flex: 1 }} />
        <Button
          title={busy ? "Saving…" : "Create Shop"}
          disabled={busy || !shopName.trim()}
          onPress={finishSetup}
        />
        {health.data?.demo_mode !== false && (
          <Button
            title="Try Demo Shop"
            secondary
            onPress={() => {
              setShopName("Anand Kirana Store");
              setOwnerName("");
              setShopType("Grocery / Kirana");
              setFlow("language");
            }}
          />
        )}
      </View>
    );
  if (flow === "language")
    return (
      <View
        style={[
          s.wizard,
          { paddingTop: insets.top + 18, paddingBottom: insets.bottom + 15 },
        ]}
      >
        <Text style={s.kicker}>STEP 2 OF 3</Text>
        <Text style={s.h1}>Choose your language</Text>
        <Text style={s.sub}>
          Voice commands can be spoken in English, Hindi, Tamil, Telugu or mixed
          speech.
        </Text>
        {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
        {(["English", "Hindi", "Tamil", "Telugu", "Mixed"] as const).map(
          (item) => (
            <Pressable
              key={item}
              onPress={() => selectSetupLanguage(item)}
              style={[s.languageRow, language === item && s.languageSelected]}
            >
              <View style={s.languageBadge}>
                <Languages size={17} color={purple} />
              </View>
              <Text style={[s.rowTitle, { flex: 1 }]}>
                {item === "Tamil"
                  ? "தமிழ்"
                  : item === "Hindi"
                    ? "हिन्दी"
                    : item === "Telugu"
                      ? "తెలుగు"
                      : item === "Mixed"
                        ? "Mixed (Tanglish / Hinglish)"
                        : item}
              </Text>
              {language === item ? <Check color={purple} size={18} /> : null}
            </Pressable>
          ),
        )}
        <View style={{ flex: 1 }} />
        <Text style={s.sub}>You can change this later in Settings.</Text>
      </View>
    );
  if (flow === "permissions")
    return (
      <View
        style={[
          s.wizard,
          { paddingTop: insets.top + 18, paddingBottom: insets.bottom + 15 },
        ]}
      >
        <Text style={s.kicker}>STEP 3 OF 3</Text>
        <View style={s.permissionIcon}>
          <Mic color={purple} size={32} />
        </View>
        <Text style={s.h1}>Use your voice when ready</Text>
        <Text style={s.onboardText}>
          VoiceLedger asks for microphone access only when you choose to record.
          You can continue without it and use manual entry.
        </Text>
        {error ? (
          <View style={s.error}>
            <Text style={s.errorText}>{error}</Text>
          </View>
        ) : null}
        <View style={{ flex: 1 }} />
        <Button title="Enable microphone" onPress={enableMicAndFinish} />
        <Button
          title="Continue with manual entry"
          secondary
          onPress={finishPermissions}
        />
      </View>
    );
  return (
    <View
      style={[s.app, { paddingTop: Platform.OS === "web" ? 0 : insets.top }]}
    >
      {topbar}
      <ScrollView
        contentContainerStyle={s.body}
        keyboardShouldPersistTaps="handled"
      >
        {dashboard.isLoading && tab === "Home" ? (
          <ActivityIndicator color={purple} />
        ) : null}
        {dashboard.isError && tab === "Home" ? (
          <Pressable style={s.notice} onPress={() => dashboard.refetch()}>
            <Text style={s.noticeTitle}>Can't reach the shop database</Text>
            <Text style={s.rowSub}>
              Check that the API is running, then tap to retry.
            </Text>
          </Pressable>
        ) : null}
        {/* The Voice tab and the sheets show their own errors. */}
        {!!error && tab !== "Voice" && !modal ? (
          <View style={s.error}>
            <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>
          </View>
        ) : null}
        {content()}
        <Text style={s.footer}>
          {dashboard.data?.shop?.is_demo ? "Demo shop · " : ""}Data stays in this local installation
        </Text>
      </ScrollView>
      {tab !== "Voice" && !modal ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Open the voice assistant"
          onPress={() => {
            setError("");
            setTab("Voice");
            router.setParams({ section: "Voice", action: undefined, party: undefined });
            if (!wakeActiveRef.current && !recorderState.isRecording) {
              setTimeout(() => {
                void startRecording();
              }, 150);
            }
          }}
          style={[s.floatingMic, { bottom: 78 + insets.bottom }]}
        >
          <Mic color="white" size={24} />
        </Pressable>
      ) : null}
      <View
        style={[
          s.bottom,
          { height: 66 + insets.bottom, paddingBottom: insets.bottom },
        ]}
      >
        {tabs.map(({ name, icon: Icon }) => (
          <Pressable key={name} accessibilityRole="tab" accessibilityState={{selected:tab===name}} onPress={() => {
            setTab(name);setError("");router.setParams({section:name,action:undefined,party:undefined});
          }} style={s.tab}>
            {name === "Voice" ? <View style={s.micCircle}><Icon size={21} color="white"/></View> : <Icon size={20} color={tab === name ? purple : "#667085"} />}
            <Text
              style={[
                s.tabText,
                tab === name && { color: purple, fontWeight: "700" },
              ]}
            >
              {t(name)}
            </Text>
          </Pressable>
        ))}
      </View>
      <Modal
        transparent
        visible={!!modal && modal !== "voice"}
        animationType="slide"
        onRequestClose={closeModal}
      >
        <View style={s.scrim}>
          <View style={s.sheet}>
            <View style={s.sheetHead}>
              <Text style={s.h1}>
                {modal === "success"
                  ? "Transaction recorded"
                  : modal === "productDetail"
                    ? "Product details"
                    : preview
                      ? "Confirm transaction"
                      : modal === "sale"
                        ? "Add sale"
                        : modal === "purchase"
                          ? "Add purchase"
                          : modal === "product"
                            ? editingProductId
                              ? "Update product"
                              : "Add product"
                            : modal === "payment"
                              ? paymentKind === "customer_collection"
                                ? "Receive payment"
                                : "Pay supplier"
                              : modal === "adjust"
                                ? "Stock adjustment"
                                : "Add expense"}
              </Text>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Close"
                onPress={closeModal}
                disabled={busy}
              >
                <X color="#4B5563" />
              </Pressable>
            </View>
            <ScrollView keyboardShouldPersistTaps="handled">
              {error ? (
                <View style={s.error}>
                  <CircleAlert size={17} color="#B42318" />
                  <Text style={s.errorText}>{error}</Text>
                </View>
              ) : null}
              {unsent && <Button title="Keep as offline draft" secondary disabled={busy} onPress={queueOffline}/>}
              {modal === "success" ? (
                <View style={s.successPanel}>
                  <View style={s.successIcon}>
                    <Check color="white" size={34} />
                  </View>
                  <Text style={s.successTitle}>Transaction recorded!</Text>
                  <Text style={s.rowSub}>
                    {successTxn?.kind === "sale"
                      ? "Sale added and stock updated"
                      : successTxn?.kind === "purchase"
                        ? "Purchase added and stock updated"
                        : "Saved to your shop records"}
                  </Text>
                  <Text style={s.successAmount}>
                    {formatINR(successTxn?.total || 0)}
                  </Text>
                  {successTxn?.person_name ? (
                    <Text style={s.rowSub}>
                      {successTxn.person_name}'s account updated
                    </Text>
                  ) : null}
                  <Text style={s.rowSub}>
                    Reference {successTxn?.id || "—"}
                  </Text>
                  <Text style={s.rowSub}>Payment: {successTxn?.payment ?? "—"} · Saved on server</Text>
                  {successTxn?.stockChanges?.map((row:any)=><Text key={row.product_id} style={s.rowSub}>{row.product_name}: {row.after} {row.unit} remaining</Text>)}
                  {successTxn?.accountChanges?.map((row:any,index:number)=><Text key={index} style={s.rowSub}>{row.name}: {formatINR(row.after_paise/100)} outstanding</Text>)}
                  {successTxn?.record_id && <Button title="View transaction" secondary onPress={()=>{setModal("");router.push(`/transactions/${successTxn.record_id}`)}}/>}
                  <Button title="Done" onPress={() => setModal("")} />
                </View>
              ) : null}
              {modal === "productDetail" && selectedProduct ? (
                <View style={s.notice}>
                  <Text style={s.noticeTitle}>{selectedProduct.name}</Text>
                  <Text style={s.previewLine}>
                    Stock: {selectedProduct.stock} {selectedProduct.unit}
                  </Text>
                  <Text style={s.previewLine}>
                    Selling price: {formatINR(selectedProduct.price)} /{" "}
                    {selectedProduct.unit}
                  </Text>
                  <Text style={s.previewLine}>
                    Purchase cost: {formatINR(selectedProduct.cost)} /{" "}
                    {selectedProduct.unit}
                  </Text>
                  <Text style={s.previewLine}>
                    Status:{" "}
                    {selectedProduct.stock <= selectedProduct.low_stock_at
                      ? "Low stock"
                      : "In stock"}
                  </Text>
                  <View style={s.actionRow}>
                    <Button
                      title="Edit product"
                      secondary
                      compact
                      onPress={editSelectedProduct}
                    />
                    <Button
                      title="Record sale"
                      compact
                      onPress={() => openTxn("sale")}
                    />
                  </View>
                  <Button
                    title="Add purchase"
                    secondary
                    onPress={() => openTxn("purchase")}
                  />
                  <Button title="Stock adjustment" secondary onPress={openAdjustment}/>
                  <Text style={s.previewLine}>Estimated margin per {selectedProduct.unit}: {formatINR(selectedProduct.margin_paise/100)}</Text>
                  <Text style={s.noticeTitle}>Stock movement history</Text>
                  {productDetail.isPending && <ActivityIndicator color={purple}/>}
                  {productDetail.isError && <Button title="Retry movements" secondary onPress={()=>void productDetail.refetch()}/>}
                  {productDetail.data?.movements.map((row:any)=><Text key={row.id} style={s.previewLine}
                    onPress={row.transaction_id?()=>{setModal("");router.push(`/transactions/${row.transaction_id}`)}:undefined}>
                    {row.created_at.slice(0,10)} · {row.movement_type} · {row.stock_before} → {row.stock_after}
                  </Text>)}
                </View>
              ) : null}
              {modal==="adjust" && (preview?<>
                <PreviewDetails preview={preview}/>
                <Button title="Edit adjustment" secondary onPress={()=>setPreview(null)}/>
                <Button title="Confirm stock adjustment" disabled={busy} onPress={confirm}/>
              </>:<>
                <Text style={s.noticeTitle}>Adjust {selectedProduct?.name}</Text>
                <Field label="Signed quantity (e.g. -2 for damaged stock)" value={adjustment} onChange={setAdjustment}/>
                <Field label="Reason" value={adjustReason} onChange={setAdjustReason}/>
                <Button title="Review stock adjustment" disabled={busy||!adjustment.trim()||!adjustReason.trim()} onPress={stockPreview}/>
              </>)}
              {modal === "review" && preview && <>
                <PreviewDetails preview={preview}/>
                <View style={s.actionRow}>
                  <Button title="Edit command" secondary compact onPress={() => {setPreview(null);setDraft(null);setModal("")}}/>
                  <Button title={busy ? "Saving…" : "Confirm transaction"} disabled={busy} compact onPress={confirm}/>
                </View>
              </>}
              {modal === "sale" || modal === "purchase" ? (
                preview ? (
                  <>
                    <PreviewDetails preview={preview}/>
                    <View style={s.actionRow}>
                      <Button
                        title="Edit"
                        secondary
                        compact
                        onPress={() => setPreview(null)}
                      />
                      <Button
                        title={busy ? "Saving…" : "Confirm transaction"}
                        compact
                        disabled={busy}
                        onPress={confirm}
                      />
                    </View>
                  </>
                ) : (
                  <>
                    <Text style={s.fieldLabel}>Products</Text>
                    <View style={s.selectList}>
                      {(products.data || []).filter((p:any)=>p.is_active).map((p: any) => (
                        <Pressable
                          key={p.id}
                          onPress={() => setSelected(p)}
                          style={[
                            s.selectItem,
                            selected?.id === p.id && s.selected,
                          ]}
                        >
                          <Text style={s.rowTitle}>{p.name}</Text>
                          <Text style={s.rowSub}>
                            {p.stock} {p.unit} ·{" "}
                            {formatINR(modal === "sale" ? p.price : p.cost)}
                          </Text>
                        </Pressable>
                      ))}
                    </View>
                    <Field
                      label="Quantity for selected product"
                      value={quantity}
                      onChange={setQuantity}
                      keyboardType="decimal-pad"
                    />
                    <Field label="Override unit price (₹, optional)" value={priceOverride} onChange={setPriceOverride} keyboardType="decimal-pad"/>
                    <Button
                      title={
                        selected
                          ? `Add ${selected.name} to transaction`
                          : "Select a product above"
                      }
                      secondary
                      onPress={addCartItem}
                      disabled={!selected}
                    />
                    {cart.length > 0 ? (
                      <View style={[s.notice, { marginTop: 12 }]}>
                        <Text style={s.noticeTitle}>
                          Items added ({cart.length})
                        </Text>
                        {cart.map((i: any, index: number) => (
                          <Pressable
                            key={`${i.product_id}-${index}`}
                            accessibilityRole="button"
                            onPress={() => setCart(rows=>rows.filter((_,n)=>n!==index))}
                          >
                            <Text style={s.previewLine}>{i.quantity} × {i.product_name} · Remove</Text>
                          </Pressable>
                        ))}
                      </View>
                    ) : null}
                    <Field
                      label={
                        modal === "sale"
                          ? "Customer (optional)"
                          : "Supplier (optional)"
                      }
                      value={person}
                      onChange={setPerson}
                      placeholder={
                        modal === "sale" ? "e.g. Ramesh" : "e.g. Kumar Traders"
                      }
                    />
                    <Text style={s.fieldLabel}>Payment</Text>
                    <View style={s.pills}>
                      {(modal === "sale"
                        ? ["cash", "upi", "credit", "mixed"]
                        : ["cash", "upi", "unpaid", "mixed"]
                      ).map((p) => (
                        <Pressable
                          onPress={() => setPayment(p)}
                          key={p}
                          style={[s.pill, payment === p && s.pillActive]}
                        >
                          <Text
                            style={[
                              s.pillText,
                              payment === p && { color: purple },
                            ]}
                          >
                            {p.toUpperCase()}
                          </Text>
                        </Pressable>
                      ))}
                    </View>
                    {modal==="sale" && <Field label="Discount (₹, optional)" value={discount} onChange={setDiscount} keyboardType="decimal-pad"/>}
                    {["cash","upi"].includes(payment) && <Field label="Amount paid (₹, blank for full payment)" value={amountPaid} onChange={setAmountPaid} keyboardType="decimal-pad"/>}
                    {payment==="mixed" && <>
                      <Field label="Cash paid (₹)" value={cashPart} onChange={setCashPart} keyboardType="decimal-pad"/>
                      <Field label="UPI paid (₹)" value={upiPart} onChange={setUpiPart} keyboardType="decimal-pad"/>
                    </>}
                    <Button
                      title={busy ? "Checking…" : "Review transaction"}
                      onPress={createPreview}
                      disabled={busy || cart.length === 0}
                    />
                  </>
                )
              ) : null}
              {modal === "product" ? (
                <>
                  <Field
                    label="Product name"
                    value={productName}
                    onChange={setProductName}
                    placeholder="e.g. Toor dal"
                  />
                  <Field
                    label="Unit"
                    value={unit}
                    onChange={setUnit}
                    placeholder="kg, packet, litre"
                  />
                  <Field
                    label="Selling price (₹)"
                    value={price}
                    onChange={setPrice}
                    keyboardType="decimal-pad"
                  />
                  <Field label="Purchase cost (₹)" value={cost} onChange={setCost} keyboardType="decimal-pad"/>
                  <Field label="Category" value={category} onChange={setCategory}/>
                  <Field label="SKU (optional)" value={sku} onChange={setSku}/>
                  <Field label="Voice aliases (comma separated)" value={aliases} onChange={setAliases}/>
                  <Field label="Reorder level" value={reorder} onChange={setReorder} keyboardType="decimal-pad"/>
                  {!editingProductId && <Field
                    label="Opening stock"
                    value={stock}
                    onChange={setStock}
                    keyboardType="decimal-pad"
                  />}
                  <Choices values={["Active","Inactive"]} value={active?"Active":"Inactive"} onChange={value=>setActive(value==="Active")}/>
                  {openingReview&&<Text style={s.rowSub}>Review opening stock: {stock} {unit} · {formatINR(Number(cost))} cost per {unit}.</Text>}
                  <Button
                    title={
                      editingProductId ? "Save product changes" : openingReview ? "Confirm opening stock and save" : "Save product"
                    }
                    onPress={saveProduct}
                    disabled={busy}
                  />
                </>
              ) : null}
              {modal === "payment" ? (
                paymentPreview ? (
                  <>
                    <View style={s.notice}>
                      <Text style={s.noticeTitle}>
                        {paymentKind === "customer_collection"
                          ? "Customer collection"
                          : "Supplier payment"}{" "}
                        · {paymentPreview.person_name}
                      </Text>
                      <Text style={s.previewLine}>
                        Amount: {formatINR(paymentPreview.amount)} via{" "}
                        {paymentPreview.payment.toUpperCase()}
                      </Text>
                      <Text style={s.previewLine}>
                        Account balance:{" "}
                        {formatINR(paymentPreview.balance_before)} →{" "}
                        {formatINR(paymentPreview.balance_after)}
                      </Text>
                      <Text style={s.rowSub}>
                        The account updates only after you confirm.
                      </Text>
                    </View>
                    <View style={s.actionRow}>
                      <Button
                        title="Edit"
                        secondary
                        compact
                        onPress={() => setPaymentPreview(null)}
                      />
                      <Button
                        title={busy ? "Saving…" : "Confirm payment"}
                        compact
                        disabled={busy}
                        onPress={confirmPayment}
                      />
                    </View>
                  </>
                ) : (
                  <>
                    <Field
                      label={
                        paymentKind === "customer_collection"
                          ? "Customer"
                          : "Supplier"
                      }
                      value={person}
                      onChange={setPerson}
                    />
                    <Field
                      label="Amount (₹)"
                      value={paymentAmount}
                      onChange={setPaymentAmount}
                      keyboardType="decimal-pad"
                    />
                    <Text style={s.fieldLabel}>Payment method</Text>
                    <View style={s.pills}>
                      {["cash", "upi"].map((p) => (
                        <Pressable
                          onPress={() => setPayment(p)}
                          key={p}
                          style={[s.pill, payment === p && s.pillActive]}
                        >
                          <Text
                            style={[
                              s.pillText,
                              payment === p && { color: purple },
                            ]}
                          >
                            {p.toUpperCase()}
                          </Text>
                        </Pressable>
                      ))}
                    </View>
                    <Button
                      title={busy ? "Checking…" : "Review payment"}
                      disabled={busy}
                      onPress={preparePayment}
                    />
                  </>
                )
              ) : null}
              {modal === "expense" ? (preview ? (
                <>
                  <PreviewDetails preview={preview}/>
                  <Button title="Edit expense" secondary onPress={() => setPreview(null)}/>
                  <Button title={busy ? "Saving…" : "Confirm expense"} disabled={busy} onPress={confirm}/>
                </>
              ) : (
                <>
                  <Field
                    label="Expense name"
                    value={expenseTitle}
                    onChange={setExpenseTitle}
                    placeholder="e.g. Electricity"
                  />
                  <Field
                    label="Amount (₹)"
                    value={expenseAmount}
                    onChange={setExpenseAmount}
                    keyboardType="decimal-pad"
                  />
                  <Choices values={["Rent","Electricity","Transport","Wages","Packaging","Maintenance","Miscellaneous"]} value={expenseCategory} onChange={setExpenseCategory}/>
                  <Choices values={["cash","upi"]} value={expenseMethod} onChange={setExpenseMethod}/>
                  <Button title="Review expense" disabled={busy} onPress={saveExpense} />
                </>
              )) : null}
            </ScrollView>
          </View>
        </View>
      </Modal>
      <Modal
        transparent
        visible={modal === "voice"}
        animationType="slide"
        onRequestClose={cancelRecording}
      >
        <View style={s.scrim}>
          <View style={s.sheet}>
            <View style={s.sheetHead}>
              <Text style={s.h1}>Voice command</Text>
              <Pressable accessibilityLabel="Cancel recording" onPress={cancelRecording}>
                <X color="#4B5563" />
              </Pressable>
            </View>
            <Text style={s.rowSub}>
              Record up to 60 seconds. Audio is sent to the configured
              transcription service and then deleted by the server.
            </Text>
            {!!error && <Text accessibilityRole="alert" style={s.errorText}>{error}</Text>}
            {error.includes("permission") && Platform.OS !== "web" && (
              <Button title="Open phone settings" secondary onPress={() => { void Linking.openSettings(); }} />
            )}
            <Text style={s.rowSub}>Speak naturally. You can mix languages in the same command.</Text>
            <View style={s.micLarge}>
              <Mic color="white" size={30} />
            </View>
            <Text style={[s.rowSub, { textAlign: "center" }]}>
              {recorderState.isRecording
                ? `Listening · ${Math.round(recorderState.durationMillis / 1000)}s`
                : busy
                  ? "Getting the microphone ready…"
                  : "VoiceLedger requests microphone access only when recording starts."}
            </Text>
            <RecordingWave recording={recorderState.isRecording}/>
            <Button
              title={
                transcribing ? "Transcribing…" : busy ? "Getting ready…" : recorderState.isRecording
                  ? "Stop and transcribe"
                  : "Start recording"
              }
              disabled={busy}
              onPress={
                recorderState.isRecording ? stopAndTranscribe : startRecording
              }
            />
            <Field
              label="Or type a command"
              value={command}
              onChange={setCommand}
              placeholder="Sold 2 kg sugar to Ramesh on credit"
            />
            <Button
              title="Continue with text"
              secondary
              onPress={() => {
                void cancelRecording();
                setTab("Voice");
              }}
            />
          </View>
        </View>
      </Modal>
    </View>
  );
}
function Choices({values,value,onChange}:{values:string[];value:string;onChange:(value:string)=>void}) {
  return <View style={s.pills}>{values.map(option=><Pressable key={option}
    accessibilityRole="button" accessibilityState={{selected:option===value}}
    onPress={()=>onChange(option)} style={[s.pill,option===value&&s.pillActive]}>
    <Text style={s.pillText}>{option}</Text>
  </Pressable>)}</View>;
}

function PreviewDetails({preview}: {preview:any}) {
  return <View style={s.notice}>
    <Text style={s.noticeTitle}>{preview.label}{preview.person_name ? ` · ${preview.person_name}` : ""}</Text>
    {preview.expense && <Text style={s.previewLine}>{preview.expense.category} · {preview.expense.description}</Text>}
    {preview.adjustment && <Text style={s.previewLine}>Reason: {preview.adjustment.reason}</Text>}
    {preview.items.map((item:any,index:number)=><Text key={index} style={s.previewLine}>
      {item.quantity} {item.unit} {item.product} × {formatINR(item.unit_price)} = {formatINR(item.line_total)}
    </Text>)}
    {!!preview.discount_paise && <Text style={s.previewLine}>Discount: {formatINR(preview.discount_paise/100)}</Text>}
    <View style={s.totalLine}><Text style={s.rowTitle}>Total</Text><Text style={s.total}>{formatINR(preview.total)}</Text></View>
    {preview.payments.map((p:any,index:number)=><Text key={index} style={s.previewLine}>{p.method.toUpperCase()}: {formatINR(p.amount_paise/100)}</Text>)}
    <Text style={s.previewLine}>Outstanding: {formatINR(preview.outstanding)}</Text>
    {preview.stock_changes.map((x:any,index:number)=><Text key={index} style={s.previewLine}>{x.product_name}: {x.before} → {x.after} {x.unit}</Text>)}
    {preview.account_changes.map((x:any,index:number)=><Text key={index} style={s.previewLine}>{x.name}: {formatINR(x.before_paise/100)} → {formatINR(x.after_paise/100)}</Text>)}
    {preview.warnings.map((message:string,index:number)=><Text key={index} style={s.rowSub}>{message}</Text>)}
    <Text style={s.rowSub}>Nothing is posted to the ledger until you confirm.</Text>
  </View>;
}

function releaseAudio(uri:string) {
  try {
    if(Platform.OS==="web") URL.revokeObjectURL(uri);
    else new File(uri).delete();
  } catch { /* The recorder cache may already have been cleared. */ }
}
function Empty({ title, text }: { title: string; text: string }) {
  return (
    <View style={s.empty}>
      <Text style={s.rowTitle}>{title}</Text>
      <Text style={s.rowSub}>{text}</Text>
    </View>
  );
}
const s = StyleSheet.create({
  app: { flex: 1, backgroundColor: "#F8F9FC" },
  topbar: {
    height: 62,
    backgroundColor: "white",
    borderBottomWidth: 1,
    borderColor: "#ECEEF3",
    paddingHorizontal: 10,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  brand: { flexDirection: "row", alignItems: "center", gap: 7, flexShrink: 1, minWidth: 0 },
  logo: {
    width: 28,
    height: 28,
    borderRadius: 10,
    backgroundColor: purple,
    alignItems: "center",
    justifyContent: "center",
  },
  brandName: { fontSize: 16, fontWeight: "800", color: "#171226", flexShrink: 1 },
  topActions: { flexDirection: "row", alignItems: "center", gap: 4, flexShrink: 0 },
  online: { flexDirection: "row", alignItems: "center", gap: 4, marginRight: 2 },
  dot: { width: 7, height: 7, backgroundColor: "#16A34A", borderRadius: 5 },
  onlineText: { fontSize: 12, color: "#596174" },
  bell: { minWidth: 44, minHeight: 44, alignItems: "center", justifyContent: "center", position: "relative" },
  badge: {
    position: "absolute",
    right: 9,
    top: 9,
    width: 6,
    height: 6,
    borderRadius: 4,
    backgroundColor: "#DC2626",
  },
  body: {
    paddingHorizontal: 18,
    paddingTop: 18,
    paddingBottom: 28,
    maxWidth: 720,
    width: "100%",
    alignSelf: "center",
  },
  greeting: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "flex-end",
    gap: 6,
    marginBottom: 18,
  },
  goodMorning: { color: "#71788A", fontSize: 13 },
  shopName: { fontSize: 20, fontWeight: "800", color: "#171226", marginTop: 3 },
  date: { fontSize: 12, color: "#7C8393" },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  metric: {
    flexBasis: "48%",
    flexGrow: 1,
    minHeight: 91,
    borderRadius: 17,
    padding: 14,
    justifyContent: "space-between",
  },
  metricTop: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  metricLabel: { fontSize: 12, color: "#626B7A" },
  metricValue: { fontSize: 22, fontWeight: "800", marginTop: 8 },
  voiceCard: {
    marginTop: 16,
    backgroundColor: "#F0EAFE",
    borderRadius: 18,
    padding: 14,
    flexDirection: "row",
    alignItems: "center",
    gap: 13,
  },
  micCircle: {
    height: 46,
    width: 46,
    borderRadius: 23,
    backgroundColor: purple,
    alignItems: "center",
    justifyContent: "center",
  },
  voiceTitle: { fontWeight: "800", fontSize: 14, color: "#20133E" },
  voiceSub: { fontSize: 12, color: "#625778", marginTop: 3 },
  sectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 23,
    marginBottom: 10,
  },
  sectionTitle: {
    fontSize: 15,
    fontWeight: "800",
    color: "#202334",
    marginBottom: 9,
  },
  linkBtn: { minHeight: 44, minWidth: 44, justifyContent: "center", alignItems: "flex-end" },
  link: { color: purple, fontWeight: "700", fontSize: 13 },
  quickGrid: { flexDirection: "row", flexWrap: "wrap", gap: 9 },
  quick: {
    backgroundColor: "white",
    borderRadius: 15,
    width: "31%",
    minHeight: 86,
    alignItems: "center",
    justifyContent: "center",
    gap: 7,
    borderWidth: 1,
    borderColor: "#F0F1F5",
  },
  quickIcon: {
    height: 35,
    width: 35,
    borderRadius: 12,
    backgroundColor: "#F3EEFF",
    alignItems: "center",
    justifyContent: "center",
  },
  quickLabel: { fontSize: 12, color: "#3E4350", fontWeight: "600" },
  card: {
    backgroundColor: "white",
    borderRadius: 17,
    paddingHorizontal: 13,
    borderWidth: 1,
    borderColor: "#EEF0F4",
  },
  row: {
    minHeight: 64,
    flexDirection: "row",
    alignItems: "center",
    gap: 11,
    borderBottomWidth: 1,
    borderColor: "#F1F2F6",
  },
  rowIcon: {
    height: 37,
    width: 37,
    borderRadius: 13,
    alignItems: "center",
    justifyContent: "center",
  },
  rowTitle: { fontSize: 13, fontWeight: "700", color: "#252938" },
  rowSub: { fontSize: 12, color: "#7B8290", marginTop: 3 },
  amount: { fontSize: 13, fontWeight: "800", color: "#202334" },
  stock: { fontWeight: "800", fontSize: 13 },
  footer: {
    textAlign: "center",
    fontSize: 12,
    color: "#A0A5B0",
    marginTop: 23,
    marginBottom: 10,
  },
  bottom: {
    height: 70,
    backgroundColor: "white",
    borderTopWidth: 1,
    borderColor: "#ECEEF3",
    flexDirection: "row",
    justifyContent: "space-around",
    alignItems: "center",
  },
  tab: { flex: 1, alignItems: "center", justifyContent: "center", gap: 2, minWidth: 44, minHeight: 48 },
  tabText: { fontSize: 12, color: "#858C9A" },
  heading: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 18,
  },
  h1: { fontSize: 20, fontWeight: "800", color: "#171226" },
  sub: { fontSize: 12, color: "#72798A", marginTop: 4 },
  roundAdd: {
    height: 44,
    width: 44,
    borderRadius: 22,
    backgroundColor: purple,
    alignItems: "center",
    justifyContent: "center",
  },
  search: {
    height: 44,
    borderRadius: 13,
    backgroundColor: "white",
    borderWidth: 1,
    borderColor: "#E5E7EB",
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 12,
    gap: 8,
    marginBottom: 12,
  },
  searchInput: { flex: 1, outlineStyle: "none" as any, fontSize: 13 },
  actionRow: { flexDirection: "row", gap: 10, marginTop: 15 },
  miniButton: {
    minHeight: 44,
    minWidth: 44,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#F1EAFE",
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 10,
  },
  miniButtonText: { fontSize: 12, color: purple, fontWeight: "800" },
  button: {
    minHeight: 47,
    backgroundColor: purple,
    borderRadius: 13,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 16,
    width: "100%",
    alignSelf: "stretch",
    marginTop: 10,
  },
  actionButton: {
    minHeight: 47,
    backgroundColor: purple,
    borderRadius: 13,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 16,
    flex: 1,
    marginTop: 10,
  },
  secondary: {
    backgroundColor: "white",
    borderWidth: 1,
    borderColor: "#E1E3E9",
  },
  buttonText: { color: "white", fontSize: 13, fontWeight: "800" },
  notice: { backgroundColor: "#F2EDFF", padding: 15, borderRadius: 16, gap: 8 },
  noticeTitle: { fontSize: 14, fontWeight: "800", color: "#27174D" },
  fieldLabel: {
    fontSize: 12,
    fontWeight: "700",
    color: "#555D6C",
    marginBottom: 6,
  },
  input: {
    height: 46,
    backgroundColor: "white",
    borderWidth: 1,
    borderColor: "#E0E3EA",
    borderRadius: 12,
    paddingHorizontal: 12,
    color: "#202334",
    fontSize: 14,
  },
  selectList: { flexDirection:"row",flexWrap:"wrap",gap:8,marginBottom: 10 },
  selectItem: {
    padding: 11,
    borderWidth: 1,
    borderColor: "#E9EAF0",
    borderRadius: 12,
    minHeight:48,
    flexBasis:"30%",
    flexGrow:1,
  },
  selected: { borderColor: purple, backgroundColor: "#F6F2FF" },
  pills: { flexDirection: "row", flexWrap:"wrap", gap: 8, marginBottom: 12 },
  pill: {
    minHeight: 44,
    justifyContent: "center",
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderRadius: 22,
    borderWidth: 1,
    borderColor: "#E3E5EB",
  },
  pillActive: { backgroundColor: "#F1EAFE", borderColor: purple },
  pillText: { fontSize: 12, fontWeight: "700", color: "#626B7A" },
  scrim: {
    flex: 1,
    backgroundColor: "rgba(17,24,39,.4)",
    justifyContent: "flex-end",
  },
  sheet: {
    backgroundColor: "#F8F9FC",
    maxHeight: "90%",
    padding: 18,
    borderTopLeftRadius: 23,
    borderTopRightRadius: 23,
  },
  sheetHead: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 16,
  },
  error: {
    padding: 11,
    borderRadius: 11,
    backgroundColor: "#FEF3F2",
    flexDirection: "row",
    gap: 8,
    alignItems: "center",
    marginBottom: 10,
  },
  errorText: { fontSize: 12, color: "#B42318", flex: 1 },
  previewLine: { fontSize: 12, color: "#3E4350", marginTop: 8 },
  totalLine: {
    borderTopWidth: 1,
    borderColor: "#DDD6F0",
    marginTop: 13,
    paddingTop: 12,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  total: { fontSize: 21, fontWeight: "900", color: purple },
  empty: { paddingVertical: 20, alignItems: "center", gap: 5 },
  suggestion: {
    backgroundColor: "white",
    borderWidth: 1,
    borderColor: "#ECEEF3",
    borderRadius: 12,
    padding: 13,
    marginTop: 8,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  micLarge: {
    alignSelf: "center",
    width: 86,
    height: 86,
    borderRadius: 43,
    backgroundColor: purple,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 12,
    marginBottom: 12,
  },
  voicePrompt: {
    fontWeight: "800",
    fontSize: 17,
    color: "#222",
    textAlign: "center",
  },
  successPanel: { alignItems: "center", paddingVertical: 24, gap: 10 },
  successIcon: {
    width: 70,
    height: 70,
    borderRadius: 35,
    backgroundColor: "#16A34A",
    alignItems: "center",
    justifyContent: "center",
  },
  successTitle: {
    fontSize: 21,
    fontWeight: "900",
    color: "#161423",
    marginTop: 8,
  },
  successAmount: {
    fontSize: 30,
    fontWeight: "900",
    color: purple,
    marginVertical: 8,
  },
  alertRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    paddingVertical: 10,
    borderTopWidth: 1,
    borderColor: "#FDE7CE",
  },
  settingTitle: {
    flexDirection: "row",
    alignItems: "center",
    gap: 9,
    marginBottom: 15,
  },
  languageChoices: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  splash: {
    flex: 1,
    backgroundColor: "#4C1D95",
    alignItems: "center",
    justifyContent: "center",
  },
  logoLarge: {
    width: 88,
    height: 88,
    borderRadius: 28,
    backgroundColor: "#7C3AED",
    alignItems: "center",
    justifyContent: "center",
  },
  splashTitle: {
    fontSize: 32,
    fontWeight: "900",
    color: "white",
    marginTop: 18,
  },
  splashTag: { fontSize: 15, color: "#E9D5FF", marginTop: 6 },
  wave: { marginTop: 44 },
  waveText: { fontSize: 24, color: "#C4B5FD", letterSpacing: 3 },
  wizard: {
    flex: 1,
    backgroundColor: "white",
    paddingHorizontal: 24,
    maxWidth: 620,
    width: "100%",
    alignSelf: "center",
  },
  skip: { alignSelf: "flex-end", minWidth: 48, minHeight: 44, justifyContent: "center", alignItems: "center", paddingHorizontal: 12 },
  onboardArt: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    minHeight: 190,
  },
  onboardTitle: {
    fontSize: 25,
    fontWeight: "900",
    color: "#181326",
    textAlign: "center",
    lineHeight: 32,
  },
  onboardText: {
    fontSize: 14,
    color: "#6B7280",
    textAlign: "center",
    lineHeight: 21,
    marginTop: 12,
  },
  pager: {
    flexDirection: "row",
    justifyContent: "center",
    gap: 8,
    marginVertical: 24,
  },
  pageDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: "#D9D2E8" },
  pageDotActive: { width: 22, backgroundColor: purple },
  kicker: {
    fontSize: 11,
    fontWeight: "800",
    color: purple,
    letterSpacing: 1,
    marginBottom: 12,
  },
  languageRow: {
    minHeight: 58,
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    borderWidth: 1,
    borderColor: "#ECEEF3",
    borderRadius: 14,
    paddingHorizontal: 12,
    marginTop: 10,
  },
  languageSelected: { backgroundColor: "#F5F0FF", borderColor: purple },
  languageBadge: {
    width: 34,
    height: 34,
    borderRadius: 12,
    backgroundColor: "#F1EAFE",
    alignItems: "center",
    justifyContent: "center",
  },
  permissionIcon: {
    width: 74,
    height: 74,
    borderRadius: 26,
    backgroundColor: "#F1EAFE",
    alignItems: "center",
    justifyContent: "center",
    marginVertical: 30,
  },
  assistantHero: {
    backgroundColor: "#141032",
    borderRadius: 28,
    paddingHorizontal: 18,
    paddingTop: 18,
    paddingBottom: 20,
    borderWidth: 1,
    borderColor: "#312E81",
    overflow: "hidden",
  },
  assistantTopRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 8,
  },
  assistantLabelRow: { flexDirection: "row", alignItems: "center", gap: 7 },
  assistantDot: { width: 8, height: 8, borderRadius: 4 },
  assistantLabel: {
    color: "#C7D2FE",
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1.2,
  },
  assistantModePill: {
    borderRadius: 999,
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderWidth: 1,
  },
  assistantModePillOn: { backgroundColor: "#4ADE80", borderColor: "#86EFAC" },
  assistantModePillOff: { backgroundColor: "rgba(255,255,255,0.08)", borderColor: "#4338CA" },
  assistantModePillText: { fontSize: 11, fontWeight: "800" },
  orbStage: { alignItems: "center", justifyContent: "center", marginTop: 10 },
  assistantStatus: {
    color: "#FFFFFF",
    fontSize: 20,
    fontWeight: "800",
    textAlign: "center",
    marginTop: 10,
  },
  assistantHint: {
    color: "#A5B4FC",
    fontSize: 13,
    lineHeight: 19,
    textAlign: "center",
    marginTop: 6,
    paddingHorizontal: 8,
  },
  wakePills: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 6,
    marginTop: 12,
  },
  wakePill: {
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: 999,
    backgroundColor: "rgba(255,255,255,0.08)",
    borderWidth: 1,
    borderColor: "rgba(165,180,252,0.25)",
  },
  wakePillText: { color: "#C7D2FE", fontSize: 10.5, fontWeight: "700" },
  screenOffNote: {
    textAlign: "center",
    fontSize: 11,
    fontWeight: "700",
    marginTop: 8,
  },
  voiceNote: {
    textAlign: "center",
    fontSize: 11,
    fontWeight: "600",
    color: "#FCA5A5",
    marginTop: 8,
    paddingHorizontal: 18,
    lineHeight: 16,
  },
  assistantActions: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 8,
    marginTop: 16,
  },
  assistantAction: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderRadius: 999,
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderWidth: 1,
  },
  assistantActionPrimary: { backgroundColor: "#6D28D9", borderColor: "#8B5CF6" },
  assistantActionSecondary: {
    backgroundColor: "rgba(255,255,255,0.08)",
    borderColor: "rgba(199,210,254,0.3)",
  },
  assistantActionPrimaryText: { color: "#FFFFFF", fontSize: 12.5, fontWeight: "800" },
  assistantActionSecondaryText: { color: "#E0E7FF", fontSize: 12.5, fontWeight: "700" },
  conversation: { marginTop: 16, gap: 7 },
  bubble: {
    maxWidth: "92%",
    borderRadius: 16,
    paddingHorizontal: 12,
    paddingVertical: 9,
  },
  bubbleUser: {
    alignSelf: "flex-end",
    backgroundColor: "rgba(34,211,238,0.16)",
    borderWidth: 1,
    borderColor: "rgba(34,211,238,0.3)",
  },
  bubbleAssistant: {
    alignSelf: "flex-start",
    backgroundColor: "rgba(255,255,255,0.08)",
    borderWidth: 1,
    borderColor: "rgba(199,210,254,0.18)",
  },
  bubbleText: { fontSize: 13, lineHeight: 19 },
  bubbleUserText: { color: "#CFFAFE" },
  bubbleAssistantText: { color: "#E0E7FF" },
  floatingMic: {
    position: "absolute",
    right: 18,
    width: 58,
    height: 58,
    borderRadius: 29,
    backgroundColor: purple,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 3,
    borderColor: "rgba(255,255,255,0.85)",
    elevation: 9,
    shadowColor: "#4C1D95",
    shadowOpacity: 0.35,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 6 },
  },
});
