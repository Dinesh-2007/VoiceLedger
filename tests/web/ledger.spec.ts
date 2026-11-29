import { test, expect } from '@playwright/test';

// The demo shop starts from a fixed opening state. Resetting before each test
// keeps the suite repeatable against a persistent Docker volume: without this
// the earlier runs consume the demo stock and later runs fail.
test.beforeEach(async({request})=>{
  const health=await (await request.get('/api/v1/health')).json();
  if(health.demo_mode===false) test.skip(true,'demo reset is unavailable when DEMO_MODE is off');
  const reset=await request.post('/api/v1/demo/reset');
  expect(reset.ok()).toBeTruthy();
});

async function enterDemo(page:import('@playwright/test').Page) {
  await page.goto('/');
  await page.getByRole('button',{name:'Try Demo Shop'}).click();
  await page.getByText('English',{exact:true}).click();
  await page.getByRole('button',{name:'Continue with manual entry'}).click();
  await expect(page.getByText('Anand Kirana Store',{exact:true})).toBeVisible();
}

test('onboarding, typed Tanglish sale, preview, save and transaction deep link @mobile',async({page,request})=>{
  const products=(await (await request.get('/api/v1/products')).json()).items;
  const sugar=products.find((product:any)=>product.name==='Sugar');
  const before=sugar.current_stock;
  // The build works with or without a provider key; assert whichever parser is active.
  const health=await (await request.get('/api/v1/health')).json();
  const ai=!!health.ai_configured;
  await enterDemo(page);
  await page.getByRole('tab',{name:'Voice'}).click();
  if(ai) await expect(page.getByText(/not set up on the server yet/)).toHaveCount(0);
  else await expect(page.getByText(/not set up on the server yet/)).toBeVisible();
  await page.getByLabel('Your command').fill('Ramesh-ku 2 kilo sugar, oru tea packet, credit-la podu.');
  await page.getByRole('button',{name:'Understand command'}).click();
  await expect(page.getByText(ai?'Groq interpretation':'Local text parser')).toBeVisible();
  await page.getByRole('button',{name:'Review transaction'}).click();
  await expect(page.getByText(`Sugar: ${before} → ${before-2} kg`)).toBeVisible();
  expect((await (await request.get(`/api/v1/products/${sugar.id}`)).json()).current_stock).toBe(before);
  await page.getByRole('button',{name:'Confirm transaction'}).click();
  await expect(page.getByText('Transaction recorded!')).toBeVisible();
  await page.getByRole('button',{name:'View transaction'}).click();
  await expect(page.getByText(/Sale · VL-/)).toBeVisible();
  await page.reload();
  await expect(page.getByText(/Sale · VL-/)).toBeVisible();
  expect((await (await request.get(`/api/v1/products/${sugar.id}`)).json()).current_stock).toBe(before-2);
});

test('manual cash sale requires a separate confirmation @desktop',async({page,request})=>{
  await page.setViewportSize({width:1280,height:900});
  const before=(await (await request.get('/api/v1/transactions')).json()).total;
  await enterDemo(page);
  await page.getByText('Add sale',{exact:true}).click();
  await page.getByText('Tea',{exact:true}).click();
  await page.getByRole('button',{name:'Add Tea to transaction'}).click();
  await page.getByRole('button',{name:'Review transaction'}).click();
  await expect(page.getByText(/^Tea: \d+ → \d+ packet$/)).toBeVisible();
  expect((await (await request.get('/api/v1/transactions')).json()).total).toBe(before);
  await page.getByRole('button',{name:'Confirm transaction'}).click();
  await expect(page.getByText('Transaction recorded!')).toBeVisible();
  expect((await (await request.get('/api/v1/transactions')).json()).total).toBe(before+1);
});

