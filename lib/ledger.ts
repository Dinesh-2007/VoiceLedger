import { api, post } from './api';

export const languageCodes = { English: 'en', Tamil: 'ta', Hindi: 'hi', Telugu: 'te', Mixed: 'mixed' } as const;

// Keep display-only rupee amounts separate from the API's integer paise.
export const listProducts = async () => {
  const [active,inactive]=await Promise.all([api('/products'),api('/products?status=inactive')]);
  return [...active.items,...inactive.items].map((p: any) => ({
    ...p, price: p.selling_price_paise / 100, cost: p.cost_price_paise / 100,
    stock: p.current_stock, low_stock_at: p.reorder_level,
  }));
};
export const listParties = async (kind: 'customers' | 'suppliers') =>
  (await api(`/${kind}`)).items.map((p: any) => ({ ...p, balance: p.balance_paise / 100 }));
export const displayTransaction = (t: any) => ({
  ...t, kind: t.transaction_type.toLowerCase(), record_id: t.id, id: t.public_id, total: t.total_paise / 100,
  person_name: t.customer_name || t.supplier_name,
  payment: t.payments?.map((p: any) => p.method.toUpperCase()).join(' + ') || (t.outstanding_amount_paise ? 'Unpaid' : '—'),
});
export const dashboardData = async () => {
  const d = await api('/dashboard');
  return {
    ...d, shop_name: d.shop.name, today_sales: d.today_sales_paise / 100,
    estimated_profit: d.estimated_operating_profit_paise / 100, customer_dues: d.customer_dues_paise / 100,
    supplier_dues: d.supplier_dues_paise / 100, today_expenses: d.today_expenses_paise / 100,
    recent_transactions: d.recent_transactions.map(displayTransaction),
  };
};
export const expenseData = async () => (await api('/expenses')).expenses.map((x: any) => ({
  ...x, title: x.description || x.category, amount: x.amount_paise / 100, created_at: x.expense_date,
}));
export function displayPreview(p: any) {
  const account = p.account_changes?.[0];
  return {
    ...p, kind: p.transaction_type.toLowerCase(), total: p.total_paise / 100, amount: p.total_paise / 100,
    payment: p.payment_method, outstanding: p.outstanding_amount_paise / 100,
    person_name: account?.name, balance_before: (account?.before_paise ?? 0) / 100,
    balance_after: (account?.after_paise ?? 0) / 100,
    items: p.items.map((i: any) => ({
      ...i, product: i.product_name, unit_price: i.unit_price_paise / 100, line_total: i.line_total_paise / 100,
    })),
  };
}

export const previewTransaction = async (payload: unknown) => displayPreview(await post('/transactions/preview', payload));
export const commitTransaction = (preview: { draft_id: string; preview_hash: string }) =>
  post('/transactions/confirm', { draft_id: preview.draft_id, expected_preview_hash: preview.preview_hash,
    idempotency_key: preview.draft_id, confirmed: true });
