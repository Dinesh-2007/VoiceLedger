import { create } from 'zustand';

type Language='English'|'Hindi'|'Tamil'|'Telugu'|'Mixed';
type AppState = { tab:'Home'|'Inventory'|'Khata'|'Expenses'|'Reports'|'Voice'|'Alerts'|'Settings'; language:Language; setTab:(tab:AppState['tab'])=>void; setLanguage:(language:Language)=>void };
export const useAppStore=create<AppState>((set)=>({tab:'Home',language:'English',setTab:(tab)=>set({tab}),setLanguage:(language)=>set({language})}));