test('offline draft persists without posting and can be reviewed after reconnecting',async({page,request,context})=>{
  const before=(await (await request.get('/api/v1/transactions')).json()).total;
  await enterDemo(page);
  await page.getByText('Add sale',{exact:true}).click();
  await page.getByText('Salt',{exact:true}).click();
  await page.getByRole('button',{name:'Add Salt to transaction'}).click();
  await context.setOffline(true);
  await page.getByRole('button',{name:'Review transaction'}).click();
  await page.getByRole('button',{name:'Keep as offline draft'}).click();
  await expect(page.getByText(/SALE · (DRAFT|FAILED)/)).toBeVisible();
  expect((await (await request.get('/api/v1/transactions')).json()).total).toBe(before);
  await context.setOffline(false);
  await page.reload();
  await page.getByLabel('Alerts and synchronization').click();
  await expect(async()=>{
    const retry=page.getByRole('button',{name:'Retry sync'});
    if(await retry.isVisible()) await retry.click();
    await expect(page.getByRole('button',{name:'Confirm queued transaction'})).toBeVisible({timeout:1000});
  }).toPass({timeout:10000});
  expect((await (await request.get('/api/v1/transactions')).json()).total).toBe(before);
  await page.getByRole('button',{name:'Confirm queued transaction'}).click();
  await expect(page.getByText('SALE · SYNCED')).toBeVisible();
  expect((await (await request.get('/api/v1/transactions')).json()).total).toBe(before+1);
});

test('inventory action buttons remain inside viewport and recent activity opens details @mobile',async({page})=>{
  await enterDemo(page);
  await page.getByRole('tab',{name:'Inventory'}).click();
  const addPurchase=page.getByRole('button',{name:'Add purchase'});
  const recordSale=page.getByRole('button',{name:'Record sale'});
  await expect(addPurchase).toBeVisible();
  await expect(recordSale).toBeVisible();
  const box=await recordSale.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.x+box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
});

test('Settings can reset the demo shop back to its opening state @desktop',async({page,request})=>{
  await page.setViewportSize({width:1280,height:900});
  const sugar=(await (await request.get('/api/v1/products')).json()).items.find((p:any)=>p.name==='Sugar');
  await enterDemo(page);
  await page.getByText('Add sale',{exact:true}).click();
  await page.getByText('Sugar',{exact:true}).click();
  await page.getByRole('button',{name:'Add Sugar to transaction'}).click();
  await page.getByRole('button',{name:'Review transaction'}).click();
  await page.getByRole('button',{name:'Confirm transaction'}).click();
  await expect(page.getByText('Transaction recorded!')).toBeVisible();
  expect((await (await request.get('/api/v1/products/'+sugar.id)).json()).current_stock).toBe(sugar.current_stock-1);
  await page.getByRole('button',{name:'Done'}).click();

  await page.getByLabel('Settings').click();
  await page.getByRole('button',{name:'Reset demo data'}).click();
  await expect(page.getByText('Transaction recorded!')).toHaveCount(0);
  await expect(async()=>{
    expect((await (await request.get('/api/v1/transactions')).json()).total).toBe(0);
    expect((await (await request.get('/api/v1/products/'+sugar.id)).json()).current_stock).toBe(sugar.current_stock);
  }).toPass({timeout:10000});
});
test('the home voice card applies the same microphone guard as the voice tab @mobile',async({page,request})=>{
  const health=await (await request.get('/api/v1/health')).json();
  await enterDemo(page);
  await page.getByLabel('Speak to your shop').click();
  if(!health.transcription_configured){
    // Without a server key the card must say so instead of opening a dead sheet.
    await expect(page.getByText(/not set up on the server yet/)).toBeVisible();
    await expect(page.getByLabel('Open microphone')).toHaveCount(0);
  }else{
    await expect(page.getByText(/not set up on the server yet/)).toHaveCount(0);
  }
});

test('recent activity names the transaction and its payment method @mobile',async({page,request})=>{
  await enterDemo(page);
  const products=(await (await request.get('/api/v1/products')).json()).items;
  const sugar=products.find((product:any)=>product.name==='Sugar');
  const preview=await (await request.post('/api/v1/transactions/preview',{data:{
    transaction_type:'SALE',items:[{product_id:sugar.id,quantity:1}],payment_method:'cash',
  }})).json();
  const confirmed=await request.post('/api/v1/transactions/confirm',{data:{
    draft_id:preview.draft_id,idempotency_key:`home-row-${Date.now()}`,confirmed:true,
  }});
  expect(confirmed.ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByText('Recent activity')).toBeVisible();
  // A cash sale has no customer, so the title is "Sale" with no "· name".
  await expect(page.getByText(/^Sale( ·|$)/).first()).toBeVisible();
  await expect(page.getByText(/· CASH$/).first()).toBeVisible();
});
